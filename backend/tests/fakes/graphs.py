"""In-memory stand-in for the graph repository."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from app.constants.graph import ACTIVE_GRAPH_STATES, GraphState
from app.db.models import GraphBuild, GraphEntity, GraphRelation
from app.repositories.protocols import ListPosition

if TYPE_CHECKING:
    from tests.fakes.auth import InMemoryAuthStore


class InMemoryGraphs:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add_build(self, build: GraphBuild) -> None:
        self._store.graph_builds[build.id] = build

    def get_build(self, build_id: uuid.UUID) -> GraphBuild | None:
        return self._store.graph_builds.get(build_id)

    def _of(self, project_id: uuid.UUID) -> list[GraphBuild]:
        # Insertion order: the test clock does not move, so timestamps alone cannot tell them apart.
        return [b for b in self._store.graph_builds.values() if b.project_id == project_id]

    def active_build(self, project_id: uuid.UUID) -> GraphBuild | None:
        return next((b for b in self._of(project_id) if b.state in ACTIVE_GRAPH_STATES), None)

    def latest_build(self, project_id: uuid.UUID) -> GraphBuild | None:
        builds = self._of(project_id)
        return builds[-1] if builds else None

    def current_build(self, project_id: uuid.UUID) -> GraphBuild | None:
        ready = [b for b in self._of(project_id) if b.state == GraphState.READY]
        return max(reversed(ready), key=lambda b: b.finished_at or datetime.min) if ready else None

    def claim_next(self, now: datetime) -> GraphBuild | None:
        queued = [b for b in self._store.graph_builds.values() if b.state == GraphState.QUEUED]
        if not queued:
            return None
        build = queued[0]
        build.state = GraphState.RUNNING.value
        build.started_at = now
        return build

    def running(self) -> list[GraphBuild]:
        return [b for b in self._store.graph_builds.values() if b.state == GraphState.RUNNING]

    def add_entities(self, entities: list[GraphEntity]) -> None:
        for entity in entities:
            self._store.graph_entities[entity.id] = entity

    def add_relations(self, relations: list[GraphRelation]) -> None:
        for relation in relations:
            self._store.graph_relations[relation.id] = relation

    def entities_of(self, build_id: uuid.UUID) -> list[GraphEntity]:
        mine = [e for e in self._store.graph_entities.values() if e.build_id == build_id]
        return sorted(mine, key=lambda e: e.key)

    def relations_of(self, build_id: uuid.UUID) -> list[GraphRelation]:
        mine = [r for r in self._store.graph_relations.values() if r.build_id == build_id]
        return sorted(mine, key=lambda r: r.id)

    def relations_page(
        self, build_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[GraphRelation]:
        rows = sorted(self.relations_of(build_id), key=lambda r: (r.created_at, r.id), reverse=True)
        if after is not None:
            rows = [r for r in rows if (r.created_at, r.id) < after]
        return rows[:limit]

    def delete_builds_except(self, project_id: uuid.UUID, keep_id: uuid.UUID) -> None:
        for build in self._of(project_id):
            if build.id != keep_id and build.state not in ACTIVE_GRAPH_STATES:
                del self._store.graph_builds[build.id]
                for table in (self._store.graph_entities, self._store.graph_relations):
                    for key in [k for k, row in table.items() if row.build_id == build.id]:
                        del table[key]
