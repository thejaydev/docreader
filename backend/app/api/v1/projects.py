import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import CurrentUser, ProjectServiceDep, limit_api_calls
from app.constants import projects as limits
from app.schemas.common import CursorPage
from app.schemas.projects import (
    CreateProjectRequest,
    ProjectResponse,
    ProjectSettingsResponse,
    UpdateProjectRequest,
    UpdateSettingsRequest,
)
from app.services.projects import ProjectDefaults

router = APIRouter(prefix="/projects", tags=["projects"], dependencies=[Depends(limit_api_calls)])


@router.post("", response_model=ProjectResponse, status_code=201)
def create_project(
    body: CreateProjectRequest, user: CurrentUser, projects: ProjectServiceDep
) -> ProjectResponse:
    """Create a project with the settings chosen for it."""
    project = projects.create_project(
        owner_id=user.id,
        name=body.name,
        settings=ProjectDefaults(
            chunk_size=body.chunk_size,
            chunk_overlap=body.chunk_overlap,
            top_k=body.top_k,
            temperature=body.temperature,
        ),
        description=body.description,
        default_strategy=body.default_strategy,
    )
    return ProjectResponse.model_validate(project)


@router.get("", response_model=CursorPage[ProjectResponse])
def list_projects(
    user: CurrentUser,
    projects: ProjectServiceDep,
    limit: Annotated[int, Query(ge=1, le=limits.MAX_PAGE_SIZE)] = limits.DEFAULT_PAGE_SIZE,
    cursor: Annotated[str | None, Query(max_length=limits.MAX_CURSOR_LENGTH)] = None,
) -> CursorPage[ProjectResponse]:
    """My projects, newest first. Pass `next_cursor` back as `cursor` to load more."""
    items, next_cursor = projects.list_projects(owner_id=user.id, limit=limit, cursor=cursor)
    return CursorPage[ProjectResponse](
        items=[ProjectResponse.model_validate(item) for item in items], next_cursor=next_cursor
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: uuid.UUID, user: CurrentUser, projects: ProjectServiceDep
) -> ProjectResponse:
    """One of my projects."""
    return ProjectResponse.model_validate(
        projects.get_project(owner_id=user.id, project_id=project_id)
    )


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: uuid.UUID,
    body: UpdateProjectRequest,
    user: CurrentUser,
    projects: ProjectServiceDep,
) -> ProjectResponse:
    """Change a project's name, description or default strategy."""
    project = projects.update_project(
        owner_id=user.id,
        project_id=project_id,
        name=body.name,
        description=body.description,
        default_strategy=body.default_strategy,
    )
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=204, response_class=Response)
def delete_project(project_id: uuid.UUID, user: CurrentUser, projects: ProjectServiceDep) -> None:
    """Delete a project. It disappears from every route and its name can be reused."""
    projects.delete_project(owner_id=user.id, project_id=project_id)


@router.get("/{project_id}/settings", response_model=ProjectSettingsResponse)
def get_project_settings(
    project_id: uuid.UUID, user: CurrentUser, projects: ProjectServiceDep
) -> ProjectSettingsResponse:
    """A project's chunking and retrieval settings."""
    return ProjectSettingsResponse.model_validate(
        projects.get_settings(owner_id=user.id, project_id=project_id)
    )


@router.patch("/{project_id}/settings", response_model=ProjectSettingsResponse)
def update_project_settings(
    project_id: uuid.UUID,
    body: UpdateSettingsRequest,
    user: CurrentUser,
    projects: ProjectServiceDep,
) -> ProjectSettingsResponse:
    """Change some of a project's settings."""
    settings = projects.update_settings(
        owner_id=user.id,
        project_id=project_id,
        chunk_size=body.chunk_size,
        chunk_overlap=body.chunk_overlap,
        top_k=body.top_k,
        temperature=body.temperature,
    )
    return ProjectSettingsResponse.model_validate(settings)
