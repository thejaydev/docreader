import logging
import smtplib
import socket

import pytest

from app.providers.email import EmailDeliveryError, failure_details
from app.services.password_reset import PasswordResetMailer, ResetMessage
from app.services.registration import VerificationCodeMailer, VerificationMessage
from tests.fakes.email import RecordingEmailSender

CODE = VerificationMessage(to="kavita.joshi@vnsgu.ac.in", code="482913", valid_minutes=10)
LINK = ResetMessage(
    to="priya.shah@vnsgu.ac.in",
    link="http://localhost:5173/reset-password#token=SECRETTOKENVALUE0123456789",
    valid_minutes=30,
)


def wrapped(cause: BaseException) -> EmailDeliveryError:
    try:
        raise EmailDeliveryError("The email could not be sent.") from cause
    except EmailDeliveryError as error:
        return error


class TestFailureDetails:
    def test_names_an_unknown_host(self) -> None:
        details = failure_details(wrapped(socket.gaierror(-2, "Name or service not known")))

        assert details == {"cause": "gaierror"}

    def test_names_a_refused_login_and_its_smtp_code(self) -> None:
        details = failure_details(wrapped(smtplib.SMTPAuthenticationError(535, b"bad login")))

        assert details == {"cause": "SMTPAuthenticationError", "smtp_code": 535}

    def test_never_includes_the_server_message_text(self) -> None:
        details = failure_details(wrapped(smtplib.SMTPAuthenticationError(535, b"user x pass y")))

        assert "user x" not in str(details)

    def test_copes_with_an_error_that_has_no_cause(self) -> None:
        assert failure_details(EmailDeliveryError("plain")) == {"cause": "unknown"}


class TestMailersLogTheCause:
    def records(self, caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
        return [r for r in caplog.records if "could not be delivered" in r.getMessage()]

    def test_the_verification_mailer_logs_why_without_the_code(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        sender = RecordingEmailSender(
            fail=True, cause=socket.gaierror(-2, "Name or service not known")
        )

        VerificationCodeMailer(sender).deliver(CODE)

        [record] = self.records(caplog)
        assert record.cause == "gaierror"  # type: ignore[attr-defined]
        assert "482913" not in caplog.text

    def test_the_reset_mailer_logs_why_without_the_link(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        sender = RecordingEmailSender(
            fail=True, cause=smtplib.SMTPAuthenticationError(535, b"bad login")
        )

        PasswordResetMailer(sender).deliver(LINK)

        [record] = self.records(caplog)
        assert record.cause == "SMTPAuthenticationError"  # type: ignore[attr-defined]
        assert record.smtp_code == 535  # type: ignore[attr-defined]
        assert "SECRETTOKENVALUE" not in caplog.text
