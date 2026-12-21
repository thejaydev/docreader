import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    CurrentUser,
    GraphBuildServiceDep,
    JobRunnerDep,
    limit_api_calls,
)
from app.constants import projects as limits
from app.schemas.common import CursorPage
from app.schemas.graph import GraphBuildResponse, GraphStatusResponse, RelationResponse

router = APIRouter(tags=["graph"], dependencies=[Depends(limit_api_calls)])


@router.post("/projects/{project_id}/graph", response_model=GraphBuildResponse, status_code=202)
def build_graph(
    project_id: uuid.UUID, user: CurrentUser, graphs: GraphBuildServiceDep, runner: JobRunnerDep
) -> GraphBuildResponse:
    """Start building the project's knowledge graph from its ready sources."""
    build = graphs.start_build(owner_id=user.id, project_id=project_id)
    runner.wake()
    return GraphBuildResponse.model_validate(build)


@router.get("/projects/{project_id}/graph", response_model=GraphStatusResponse)
def get_graph(
    project_id: uuid.UUID, user: CurrentUser, graphs: GraphBuildServiceDep
) -> GraphStatusResponse:
    """The latest build, its counts and progress, and whether the graph can be searched."""
    view = graphs.status(owner_id=user.id, project_id=project_id)
    return GraphStatusResponse(
        status=view.status,
        usable=view.usable,
        out_of_date=view.out_of_date,
        build=GraphBuildResponse.model_validate(view.build) if view.build else None,
    )


@router.get("/projects/{project_id}/graph/relations", response_model=CursorPage[RelationResponse])
def list_relations(
    project_id: uuid.UUID,
    user: CurrentUser,
    graphs: GraphBuildServiceDep,
    limit: Annotated[int, Query(ge=1, le=limits.MAX_PAGE_SIZE)] = limits.DEFAULT_PAGE_SIZE,
    cursor: Annotated[str | None, Query(max_length=limits.MAX_CURSOR_LENGTH)] = None,
) -> CursorPage[RelationResponse]:
    """The relationships in the searchable graph, each with the page and sentence it came from."""
    items, next_cursor = graphs.relations(
        owner_id=user.id, project_id=project_id, limit=limit, cursor=cursor
    )
    return CursorPage[RelationResponse](
        items=[RelationResponse.model_validate(item, from_attributes=True) for item in items],
        next_cursor=next_cursor,
    )
