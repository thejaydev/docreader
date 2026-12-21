import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.constants.auth import AuthEventType
from app.core.config import Settings
from app.core.errors import InvalidResetTokenError, PasswordResetUnavailableError
from app.core.security import PasswordHasher, generate_reset_token, hash_reset_token
from app.db.models import AuthEvent, PasswordResetToken
from app.providers.email import (
    EmailDeliveryError,
    EmailSender,
    OutgoingEmail,
    failure_details,
)
from app.repositories.protocols import UnitOfWorkFactory

Clock = Callable[[], datetime]
logger = logging.getLogger(__name__)

RESET_PATH = "/reset-password"


@dataclass(frozen=True)
class ResetMessage:
    """Who gets a reset link and what it says. Holds the live token, so it is never logged."""

    to: str
    link: str
    valid_minutes: int


class PasswordResetService:
    """Forgot-password: hand out one-time links, then accept a new password for a valid one."""

    def __init__(
        self,
        settings: Settings,
        unit_of_work: UnitOfWorkFactory,
        hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._settings = settings
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._clock = clock

    def request(
        self, email: str, *, ip: str | None = None, trace_id: str | None = None
    ) -> ResetMessage | None:
        """Create a link for an active account. Unknown or disabled accounts get nothing, quietly.

        The caller answers every request the same way, so nobody can use this to find out which
        email addresses have accounts.
        """
        if not self._settings.password_reset_enabled:
            raise PasswordResetUnavailableError("Email delivery is not configured.")
        now = self._clock()
        with self._unit_of_work() as uow:
            user = uow.users.get_by_email_for_update(email.lower())
            if user is None or not user.is_active:
                self._record(uow, None, ip, trace_id, {"outcome": "ignored"}, now)
                uow.commit()
                return None
            uow.password_resets.invalidate_unused_for_user(user.id, now)
            raw_token = generate_reset_token()
            valid_minutes = self._settings.password_reset_minutes
            uow.password_resets.add(
                PasswordResetToken(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    token_hash=hash_reset_token(raw_token),
                    expires_at=now + timedelta(minutes=valid_minutes),
                    used_at=None,
                    created_at=now,
                )
            )
            self._record(uow, user.id, ip, trace_id, {"outcome": "sent"}, now)
            uow.commit()
            link = f"{self._settings.app_url}{RESET_PATH}#token={raw_token}"
            return ResetMessage(to=user.email, link=link, valid_minutes=valid_minutes)

    def complete(
        self,
        token: str,
        new_password: str,
        *,
        ip: str | None = None,
        trace_id: str | None = None,
    ) -> None:
        now = self._clock()
        token_hash = hash_reset_token(token)
        with self._unit_of_work() as uow:
            found = uow.password_resets.get_by_hash(token_hash)
            if found is None:
                raise InvalidResetTokenError("Unknown reset token.")
            user = uow.users.get_for_update(found.user_id)
            reset = uow.password_resets.get_by_hash_for_update(token_hash)
            if user is None or reset is None or not user.is_active:
                raise InvalidResetTokenError("The account is gone or disabled.")
            if reset.used_at is not None or reset.expires_at <= now:
                raise InvalidResetTokenError("The reset token was used or has expired.")

            user.password_hash = self._hasher.hash(new_password)
            user.password_changed_at = now
            user.must_change_password = False
            user.failed_login_count = 0
            user.locked_until = None
            uow.password_resets.invalidate_unused_for_user(user.id, now)
            uow.refresh_tokens.revoke_all_for_user(user.id, now)
            uow.events.add(
                AuthEvent(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    event_type=AuthEventType.PASSWORD_RESET.value,
                    ip_address=ip,
                    trace_id=trace_id,
                    detail={"via": "email"},
                    created_at=now,
                )
            )
            uow.commit()

    @staticmethod
    def _record(
        uow: Any,
        user_id: uuid.UUID | None,
        ip: str | None,
        trace_id: str | None,
        detail: dict[str, Any],
        now: datetime,
    ) -> None:
        uow.events.add(
            AuthEvent(
                id=uuid.uuid4(),
                user_id=user_id,
                event_type=AuthEventType.PASSWORD_RESET_REQUESTED.value,
                ip_address=ip,
                trace_id=trace_id,
                detail=detail,
                created_at=now,
            )
        )


class PasswordResetMailer:
    """Sends reset links. A failure is logged and swallowed on purpose: the HTTP answer is the
    same whether or not an account exists, so a delivery error must not change it."""

    def __init__(self, sender: EmailSender) -> None:
        self._sender = sender

    def deliver(self, message: ResetMessage) -> None:
        body = (
            "Someone asked to reset the password of this DocReader account.\n\n"
            f"Open this link to choose a new password. It works once and expires in "
            f"{message.valid_minutes} minutes:\n\n{message.link}\n\n"
            "If you did not ask for this, ignore this email. Your password stays as it is.\n"
        )
        email = OutgoingEmail(to=message.to, subject="Reset your DocReader password", body=body)
        try:
            self._sender.send(email)
        except EmailDeliveryError as error:
            logger.error(
                "Password reset email could not be delivered",
                exc_info=True,
                extra=failure_details(error),
            )
