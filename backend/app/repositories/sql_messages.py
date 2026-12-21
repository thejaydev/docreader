import uuid

from sqlalchemy import select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constants.chats import MessageStatus
from app.core.errors import AnswerInProgressError
from app.db.models import ChatMessage
from app.db.models.chat_message import STREAMING_INDEX
from app.repositories.protocols import ListPosition
from app.repositories.sql_auth import violated_constraint


class SqlMessageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, message: ChatMessage) -> None:
        self._session.add(message)
        try:
            self._session.flush()
        except IntegrityError as error:
            if violated_constraint(error) == STREAMING_INDEX:
                raise AnswerInProgressError("The chat is already answering.") from error
            raise

    def get(self, message_id: uuid.UUID) -> ChatMessage | None:
        return self._session.get(ChatMessage, message_id)

    def list_newest_first(
        self, chat_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[ChatMessage]:
        statement = select(ChatMessage).where(ChatMessage.chat_id == chat_id)
        if after is not None:
            statement = statement.where(tuple_(ChatMessage.created_at, ChatMessage.id) < after)
        statement = statement.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        return list(self._session.scalars(statement.limit(limit)))

    def streaming(self) -> list[ChatMessage]:
        statement = select(ChatMessage).where(ChatMessage.status == MessageStatus.STREAMING)
        return list(self._session.scalars(statement))
