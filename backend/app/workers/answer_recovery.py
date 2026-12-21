import logging

from app.services.messages import MessageService

logger = logging.getLogger(__name__)


class AnswerRecovery:
    """Runs once at startup; answers cut off by the last shutdown are marked failed."""

    def __init__(self, messages: MessageService) -> None:
        self._messages = messages

    def start(self) -> None:
        try:
            self._messages.recover()
        except Exception as error:  # a database that is down must not stop the server starting
            logger.error("answer_recovery_failed", extra={"exception_type": type(error).__name__})

    def close(self) -> None:
        return None
