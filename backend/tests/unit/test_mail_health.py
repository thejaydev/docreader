import pytest

from app.core.config import Settings
from app.core.errors import EmailDeliveryFailedError
from app.services.mail_health import MailHealth
from tests.fakes.auth import FakeClock
from tests.fakes.email import RecordingEmailSender


@pytest.fixture
def mail_ready(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"smtp_host": "smtp.vnsgu.example", "smtp_from_address": "no-reply@vnsgu.example"}
    )


def health(sender: RecordingEmailSender, settings: Settings, clock: FakeClock) -> MailHealth:
    return MailHealth(sender, settings, clock)


def test_passes_when_the_mail_server_answers(mail_ready: Settings, clock: FakeClock) -> None:
    sender = RecordingEmailSender()

    health(sender, mail_ready, clock).require_working()

    assert sender.checks == 1


def test_reuses_a_good_answer_for_thirty_seconds_then_asks_again(
    mail_ready: Settings, clock: FakeClock
) -> None:
    sender = RecordingEmailSender()
    checker = health(sender, mail_ready, clock)
    checker.require_working()
    clock.advance(29)
    checker.require_working()
    assert sender.checks == 1

    clock.advance(2)
    checker.require_working()

    assert sender.checks == 2


def test_reports_an_unreachable_server_with_a_plain_error(
    mail_ready: Settings, clock: FakeClock
) -> None:
    with pytest.raises(EmailDeliveryFailedError):
        health(RecordingEmailSender(unreachable=True), mail_ready, clock).require_working()


def test_remembers_a_failure_briefly_so_a_dead_server_is_not_hammered(
    mail_ready: Settings, clock: FakeClock
) -> None:
    sender = RecordingEmailSender(unreachable=True)
    checker = health(sender, mail_ready, clock)
    for _ in range(3):
        with pytest.raises(EmailDeliveryFailedError):
            checker.require_working()
    assert sender.checks == 1

    clock.advance(11)
    sender.unreachable = False
    checker.require_working()

    assert sender.checks == 2


def test_does_not_touch_the_mail_server_when_email_is_not_configured(
    settings: Settings, clock: FakeClock
) -> None:
    sender = RecordingEmailSender(unreachable=True)

    health(sender, settings, clock).require_working()

    assert sender.checks == 0
