import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from app.constants.projects import MAX_OVERLAP_SHARE, Strategy
from app.core.errors import (
    ChunkOverlapTooLargeError,
    ProjectNotFoundError,
)
from app.db.models import Project, ProjectSettings
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory
from app.services.cursors import decode_cursor, encode_cursor
from app.services.strategies import StrategyCatalog


@dataclass(frozen=True)
class ProjectDefaults:
    chunk_size: int
    chunk_overlap: int
    top_k: int
    temperature: float


class ProjectService:
    """Projects and their settings. Anything that is not the caller's own looks missing."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        defaults: ProjectDefaults,
        clock: Callable[[], datetime],
        strategies: StrategyCatalog | None = None,
    ) -> None:
        self.strategies = strategies or StrategyCatalog()
        self._unit_of_work = unit_of_work
        self._defaults = defaults
        self._clock = clock

    @property
    def defaults(self) -> ProjectDefaults:
        return self._defaults

    def create_project(
        self,
        *,
        owner_id: uuid.UUID,
        name: str,
        settings: ProjectDefaults,
        description: str = "",
        default_strategy: Strategy = Strategy.SIMPLE,
    ) -> Project:
        self.strategies.require(default_strategy)
        _require_overlap_fits(settings.chunk_size, settings.chunk_overlap)
        now = self._clock()
        project = Project(
            id=uuid.uuid4(),
            owner_id=owner_id,
            name=name,
            description=description,
            default_strategy=default_strategy.value,
            created_at=now,
            updated_at=now,
            deleted_at=None,
        )
        saved_settings = ProjectSettings(
            project_id=project.id,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            top_k=settings.top_k,
            temperature=settings.temperature,
            settings_version=1,
            updated_at=now,
        )
        with self._unit_of_work() as uow:
            uow.projects.add(project, saved_settings)
            uow.commit()
        return project

    def list_projects(
        self, *, owner_id: uuid.UUID, limit: int, cursor: str | None
    ) -> tuple[list[Project], str | None]:
        after = decode_cursor(cursor) if cursor is not None else None
        with self._unit_of_work() as uow:
            # One extra row says whether anything follows this page.
            rows = uow.projects.list_newest_first(owner_id, limit + 1, after)
        page = rows[:limit]
        has_more = len(rows) > limit
        return page, encode_cursor(page[-1].created_at, page[-1].id) if has_more else None

    def get_project(self, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> Project:
        with self._unit_of_work() as uow:
            return _found(uow.projects.get(project_id, owner_id), project_id)

    def update_project(
        self,
        *,
        owner_id: uuid.UUID,
        project_id: uuid.UUID,
        name: str | None = None,
        description: str | None = None,
        default_strategy: Strategy | None = None,
    ) -> Project:
        if default_strategy is not None:
            self.strategies.require(default_strategy)
        requested = {
            "name": name,
            "description": description,
            "default_strategy": default_strategy.value if default_strategy else None,
        }
        with self._unit_of_work() as uow:
            project = self._locked(uow, owner_id, project_id)
            if _apply(project, requested):
                project.updated_at = self._clock()
                uow.projects.flush()
                uow.commit()
            return project

    def delete_project(self, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> None:
        with self._unit_of_work() as uow:
            self._locked(uow, owner_id, project_id).deleted_at = self._clock()
            uow.commit()

    def get_settings(self, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> ProjectSettings:
        with self._unit_of_work() as uow:
            _found(uow.projects.get(project_id, owner_id), project_id)
            return uow.projects.get_settings(project_id)

    def update_settings(
        self,
        *,
        owner_id: uuid.UUID,
        project_id: uuid.UUID,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        top_k: int | None = None,
        temperature: float | None = None,
    ) -> ProjectSettings:
        requested = {
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
            "top_k": top_k,
            "temperature": temperature,
        }
        with self._unit_of_work() as uow:
            self._locked(uow, owner_id, project_id)
            settings = uow.projects.get_settings(project_id)
            new_size = chunk_size if chunk_size is not None else settings.chunk_size
            new_overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap
            _require_overlap_fits(new_size, new_overlap)
            if _apply(settings, requested):
                settings.settings_version += 1
                settings.updated_at = self._clock()
                uow.commit()
            return settings

    @staticmethod
    def _locked(uow: AuthUnitOfWork, owner_id: uuid.UUID, project_id: uuid.UUID) -> Project:
        return _found(uow.projects.get_for_update(project_id, owner_id), project_id)


def _require_overlap_fits(chunk_size: int, chunk_overlap: int) -> None:
    if chunk_overlap > chunk_size * MAX_OVERLAP_SHARE:
        raise ChunkOverlapTooLargeError()


def _found(project: Project | None, project_id: uuid.UUID) -> Project:
    if project is None:
        raise ProjectNotFoundError(f"No project {project_id} for this user.")
    return project


def _apply(row: Project | ProjectSettings, requested: Mapping[str, object]) -> bool:
    """Set the values that were sent and differ; say whether anything changed."""
    changed = False
    for field, value in requested.items():
        if value is not None and getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
    return changed
