import uuid

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.db.models import ChatSession, Project
from app.repositories.protocols import ListPosition


class SqlChatRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, chat: ChatSession) -> None:
        self._session.add(chat)
        self._session.flush()

    def get(self, chat_id: uuid.UUID, owner_id: uuid.UUID) -> ChatSession | None:
        """A live chat in a live project of this owner."""
        statement = (
            select(ChatSession)
            .join(Project, Project.id == ChatSession.project_id)
            .where(
                ChatSession.id == chat_id,
                ChatSession.deleted_at.is_(None),
                Project.owner_id == owner_id,
                Project.deleted_at.is_(None),
            )
        )
        return self._session.scalars(statement).first()

    def count_live(self, owner_id: uuid.UUID) -> int:
        statement = (
            select(func.count())
            .select_from(ChatSession)
            .join(Project, Project.id == ChatSession.project_id)
            .where(
                ChatSession.deleted_at.is_(None),
                Project.owner_id == owner_id,
                Project.deleted_at.is_(None),
            )
        )
        return self._session.scalar(statement) or 0

    def list_newest_first(
        self, project_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[ChatSession]:
        statement = select(ChatSession).where(
            ChatSession.project_id == project_id, ChatSession.deleted_at.is_(None)
        )
        if after is not None:
            statement = statement.where(tuple_(ChatSession.created_at, ChatSession.id) < after)
        statement = statement.order_by(ChatSession.created_at.desc(), ChatSession.id.desc())
        return list(self._session.scalars(statement.limit(limit)))
