import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.constants import projects as limits
from app.constants.documents import MAX_QUERY_LENGTH, IndexStatus, JobState, VersionState
from app.constants.projects import Strategy
from app.schemas.agent import StepResponse
from app.schemas.common import StrictRequest
from app.schemas.graph import GraphTraceResponse


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    state: JobState
    stage: str
    completed_count: int
    total_count: int
    error_code: str | None
    error_message: str | None
    created_at: datetime


class DocumentResponse(BaseModel):
    id: uuid.UUID
    name: str
    size_bytes: int
    page_count: int
    created_at: datetime
    status: IndexStatus
    error_code: str | None
    job_id: uuid.UUID | None
    indexed_pages: int | None


class UploadLimitsResponse(BaseModel):
    max_upload_mb: int


class IndexVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_size: int
    chunk_overlap: int
    embedding_model: str
    chunk_count: int
    state: VersionState
    created_at: datetime


class DocumentDetailResponse(DocumentResponse):
    index_versions: list[IndexVersionResponse]


class ProjectDocumentResponse(DocumentResponse):
    index_status: IndexStatus


class IndexingResponse(BaseModel):
    """`job` is null when the document was already indexed this way."""

    document: DocumentResponse
    job: JobResponse | None


class IndexRequest(StrictRequest):
    project_id: uuid.UUID


class SearchRequest(StrictRequest):
    # Left out, the project's strategy is used.
    strategy: Strategy | None = None
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_LENGTH)
    ]
    top_k: int | None = Field(default=None, strict=True, ge=limits.MIN_TOP_K, le=limits.MAX_TOP_K)


class SearchHitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    document_name: str
    page: int
    text: str
    distance: float | None
    semantic_rank: int | None
    keyword_rank: int | None
    rerank_score: float | None


class SearchResponse(BaseModel):
    results: list[SearchHitResponse]
    # Filled only by the graph strategy.
    graph: GraphTraceResponse | None = None
    # Filled only by the agentic strategy.
    steps: list[StepResponse] = Field(default_factory=list)
