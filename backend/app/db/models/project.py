import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.constants.projects import (
    MAX_PROJECT_DESCRIPTION_LENGTH,
    MAX_PROJECT_NAME_LENGTH,
    Strategy,
)
from app.db.base import Base

ALLOWED_STRATEGIES = ", ".join(f"'{strategy.value}'" for strategy in Strategy)
NAME_INDEX = "uq_projects_owner_id_live_name"


class Project(Base):
    """A user's workspace for documents and chats. Deleting it only marks it deleted."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(MAX_PROJECT_NAME_LENGTH))
    description: Mapped[str] = mapped_column(String(MAX_PROJECT_DESCRIPTION_LENGTH))
    default_strategy: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(f"default_strategy IN ({ALLOWED_STRATEGIES})", name="strategy_valid"),
        CheckConstraint("char_length(name) > 0", name="name_not_empty"),
        Index(
            NAME_INDEX,
            "owner_id",
            func.lower(name),
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_projects_owner_id_created_at", "owner_id", "created_at", "id"),
    )
