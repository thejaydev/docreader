import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings

SMTP_TIMEOUT_SECONDS = 10


class EmailDeliveryError(Exception):
    """Raised when the mail server cannot be reached or refuses the message."""


def failure_details(error: EmailDeliveryError) -> dict[str, str | int]:
    """What went wrong, for the log: the kind of failure and any SMTP code, never server text."""
    cause = error.__cause__
    if cause is None:
        return {"cause": "unknown"}
    details: dict[str, str | int] = {"cause": type(cause).__name__}
    code = getattr(cause, "smtp_code", None)
    if isinstance(code, int):
        details["smtp_code"] = code
    return details


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    body: str


class EmailSender(Protocol):
    def send(self, email: OutgoingEmail) -> None: ...

    def check(self) -> None:
        """Raise EmailDeliveryError unless the server accepts a connection and our login."""
        ...


class SmtpEmailSender:
    """Sends plain-text email over SMTP with STARTTLS, or implicit TLS when STARTTLS is off."""

    def __init__(self, settings: Settings) -> None:
        self._host = settings.smtp_host
        self._port = settings.smtp_port
        self._username = settings.smtp_username
        self._password = settings.smtp_password.get_secret_value()
        self._sender = settings.smtp_from_address
        self._use_starttls = settings.smtp_use_starttls

    def send(self, email: OutgoingEmail) -> None:
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body)
        context = ssl.create_default_context()
        try:
            if self._use_starttls:
                with smtplib.SMTP(self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
                    smtp.starttls(context=context)
                    self._deliver(smtp, message)
            else:
                with smtplib.SMTP_SSL(
                    self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS, context=context
                ) as smtp:
                    self._deliver(smtp, message)
        except (smtplib.SMTPException, OSError) as error:
            raise EmailDeliveryError("The email could not be sent.") from error

    def check(self) -> None:
        context = ssl.create_default_context()
        try:
            if self._use_starttls:
                with smtplib.SMTP(self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
                    smtp.starttls(context=context)
                    self._ping(smtp)
            else:
                with smtplib.SMTP_SSL(
                    self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS, context=context
                ) as smtp:
                    self._ping(smtp)
        except (smtplib.SMTPException, OSError) as error:
            raise EmailDeliveryError("The mail server cannot be used.") from error

    def _ping(self, smtp: smtplib.SMTP) -> None:
        if self._username:
            smtp.login(self._username, self._password)
        smtp.noop()

    def _deliver(self, smtp: smtplib.SMTP, message: EmailMessage) -> None:
        if self._username:
            smtp.login(self._username, self._password)
        smtp.send_message(message)
