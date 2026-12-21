import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.constants.auth import AuthEventType, UserRole
from app.core.config import Settings
from app.core.errors import (
    ApiError,
    InvalidCredentialsError,
    InvalidCurrentPasswordError,
    InvalidRefreshTokenError,
    NotAuthenticatedError,
    RefreshInProgressError,
)
from app.core.security import (
    AccessTokenCodec,
    PasswordHasher,
    generate_refresh_token,
    hash_refresh_token,
)
from app.db.models import AuthEvent, RefreshToken, User
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory

Clock = Callable[[], datetime]


@dataclass(frozen=True)
class AuthResult:
    """What a successful login, refresh or password change hands back to the API layer."""

    user: User
    access_token: str
    expires_in: int
    refresh_token: str
    refresh_max_age: int


class AuthService:
    """Login, token rotation, logout and password changes.

    Every method does its work inside one transaction and commits before reporting a failure,
    so the failed-login counter and the audit trail are kept even when the call is refused.
    """

    def __init__(
        self,
        settings: Settings,
        unit_of_work: UnitOfWorkFactory,
        hasher: PasswordHasher,
        codec: AccessTokenCodec,
        clock: Clock,
    ) -> None:
        self._settings = settings
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._codec = codec
        self._clock = clock

    def login(
        self, email: str, password: str, *, ip: str | None = None, trace_id: str | None = None
    ) -> AuthResult:
        now = self._clock()
        with self._unit_of_work() as uow:
            outcome = self._attempt_login(uow, email.lower(), password, now, ip, trace_id)
            uow.commit()
        return self._deliver(outcome)

    def start_session(self, uow: AuthUnitOfWork, user: User, now: datetime) -> AuthResult:
        """Open a session for an account another service just created, in that transaction."""
        return self._issue_session(uow, user, now, uuid.uuid4(), now)

    def refresh(
        self, refresh_token: str | None, *, ip: str | None = None, trace_id: str | None = None
    ) -> AuthResult:
        if not refresh_token:
            raise NotAuthenticatedError("No refresh token was sent.")
        now = self._clock()
        with self._unit_of_work() as uow:
            outcome = self._rotate(uow, hash_refresh_token(refresh_token), now, ip, trace_id)
            uow.commit()
        return self._deliver(outcome)

    def logout(
        self, refresh_token: str | None, *, ip: str | None = None, trace_id: str | None = None
    ) -> None:
        if not refresh_token:
            return
        now = self._clock()
        with self._unit_of_work() as uow:
            token_hash = hash_refresh_token(refresh_token)
            found = uow.refresh_tokens.get_by_hash(token_hash)
            if found is None or uow.users.get_for_update(found.user_id) is None:
                return
            if not uow.refresh_tokens.family_has_active_token(found.family_id, now):
                return
            uow.refresh_tokens.revoke_family(found.family_id, now)
            self._record(uow, AuthEventType.LOGOUT, found.user_id, ip, trace_id, None, now)
            uow.commit()

    def authenticate(self, access_token: str) -> User:
        """The user behind a valid access token, always re-read so changes apply at once."""
        claims = self._codec.decode(access_token, now=self._clock())
        with self._unit_of_work() as uow:
            user = uow.users.get(claims.user_id)
            if user is None or not user.is_active:
                raise NotAuthenticatedError("The account is gone or disabled.")
            if claims.issued_at < user.password_changed_at.replace(microsecond=0):
                raise NotAuthenticatedError("The password changed after this token was issued.")
            return user

    def change_password(
        self,
        user_id: uuid.UUID,
        current_password: str,
        new_password: str,
        *,
        ip: str | None = None,
        trace_id: str | None = None,
    ) -> AuthResult:
        now = self._clock()
        new_hash = self._hasher.hash(new_password)
        with self._unit_of_work() as uow:
            outcome = self._change_password(
                uow, user_id, current_password, new_hash, now, ip, trace_id
            )
            uow.commit()
        return self._deliver(outcome)

    @staticmethod
    def _deliver(outcome: AuthResult | ApiError) -> AuthResult:
        if isinstance(outcome, ApiError):
            raise outcome
        return outcome

    def _attempt_login(
        self,
        uow: AuthUnitOfWork,
        email: str,
        password: str,
        now: datetime,
        ip: str | None,
        trace_id: str | None,
    ) -> AuthResult | ApiError:
        user = uow.users.get_by_email_for_update(email)
        if user is None:
            self._hasher.verify_missing_account(password)
            self._record(
                uow, AuthEventType.LOGIN_FAILED, None, ip, trace_id, _why("unknown_user"), now
            )
            return InvalidCredentialsError()

        self._clear_expired_lock(user, now)
        password_ok = self._hasher.verify(password, user.password_hash)
        if not user.is_active:
            self._record(
                uow, AuthEventType.LOGIN_FAILED, user.id, ip, trace_id, _why("disabled"), now
            )
            return InvalidCredentialsError()
        if self._is_locked(user, now):
            self._record(
                uow, AuthEventType.LOGIN_FAILED, user.id, ip, trace_id, _why("locked"), now
            )
            return InvalidCredentialsError()
        if not password_ok:
            self._register_failure(uow, user, "wrong_password", now, ip, trace_id)
            return InvalidCredentialsError()

        if self._hasher.needs_rehash(user.password_hash):
            user.password_hash = self._hasher.hash(password)
        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = now
        result = self._issue_session(uow, user, now, uuid.uuid4(), now)
        self._record(uow, AuthEventType.LOGIN_SUCCEEDED, user.id, ip, trace_id, None, now)
        return result

    def _rotate(
        self,
        uow: AuthUnitOfWork,
        token_hash: str,
        now: datetime,
        ip: str | None,
        trace_id: str | None,
    ) -> AuthResult | ApiError:
        found = uow.refresh_tokens.get_by_hash(token_hash)
        if found is None:
            return InvalidRefreshTokenError()
        user = uow.users.get_for_update(found.user_id)
        token = uow.refresh_tokens.get_by_hash_for_update(token_hash)
        if user is None or token is None:
            return InvalidRefreshTokenError()

        if token.revoked_at is not None:
            return self._handle_replay(uow, user, token, now, trace_id)
        if token.expires_at <= now:
            return InvalidRefreshTokenError()

        started = uow.refresh_tokens.family_started_at(token.family_id) or token.created_at
        session_end = started + timedelta(days=self._settings.session_max_days)
        if not user.is_active or token.created_at < user.password_changed_at or session_end <= now:
            uow.refresh_tokens.revoke_family(token.family_id, now)
            return InvalidRefreshTokenError()

        token.revoked_at = now
        result = self._issue_session(uow, user, now, token.family_id, started)
        self._record(uow, AuthEventType.TOKEN_REFRESHED, user.id, ip, trace_id, None, now)
        return result

    def _handle_replay(
        self,
        uow: AuthUnitOfWork,
        user: User,
        token: RefreshToken,
        now: datetime,
        trace_id: str | None,
    ) -> ApiError:
        """A revoked token was presented: a second tab, a logout, or a stolen copy."""
        if not uow.refresh_tokens.family_has_active_token(token.family_id, now):
            return InvalidRefreshTokenError()
        assert token.revoked_at is not None  # noqa: S101
        grace = timedelta(seconds=self._settings.refresh_reuse_grace_seconds)
        if now - token.revoked_at < grace:
            return RefreshInProgressError()
        uow.refresh_tokens.revoke_family(token.family_id, now)
        self._record(uow, AuthEventType.TOKEN_REUSE_DETECTED, user.id, None, trace_id, None, now)
        return InvalidRefreshTokenError()

    def _change_password(
        self,
        uow: AuthUnitOfWork,
        user_id: uuid.UUID,
        current_password: str,
        new_hash: str,
        now: datetime,
        ip: str | None,
        trace_id: str | None,
    ) -> AuthResult | ApiError:
        user = uow.users.get_for_update(user_id)
        if user is None or not user.is_active:
            return NotAuthenticatedError("The account is gone or disabled.")
        self._clear_expired_lock(user, now)
        password_ok = self._hasher.verify(current_password, user.password_hash)
        if self._is_locked(user, now):
            return InvalidCurrentPasswordError()
        if not password_ok:
            self._register_failure(uow, user, "wrong_current_password", now, ip, trace_id)
            return InvalidCurrentPasswordError()

        user.password_hash = new_hash
        user.password_changed_at = now
        user.must_change_password = False
        user.failed_login_count = 0
        user.locked_until = None
        uow.refresh_tokens.revoke_all_for_user(user.id, now)
        result = self._issue_session(uow, user, now, uuid.uuid4(), now)
        self._record(uow, AuthEventType.PASSWORD_CHANGED, user.id, ip, trace_id, None, now)
        return result

    def _issue_session(
        self,
        uow: AuthUnitOfWork,
        user: User,
        now: datetime,
        family_id: uuid.UUID,
        started: datetime,
    ) -> AuthResult:
        refresh_token = generate_refresh_token()
        expires_at = min(
            now + timedelta(days=self._settings.refresh_token_days),
            started + timedelta(days=self._settings.session_max_days),
        )
        uow.refresh_tokens.add(
            RefreshToken(
                id=uuid.uuid4(),
                user_id=user.id,
                token_hash=hash_refresh_token(refresh_token),
                family_id=family_id,
                expires_at=expires_at,
                revoked_at=None,
                created_at=now,
            )
        )
        return AuthResult(
            user=user,
            access_token=self._codec.encode(user.id, UserRole(user.role), now=now),
            expires_in=self._settings.access_token_minutes * 60,
            refresh_token=refresh_token,
            refresh_max_age=int((expires_at - now).total_seconds()),
        )

    def _register_failure(
        self,
        uow: AuthUnitOfWork,
        user: User,
        reason: str,
        now: datetime,
        ip: str | None,
        trace_id: str | None,
    ) -> None:
        user.failed_login_count += 1
        self._record(uow, AuthEventType.LOGIN_FAILED, user.id, ip, trace_id, _why(reason), now)
        if user.failed_login_count >= self._settings.login_max_failures:
            user.locked_until = now + timedelta(minutes=self._settings.lockout_minutes)
            detail = {"failed_login_count": user.failed_login_count}
            self._record(uow, AuthEventType.ACCOUNT_LOCKED, user.id, ip, trace_id, detail, now)

    @staticmethod
    def _is_locked(user: User, now: datetime) -> bool:
        return user.locked_until is not None and user.locked_until > now

    @staticmethod
    def _clear_expired_lock(user: User, now: datetime) -> None:
        if user.locked_until is not None and user.locked_until <= now:
            user.locked_until = None
            user.failed_login_count = 0

    @staticmethod
    def _record(
        uow: AuthUnitOfWork,
        event_type: AuthEventType,
        user_id: uuid.UUID | None,
        ip: str | None,
        trace_id: str | None,
        detail: dict[str, Any] | None,
        now: datetime,
    ) -> None:
        uow.events.add(
            AuthEvent(
                id=uuid.uuid4(),
                user_id=user_id,
                event_type=event_type.value,
                ip_address=ip,
                trace_id=trace_id,
                detail=detail,
                created_at=now,
            )
        )


def _why(reason: str) -> dict[str, Any]:
    return {"reason": reason}
