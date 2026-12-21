import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.constants import projects as limits
from app.constants.projects import Strategy
from app.evaluation.constants import (
    MAX_ID_LENGTH,
    MAX_JUDGED_PASSAGE_CHARACTERS,
    MAX_TEXT_LENGTH,
    RunState,
)
from app.schemas.agent import StepResponse


class CaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    question: str
    reference: str
    reference_pages: list[int]
    category: str
    smoke: bool
    unanswerable: bool


class DatasetResponse(BaseModel):
    id: str
    title: str
    description: str
    question_count: int
    page_count: int | None
    approved: bool
    builtin: bool


class DatasetDetailResponse(DatasetResponse):
    cases: list[CaseResponse]


class DatasetList(BaseModel):
    items: list[DatasetResponse]


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH)
]
Pages = Annotated[list[int], Field(max_length=20)]


class CaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Text
    reference: Text
    reference_pages: Pages = Field(default_factory=list)
    unanswerable: bool = False


class CaseChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Text | None = None
    reference: Text | None = None
    reference_pages: Pages | None = None
    unanswerable: bool | None = None


class StartRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1, max_length=MAX_ID_LENGTH, pattern=r"^[a-z0-9-]+$")
    chunk_size: int = Field(ge=limits.MIN_CHUNK_SIZE, le=limits.MAX_CHUNK_SIZE)
    chunk_overlap: int = Field(ge=0)
    top_k: int = Field(ge=limits.MIN_TOP_K, le=limits.MAX_TOP_K)
    with_answers: bool = False
    with_ragas: bool = False
    strategy: Strategy = Strategy.SIMPLE
    # One of the configured models; unset uses the strategy's own (the graph model for Graph RAG).
    answer_model: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def a_model_needs_answers(self) -> Self:
        if self.answer_model is not None and not self.with_answers:
            raise ValueError("An answer model can only be chosen for a run with answers.")
        return self

    @model_validator(mode="after")
    def overlap_fits_the_chunk(self) -> Self:
        if self.chunk_overlap > self.chunk_size * limits.MAX_OVERLAP_SHARE:
            raise ValueError("The overlap may be at most half the chunk size.")
        return self

    @model_validator(mode="after")
    def the_judge_can_read_what_it_scores(self) -> Self:
        if not self.with_ragas:
            return self
        if not self.with_answers:
            raise ValueError("RAGAS scores need generated answers.")
        if self.chunk_size * self.top_k > MAX_JUDGED_PASSAGE_CHARACTERS:
            raise ValueError(
                f"For RAGAS, chunk size times top-k may be at most {MAX_JUDGED_PASSAGE_CHARACTERS}."
            )
        return self


class ScoresResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scored: int
    precision: float
    recall: float
    f1: float
    hit_rate: float
    mrr: float


class AnswerScoresResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    answered: int
    cited_rate: float
    right_page_rate: float
    mean_seconds: float | None


class MetricResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    mean: float | None
    scored: int
    failed: int


class RefusalsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    unanswerable: int
    refused_correctly: int
    answerable: int
    wrongly_refused: int


class RunResponse(BaseModel):
    id: uuid.UUID
    dataset_id: str
    dataset_hash: str
    chunk_size: int
    chunk_overlap: int
    top_k: int
    strategy: Strategy
    embedding_model: str
    state: RunState
    error_code: str | None
    with_answers: bool
    max_distance: float | None
    min_rerank_score: float | None
    answer_model: str | None
    with_ragas: bool
    judge_model: str | None
    judged_cases: int
    total_cases: int
    completed_cases: int
    created_at: datetime
    finished_at: datetime | None
    scores: ScoresResponse | None
    answers: AnswerScoresResponse | None
    ragas: list[MetricResponse] | None
    refusals: RefusalsResponse | None
    mean_steps: float | None = None


class RunList(BaseModel):
    items: list[RunResponse]


class ResultSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    case_id: str
    question: str
    unanswerable: bool
    refused: bool | None
    precision: float | None
    recall: float | None
    f1: float | None
    hit: bool | None
    reciprocal_rank: float | None
    # Empty on a retrieval-only run.
    cited: bool | None
    cited_right_page: bool | None
    seconds: float | None
    ragas: dict[str, float | None] | None


class RunDetailResponse(RunResponse):
    cases: list[ResultSummary]


class RetrievedPassage(BaseModel):
    page: int
    distance: float | None
    text: str
    # Missing on results saved before hybrid search existed.
    semantic_rank: int | None = None
    keyword_rank: int | None = None
    rerank_score: float | None = None


class ResultDetailResponse(ResultSummary):
    reference: str
    reference_pages: list[int]
    retrieved: list[RetrievedPassage]
    answer: str | None
    cited_pages: list[int] | None
    citations_valid: bool | None
    steps: list[StepResponse]
