"""In-memory stand-in for the message repository."""

import uuid
from typing import TYPE_CHECKING

from app.core.errors import AnswerInProgressError
from app.db.models import ChatMessage
from app.repositories.protocols import ListPosition

if TYPE_CHECKING:
    from tests.fakes.auth import InMemoryAuthStore


class InMemoryMessages:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, message: ChatMessage) -> None:
        if message.status == "streaming" and any(
            m.chat_id == message.chat_id for m in self.streaming()
        ):
            raise AnswerInProgressError("The chat is already answering.")
        self._store.messages[message.id] = message

    def get(self, message_id: uuid.UUID) -> ChatMessage | None:
        return self._store.messages.get(message_id)

    def list_newest_first(
        self, chat_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[ChatMessage]:
        rows = sorted(
            (m for m in self._store.messages.values() if m.chat_id == chat_id),
            key=lambda m: (m.created_at, m.id),
            reverse=True,
        )
        if after is not None:
            rows = [m for m in rows if (m.created_at, m.id) < after]
        return rows[:limit]

    def streaming(self) -> list[ChatMessage]:
        return [m for m in self._store.messages.values() if m.status == "streaming"]
