import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

STREAMING_INDEX = "uq_chat_messages_chat_id_streaming"


class ChatMessage(Base):
    """A question or an answer. An answer keeps the sources it was given."""

    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    chat_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("chat_sessions.id", ondelete="CASCADE")
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(32))
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # The project's strategy when this answer was written; empty for questions and older answers.
    strategy: Mapped[str | None] = mapped_column(String(32))
    # What the agent did; empty for other strategies.
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # One answer at a time in each chat.
        Index(
            STREAMING_INDEX,
            "chat_id",
            unique=True,
            postgresql_where=text("status = 'streaming'"),
        ),
        Index("ix_chat_messages_chat_id_created_at", "chat_id", "created_at", "id"),
    )
