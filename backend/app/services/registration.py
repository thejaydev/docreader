import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.constants.auth import AuthEventType, UserRole
from app.core.config import Settings
from app.core.errors import (
    EmailUnavailableError,
    InvalidVerificationCodeError,
    RegistrationDisabledError,
)
from app.core.security import (
    PasswordHasher,
    codes_match,
    generate_verification_code,
    hash_verification_code,
)
from app.db.models import AuthEvent, PendingRegistration, User
from app.providers.email import (
    EmailDeliveryError,
    EmailSender,
    OutgoingEmail,
    failure_details,
)
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory
from app.services.auth import AuthResult, AuthService

Clock = Callable[[], datetime]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VerificationMessage:
    """Who gets a code. Holds the live code, so it is never logged."""

    to: str
    code: str
    valid_minutes: int


@dataclass(frozen=True)
class RegistrationStarted:
    """The same answer whether or not a code was sent, so callers learn nothing about addresses."""

    expires_in_seconds: int
    resend_after_seconds: int
    message: VerificationMessage | None


class RegistrationService:
    """Sign-up in two steps: ask for a code, then prove the address by entering it.

    Nothing is created in `users` until the right code arrives, so nobody can occupy an address
    they do not control.
    """

    def __init__(
        self,
        settings: Settings,
        unit_of_work: UnitOfWorkFactory,
        hasher: PasswordHasher,
        auth: AuthService,
        clock: Clock,
    ) -> None:
        self._settings = settings
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._auth = auth
        self._clock = clock

    def start(
        self, email: str, password: str, *, ip: str | None = None, trace_id: str | None = None
    ) -> RegistrationStarted:
        self._require_open()
        now = self._clock()
        email = email.lower()
        # Hashed even when nothing will be stored, so the time taken does not give an address away.
        password_hash = self._hasher.hash(password)
        message: VerificationMessage | None = None
        with self._unit_of_work() as uow:
            uow.pending_registrations.delete_expired(now)
            if uow.users.get_by_email(email) is not None:
                self._record(
                    uow, AuthEventType.REGISTRATION_CODE_SENT, ip, trace_id, now, "existing"
                )
            else:
                pending = uow.pending_registrations.get_by_email_for_update(email)
                if pending is None:
                    message = self._open_pending(uow, email, password_hash, now)
                else:
                    pending.password_hash = password_hash
                    if self._may_send_again(pending, now):
                        message = self._renew_code(pending, now)
                outcome = "sent" if message is not None else "withheld"
                self._record(uow, AuthEventType.REGISTRATION_CODE_SENT, ip, trace_id, now, outcome)
            uow.commit()
        return self._started(message)

    def resend(
        self, email: str, *, ip: str | None = None, trace_id: str | None = None
    ) -> RegistrationStarted:
        self._require_open()
        now = self._clock()
        email = email.lower()
        message: VerificationMessage | None = None
        with self._unit_of_work() as uow:
            uow.pending_registrations.delete_expired(now)
            pending = uow.pending_registrations.get_by_email_for_update(email)
            if pending is not None and self._may_send_again(pending, now):
                message = self._renew_code(pending, now)
            outcome = "sent" if message is not None else "withheld"
            self._record(uow, AuthEventType.REGISTRATION_CODE_SENT, ip, trace_id, now, outcome)
            uow.commit()
        return self._started(message)

    def verify(
        self, email: str, code: str, *, ip: str | None = None, trace_id: str | None = None
    ) -> AuthResult:
        self._require_open()
        now = self._clock()
        email = email.lower()
        with self._unit_of_work() as uow:
            outcome = self._check_code(uow, email, code, now, ip, trace_id)
            uow.commit()
        if isinstance(outcome, InvalidVerificationCodeError):
            raise outcome
        return outcome

    def _check_code(
        self,
        uow: AuthUnitOfWork,
        email: str,
        code: str,
        now: datetime,
        ip: str | None,
        trace_id: str | None,
    ) -> AuthResult | InvalidVerificationCodeError:
        uow.pending_registrations.delete_expired(now)
        pending = uow.pending_registrations.get_by_email_for_update(email)
        if pending is None:
            return InvalidVerificationCodeError("No sign-up is waiting for that address.")

        secret = self._settings.jwt_secret.get_secret_value()
        if not codes_match(pending.code_hash, secret, email, code):
            pending.attempts += 1
            exhausted = pending.attempts >= self._settings.registration_code_attempts
            if exhausted:
                uow.pending_registrations.delete(pending)
            self._record(
                uow,
                AuthEventType.REGISTRATION_CODE_FAILED,
                ip,
                trace_id,
                now,
                "attempts_exhausted" if exhausted else "wrong_code",
            )
            return InvalidVerificationCodeError("The code did not match.")

        if uow.users.get_by_email(email) is not None:
            uow.pending_registrations.delete(pending)
            return InvalidVerificationCodeError("That address already has an account.")

        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=pending.password_hash,
            role=UserRole.USER.value,
            is_active=True,
            must_change_password=False,
            failed_login_count=0,
            locked_until=None,
            password_changed_at=now,
            created_at=now,
            last_login_at=now,
        )
        uow.users.add(user)
        uow.pending_registrations.delete(pending)
        result = self._auth.start_session(uow, user, now)
        uow.events.add(
            AuthEvent(
                id=uuid.uuid4(),
                user_id=user.id,
                event_type=AuthEventType.USER_REGISTERED.value,
                ip_address=ip,
                trace_id=trace_id,
                detail={"verified_by": "email_code"},
                created_at=now,
            )
        )
        return result

    def _require_open(self) -> None:
        if not self._settings.allow_registration:
            raise RegistrationDisabledError("Self-registration is turned off.")
        if not self._settings.password_reset_enabled:
            raise EmailUnavailableError("Email delivery is not configured.")

    def _open_pending(
        self, uow: AuthUnitOfWork, email: str, password_hash: str, now: datetime
    ) -> VerificationMessage | None:
        """None when a simultaneous request for the address stored its row first."""
        code = generate_verification_code()
        stored = uow.pending_registrations.add(
            PendingRegistration(
                id=uuid.uuid4(),
                email=email,
                password_hash=password_hash,
                code_hash=hash_verification_code(
                    self._settings.jwt_secret.get_secret_value(), email, code
                ),
                expires_at=now + self._lifetime(),
                attempts=0,
                send_count=1,
                last_sent_at=now,
                created_at=now,
            )
        )
        if not stored:
            return None
        return VerificationMessage(
            to=email, code=code, valid_minutes=self._settings.registration_code_minutes
        )

    def _renew_code(self, pending: PendingRegistration, now: datetime) -> VerificationMessage:
        code = generate_verification_code()
        pending.code_hash = hash_verification_code(
            self._settings.jwt_secret.get_secret_value(), pending.email, code
        )
        pending.expires_at = now + self._lifetime()
        pending.attempts = 0
        pending.send_count += 1
        pending.last_sent_at = now
        return VerificationMessage(
            to=pending.email, code=code, valid_minutes=self._settings.registration_code_minutes
        )

    def _may_send_again(self, pending: PendingRegistration, now: datetime) -> bool:
        cooled_down = now - pending.last_sent_at >= timedelta(
            seconds=self._settings.registration_resend_seconds
        )
        return cooled_down and pending.send_count < self._settings.registration_max_sends

    def _lifetime(self) -> timedelta:
        return timedelta(minutes=self._settings.registration_code_minutes)

    def _started(self, message: VerificationMessage | None) -> RegistrationStarted:
        return RegistrationStarted(
            expires_in_seconds=self._settings.registration_code_minutes * 60,
            resend_after_seconds=self._settings.registration_resend_seconds,
            message=message,
        )

    @staticmethod
    def _record(
        uow: AuthUnitOfWork,
        event_type: AuthEventType,
        ip: str | None,
        trace_id: str | None,
        now: datetime,
        outcome: str,
    ) -> None:
        detail: dict[str, Any] = {"outcome": outcome}
        uow.events.add(
            AuthEvent(
                id=uuid.uuid4(),
                user_id=None,
                event_type=event_type.value,
                ip_address=ip,
                trace_id=trace_id,
                detail=detail,
                created_at=now,
            )
        )


class VerificationCodeMailer:
    """Sends codes. A failure is logged and swallowed on purpose: the HTTP answer is the same
    whether or not a code was sent, so a delivery error must not change it."""

    def __init__(self, sender: EmailSender) -> None:
        self._sender = sender

    def deliver(self, message: VerificationMessage) -> None:
        body = (
            f"Your DocReader verification code is {message.code}\n\n"
            f"It works for {message.valid_minutes} minutes. Enter it on the sign-up page to "
            "finish creating your account.\n\n"
            "If you did not ask for this, ignore this email. No account is created without the "
            "code.\n"
        )
        email = OutgoingEmail(to=message.to, subject="Your DocReader verification code", body=body)
        try:
            self._sender.send(email)
        except EmailDeliveryError as error:
            logger.error(
                "Verification email could not be delivered",
                exc_info=True,
                extra=failure_details(error),
            )
