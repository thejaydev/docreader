"""In-memory stand-in for the project repository."""

import uuid
from typing import TYPE_CHECKING

from app.core.errors import ProjectNameTakenError
from app.db.models import Project, ProjectSettings
from app.repositories.protocols import ListPosition

if TYPE_CHECKING:
    from tests.fakes.auth import InMemoryAuthStore


class InMemoryProjects:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, project: Project, settings: ProjectSettings) -> None:
        self._store.projects[project.id] = project
        self._store.project_settings[project.id] = settings
        self.flush()

    def flush(self) -> None:
        live = [
            (p.owner_id, p.name.lower())
            for p in self._store.projects.values()
            if p.deleted_at is None
        ]
        if len(live) != len(set(live)):
            raise ProjectNameTakenError("The owner already uses that name.")

    def get(self, project_id: uuid.UUID, owner_id: uuid.UUID) -> Project | None:
        project = self._store.projects.get(project_id)
        if project is None or project.owner_id != owner_id or project.deleted_at is not None:
            return None
        return project

    def get_for_update(self, project_id: uuid.UUID, owner_id: uuid.UUID) -> Project | None:
        return self.get(project_id, owner_id)

    def get_settings(self, project_id: uuid.UUID) -> ProjectSettings:
        return self._store.project_settings[project_id]

    def count_live(self, owner_id: uuid.UUID) -> int:
        return sum(
            p.owner_id == owner_id and p.deleted_at is None for p in self._store.projects.values()
        )

    def list_newest_first(
        self, owner_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[Project]:
        mine = sorted(
            (
                p
                for p in self._store.projects.values()
                if p.owner_id == owner_id and p.deleted_at is None
            ),
            key=lambda p: (p.created_at, p.id),
            reverse=True,
        )
        if after is not None:
            mine = [p for p in mine if (p.created_at, p.id) < after]
        return mine[:limit]
