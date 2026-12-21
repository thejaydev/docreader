"""In-memory stand-in for the chat repository."""

import uuid
from typing import TYPE_CHECKING

from app.db.models import ChatSession
from app.repositories.protocols import ListPosition

if TYPE_CHECKING:
    from tests.fakes.auth import InMemoryAuthStore


class InMemoryChats:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, chat: ChatSession) -> None:
        self._store.chats[chat.id] = chat

    def get(self, chat_id: uuid.UUID, owner_id: uuid.UUID) -> ChatSession | None:
        chat = self._store.chats.get(chat_id)
        if chat is None or chat.deleted_at is not None:
            return None
        project = self._store.projects[chat.project_id]
        visible = project.owner_id == owner_id and project.deleted_at is None
        return chat if visible else None

    def count_live(self, owner_id: uuid.UUID) -> int:
        return sum(self.get(chat_id, owner_id) is not None for chat_id in self._store.chats)

    def list_newest_first(
        self, project_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[ChatSession]:
        rows = sorted(
            (
                chat
                for chat in self._store.chats.values()
                if chat.project_id == project_id and chat.deleted_at is None
            ),
            key=lambda chat: (chat.created_at, chat.id),
            reverse=True,
        )
        if after is not None:
            rows = [chat for chat in rows if (chat.created_at, chat.id) < after]
        return rows[:limit]
