from collections.abc import Callable
from datetime import datetime, timedelta

from app.core.config import Settings
from app.core.errors import EmailDeliveryFailedError
from app.providers.email import EmailDeliveryError, EmailSender

Clock = Callable[[], datetime]

HEALTHY_FOR = timedelta(seconds=30)
FAILED_FOR = timedelta(seconds=10)


class MailHealth:
    """Is the mail server usable right now? Asked on every sign-up and reset request, not only
    when a message is really sent, so a mail outage looks the same for every address and cannot
    be used to tell which ones already have an account. The answer is cached briefly."""

    def __init__(self, sender: EmailSender, settings: Settings, clock: Clock) -> None:
        self._sender = sender
        self._settings = settings
        self._clock = clock
        self._until: datetime | None = None
        self._failed = False

    def require_working(self) -> None:
        if not self._settings.password_reset_enabled:
            return
        now = self._clock()
        if self._until is None or now >= self._until:
            self._failed = not self._reachable()
            self._until = now + (FAILED_FOR if self._failed else HEALTHY_FOR)
        if self._failed:
            raise EmailDeliveryFailedError("The mail server is not accepting connections.")

    def _reachable(self) -> bool:
        try:
            self._sender.check()
        except EmailDeliveryError:
            return False
        return True
