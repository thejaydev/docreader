import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.constants import projects as limits
from app.db.base import Base


class ProjectSettings(Base):
    """How one project chunks and retrieves. The bounds are enforced by the database too."""

    __tablename__ = "project_settings"
    __table_args__ = (
        CheckConstraint(
            f"chunk_size BETWEEN {limits.MIN_CHUNK_SIZE} AND {limits.MAX_CHUNK_SIZE}",
            name="chunk_size_in_range",
        ),
        CheckConstraint(
            "chunk_overlap >= 0 AND chunk_overlap * 2 <= chunk_size", name="chunk_overlap_in_range"
        ),
        CheckConstraint(
            f"top_k BETWEEN {limits.MIN_TOP_K} AND {limits.MAX_TOP_K}", name="top_k_in_range"
        ),
        CheckConstraint(
            f"temperature BETWEEN {limits.MIN_TEMPERATURE} AND {limits.MAX_TEMPERATURE}",
            name="temperature_in_range",
        ),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_size: Mapped[int] = mapped_column(Integer)
    chunk_overlap: Mapped[int] = mapped_column(Integer)
    top_k: Mapped[int] = mapped_column(Integer)
    temperature: Mapped[float] = mapped_column(Float)
    settings_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
