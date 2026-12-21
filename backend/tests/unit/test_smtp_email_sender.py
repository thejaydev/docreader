import smtplib
from typing import Any, ClassVar

import pytest

from app.core.config import Settings
from app.providers.email import EmailDeliveryError, OutgoingEmail, SmtpEmailSender

EMAIL = OutgoingEmail(
    to="priya.shah@vnsgu.ac.in", subject="Reset your DocReader password", body="Open the link."
)


class FakeSmtp:
    """Records what the sender does, so no real mail server is needed."""

    instances: ClassVar[list[FakeSmtp]] = []
    refuse_login: ClassVar[bool] = False

    def __init__(self, host: str, port: int, **kwargs: Any) -> None:
        self.host, self.port, self.kwargs = host, port, kwargs
        self.calls: list[str] = []
        self.message: Any = None
        FakeSmtp.instances.append(self)

    def __enter__(self) -> FakeSmtp:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.calls.append("quit")

    def starttls(self, **kwargs: Any) -> None:
        self.calls.append("starttls")

    def login(self, username: str, password: str) -> None:
        if FakeSmtp.refuse_login:
            raise smtplib.SMTPAuthenticationError(535, b"no")
        self.calls.append(f"login {username}")

    def noop(self) -> tuple[int, bytes]:
        self.calls.append("noop")
        return (250, b"ok")

    def send_message(self, message: Any) -> None:
        self.calls.append("send")
        self.message = message


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSmtp]:
    FakeSmtp.instances = []
    FakeSmtp.refuse_login = False
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSmtp)
    return FakeSmtp


def sender_for(settings: Settings, **overrides: Any) -> SmtpEmailSender:
    base = {
        "smtp_host": "smtp.vnsgu.example",
        "smtp_port": 587,
        "smtp_username": "mailer",
        "smtp_from_address": "no-reply@vnsgu.example",
    }
    return SmtpEmailSender(settings.model_copy(update={**base, **overrides}))


def test_upgrades_to_tls_logs_in_and_sends(settings: Settings, fake_smtp: type[FakeSmtp]) -> None:
    sender_for(settings).send(EMAIL)

    [smtp] = fake_smtp.instances
    assert (smtp.host, smtp.port) == ("smtp.vnsgu.example", 587)
    assert smtp.calls == ["starttls", "login mailer", "send", "quit"]
    assert smtp.message["To"] == EMAIL.to
    assert smtp.message["From"] == "no-reply@vnsgu.example"
    assert smtp.message["Subject"] == EMAIL.subject
    assert "Open the link." in smtp.message.get_content()


def test_uses_implicit_tls_when_starttls_is_off(
    settings: Settings, fake_smtp: type[FakeSmtp]
) -> None:
    sender_for(settings, smtp_use_starttls=False, smtp_port=465).send(EMAIL)

    [smtp] = fake_smtp.instances
    assert "starttls" not in smtp.calls
    assert smtp.port == 465
    assert "context" in smtp.kwargs


def test_skips_login_when_there_is_no_username(
    settings: Settings, fake_smtp: type[FakeSmtp]
) -> None:
    sender_for(settings, smtp_username="").send(EMAIL)

    assert not any(call.startswith("login") for call in fake_smtp.instances[0].calls)


def test_sets_a_timeout_so_a_dead_server_cannot_hang_a_request(
    settings: Settings, fake_smtp: type[FakeSmtp]
) -> None:
    sender_for(settings).send(EMAIL)

    assert fake_smtp.instances[0].kwargs["timeout"] == 10


def test_turns_a_mail_server_refusal_into_a_delivery_error(
    settings: Settings, fake_smtp: type[FakeSmtp]
) -> None:
    fake_smtp.refuse_login = True

    with pytest.raises(EmailDeliveryError):
        sender_for(settings).send(EMAIL)


def test_turns_an_unreachable_server_into_a_delivery_error(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr(smtplib, "SMTP", refuse)

    with pytest.raises(EmailDeliveryError):
        sender_for(settings).send(EMAIL)


def test_check_connects_secures_logs_in_and_pings_without_sending(
    settings: Settings, fake_smtp: type[FakeSmtp]
) -> None:
    sender_for(settings).check()

    [smtp] = fake_smtp.instances
    assert smtp.calls == ["starttls", "login mailer", "noop", "quit"]
    assert smtp.message is None


def test_check_reports_a_refused_login_as_a_delivery_error(
    settings: Settings, fake_smtp: type[FakeSmtp]
) -> None:
    fake_smtp.refuse_login = True

    with pytest.raises(EmailDeliveryError):
        sender_for(settings).check()


def test_check_reports_an_unreachable_server_as_a_delivery_error(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr(smtplib, "SMTP", refuse)

    with pytest.raises(EmailDeliveryError):
        sender_for(settings).check()
