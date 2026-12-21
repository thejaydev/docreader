import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.constants.graph import GraphStatus


class GraphBuildResponse(BaseModel):
    """How a build went. The dropped counts are replies the model gave that did not check out."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    state: str
    model: str
    chunk_total: int
    chunk_done: int
    entity_count: int
    relation_count: int
    dropped_type: int
    dropped_ends: int
    dropped_quote: int
    unreadable: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class GraphStatusResponse(BaseModel):
    status: GraphStatus
    # A finished graph exists, whatever the latest build did.
    usable: bool
    # The sources have changed since the finished graph was built.
    out_of_date: bool
    build: GraphBuildResponse | None


class RelationResponse(BaseModel):
    id: uuid.UUID
    source_name: str
    source_type: str
    relation: str
    target_name: str
    target_type: str
    document_id: uuid.UUID
    document_name: str
    page: int
    quote: str


class GraphNodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    type: str
    hops: int


class GraphEdgeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: str
    relation: str
    target: str
    document_name: str
    page: int
    quote: str
    hops: int


class GraphTraceResponse(BaseModel):
    """What a graph search did: the entities it found in the question and where it walked."""

    seeds: list[str]
    nodes: list[GraphNodeResponse]
    edges: list[GraphEdgeResponse]
