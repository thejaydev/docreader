import uuid
from datetime import datetime

from sqlalchemy import delete, select, tuple_
from sqlalchemy.orm import Session

from app.constants.graph import ACTIVE_GRAPH_STATES, GraphState
from app.db.models import GraphBuild, GraphEntity, GraphRelation
from app.repositories.protocols import ListPosition


class SqlGraphRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_build(self, build: GraphBuild) -> None:
        self._session.add(build)
        self._session.flush()

    def get_build(self, build_id: uuid.UUID) -> GraphBuild | None:
        return self._session.get(GraphBuild, build_id)

    def active_build(self, project_id: uuid.UUID) -> GraphBuild | None:
        statement = select(GraphBuild).where(
            GraphBuild.project_id == project_id, GraphBuild.state.in_(ACTIVE_GRAPH_STATES)
        )
        return self._session.scalars(statement).first()

    def latest_build(self, project_id: uuid.UUID) -> GraphBuild | None:
        statement = (
            select(GraphBuild)
            .where(GraphBuild.project_id == project_id)
            .order_by(GraphBuild.created_at.desc(), GraphBuild.id.desc())
            .limit(1)
        )
        return self._session.scalars(statement).first()

    def current_build(self, project_id: uuid.UUID) -> GraphBuild | None:
        statement = (
            select(GraphBuild)
            .where(GraphBuild.project_id == project_id, GraphBuild.state == GraphState.READY)
            .order_by(GraphBuild.finished_at.desc(), GraphBuild.id.desc())
            .limit(1)
        )
        return self._session.scalars(statement).first()

    def claim_next(self, now: datetime) -> GraphBuild | None:
        """Take the oldest queued build; rows another worker holds are skipped, never shared."""
        statement = (
            select(GraphBuild)
            .where(GraphBuild.state == GraphState.QUEUED)
            .order_by(GraphBuild.created_at, GraphBuild.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        build = self._session.scalars(statement).first()
        if build is not None:
            build.state = GraphState.RUNNING.value
            build.started_at = now
        return build

    def running(self) -> list[GraphBuild]:
        statement = select(GraphBuild).where(GraphBuild.state == GraphState.RUNNING)
        return list(self._session.scalars(statement))

    def add_entities(self, entities: list[GraphEntity]) -> None:
        self._session.add_all(entities)
        self._session.flush()

    def add_relations(self, relations: list[GraphRelation]) -> None:
        self._session.add_all(relations)
        self._session.flush()

    def entities_of(self, build_id: uuid.UUID) -> list[GraphEntity]:
        statement = select(GraphEntity).where(GraphEntity.build_id == build_id)
        return list(self._session.scalars(statement.order_by(GraphEntity.key)))

    def relations_of(self, build_id: uuid.UUID) -> list[GraphRelation]:
        statement = select(GraphRelation).where(GraphRelation.build_id == build_id)
        return list(self._session.scalars(statement.order_by(GraphRelation.id)))

    def relations_page(
        self, build_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[GraphRelation]:
        statement = select(GraphRelation).where(GraphRelation.build_id == build_id)
        if after is not None:
            statement = statement.where(tuple_(GraphRelation.created_at, GraphRelation.id) < after)
        statement = statement.order_by(GraphRelation.created_at.desc(), GraphRelation.id.desc())
        return list(self._session.scalars(statement.limit(limit)))

    def delete_builds_except(self, project_id: uuid.UUID, keep_id: uuid.UUID) -> None:
        self._session.execute(
            delete(GraphBuild).where(
                GraphBuild.project_id == project_id,
                GraphBuild.id != keep_id,
                GraphBuild.state.not_in(ACTIVE_GRAPH_STATES),
            )
        )
