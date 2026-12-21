import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EvalRun(Base):
    """One pass over a question set with fixed settings."""

    __tablename__ = "eval_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(64))
    dataset_hash: Mapped[str] = mapped_column(String(64))
    chunk_size: Mapped[int] = mapped_column(Integer)
    chunk_overlap: Mapped[int] = mapped_column(Integer)
    top_k: Mapped[int] = mapped_column(Integer)
    strategy: Mapped[str] = mapped_column(String(16))
    embedding_model: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(16))
    # True while queued or running and NULL afterwards, so the database allows only one.
    active: Mapped[bool | None] = mapped_column(Boolean, unique=True)
    error_code: Mapped[str | None] = mapped_column(String(32))
    with_answers: Mapped[bool] = mapped_column(Boolean)
    max_distance: Mapped[float | None] = mapped_column(Float)
    min_rerank_score: Mapped[float | None] = mapped_column(Float)
    answer_model: Mapped[str | None] = mapped_column(String(255))
    with_ragas: Mapped[bool] = mapped_column(Boolean)
    judge_model: Mapped[str | None] = mapped_column(String(255))
    judged_cases: Mapped[int] = mapped_column(Integer)
    total_cases: Mapped[int] = mapped_column(Integer)
    completed_cases: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvalResult(Base):
    """What retrieval returned for one question, and how it scored."""

    __tablename__ = "eval_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("eval_runs.id", ondelete="CASCADE"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    reference: Mapped[str] = mapped_column(Text)
    reference_pages: Mapped[list[int]] = mapped_column(JSONB)
    retrieved: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    precision: Mapped[float | None] = mapped_column(Float)
    recall: Mapped[float | None] = mapped_column(Float)
    f1: Mapped[float | None] = mapped_column(Float)
    hit: Mapped[bool | None] = mapped_column(Boolean)
    # Page scores are empty for a question the document does not answer.
    unanswerable: Mapped[bool] = mapped_column(Boolean)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    refused: Mapped[bool | None] = mapped_column(Boolean)
    reciprocal_rank: Mapped[float | None] = mapped_column(Float)
    # Empty on a retrieval-only run.
    answer: Mapped[str | None] = mapped_column(Text)
    cited_pages: Mapped[list[int] | None] = mapped_column(JSONB(none_as_null=True))
    citations_valid: Mapped[bool | None] = mapped_column(Boolean)
    seconds: Mapped[float | None] = mapped_column(Float)
    # RAGAS scores by name; a null value is a metric the judge failed to score.
    ragas: Mapped[dict[str, float | None] | None] = mapped_column(JSONB(none_as_null=True))

    @property
    def cited(self) -> bool | None:
        """Cited at least one source and no number that doesn't exist; None without an answer."""
        if self.answer is None or self.unanswerable:
            return None
        return bool(self.cited_pages) and bool(self.citations_valid)

    @property
    def cited_right_page(self) -> bool | None:
        if self.answer is None or self.unanswerable:
            return None
        return bool(set(self.cited_pages or []) & set(self.reference_pages))


class EvalDataset(Base):
    """A question set made from an uploaded PDF. The questions are only ever read together."""

    __tablename__ = "eval_datasets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    pdf_hash: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer)
    # The pages that have text, so a question can't point at one search can never find.
    text_pages: Mapped[list[int]] = mapped_column(JSONB)
    approved: Mapped[bool] = mapped_column(Boolean)
    cases: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # Ids are never handed out twice, even after a question is removed.
    next_case_number: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
