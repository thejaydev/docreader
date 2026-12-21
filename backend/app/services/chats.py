import uuid
from collections.abc import Callable
from datetime import datetime

from app.constants.chats import DEFAULT_CHAT_TITLE
from app.core.errors import ChatNotFoundError, ProjectNotFoundError
from app.db.models import ChatSession
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory
from app.services.cursors import decode_cursor, encode_cursor


class ChatService:
    """Chat sessions of the caller's own projects. Messages are not stored yet."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        clock: Callable[[], datetime],
    ) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock

    def create_chat(
        self, *, owner_id: uuid.UUID, project_id: uuid.UUID, title: str = DEFAULT_CHAT_TITLE
    ) -> ChatSession:
        now = self._clock()
        with self._unit_of_work() as uow:
            # Locked, so a chat cannot slip into a project while it is being deleted.
            project = uow.projects.get_for_update(project_id, owner_id)
            if project is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            chat = ChatSession(
                id=uuid.uuid4(),
                project_id=project.id,
                title=title,
                strategy=project.default_strategy,
                created_at=now,
                updated_at=now,
                deleted_at=None,
            )
            uow.chats.add(chat)
            uow.commit()
        return chat

    def list_chats(
        self, *, owner_id: uuid.UUID, project_id: uuid.UUID, limit: int, cursor: str | None
    ) -> tuple[list[ChatSession], str | None]:
        after = decode_cursor(cursor) if cursor is not None else None
        with self._unit_of_work() as uow:
            if uow.projects.get(project_id, owner_id) is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            rows = uow.chats.list_newest_first(project_id, limit + 1, after)
        page = rows[:limit]
        more = len(rows) > limit
        return page, encode_cursor(page[-1].created_at, page[-1].id) if more else None

    def get_chat(self, *, owner_id: uuid.UUID, chat_id: uuid.UUID) -> ChatSession:
        with self._unit_of_work() as uow:
            return _owned(uow, owner_id, chat_id)

    def update_chat(self, *, owner_id: uuid.UUID, chat_id: uuid.UUID, title: str) -> ChatSession:
        with self._unit_of_work() as uow:
            chat = _owned(uow, owner_id, chat_id)
            if chat.title != title:
                chat.title = title
                chat.updated_at = self._clock()
                uow.commit()
            return chat

    def delete_chat(self, *, owner_id: uuid.UUID, chat_id: uuid.UUID) -> None:
        with self._unit_of_work() as uow:
            _owned(uow, owner_id, chat_id).deleted_at = self._clock()
            uow.commit()


def _owned(uow: AuthUnitOfWork, owner_id: uuid.UUID, chat_id: uuid.UUID) -> ChatSession:
    chat = uow.chats.get(chat_id, owner_id)
    if chat is None:
        raise ChatNotFoundError(f"No chat {chat_id} for this user.")
    return chat
