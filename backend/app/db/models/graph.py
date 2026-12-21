import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GraphBuild(Base):
    """One run that reads a project's chunks into a graph. Only a ready build is ever searched."""

    __tablename__ = "graph_builds"
    __table_args__ = (
        Index(
            "uq_graph_builds_project_id_active",
            "project_id",
            unique=True,
            postgresql_where=text("state IN ('queued', 'running')"),
        ),
        Index("ix_graph_builds_state_created_at", "state", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(100))
    # The document versions this graph was read from, to tell when the sources have moved on.
    version_ids: Mapped[list[str]] = mapped_column(JSONB)
    chunk_total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    chunk_done: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    entity_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    relation_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    dropped_type: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    dropped_ends: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    dropped_quote: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    unreadable: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(32))
    error_message: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GraphEntity(Base):
    __tablename__ = "graph_entities"
    __table_args__ = (UniqueConstraint("build_id", "key"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    build_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("graph_builds.id", ondelete="CASCADE")
    )
    # The name with case, titles and punctuation removed: equal keys are the same entity.
    key: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(16))


class GraphRelation(Base):
    """One stated fact, kept with the page and sentence that state it."""

    __tablename__ = "graph_relations"
    __table_args__ = (
        UniqueConstraint(
            "build_id", "from_entity_id", "relation", "to_entity_id", "version_id", "page"
        ),
        Index("ix_graph_relations_build_id_created_at", "build_id", "created_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    build_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("graph_builds.id", ondelete="CASCADE")
    )
    from_entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("graph_entities.id", ondelete="CASCADE")
    )
    to_entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("graph_entities.id", ondelete="CASCADE")
    )
    relation: Mapped[str] = mapped_column(String(16))
    # Deleting or re-indexing a document removes its facts with it.
    version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("index_versions.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int] = mapped_column(Integer)
    quote: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
