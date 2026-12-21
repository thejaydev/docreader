import uuid

from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ProjectNameTakenError
from app.db.models import Project, ProjectSettings
from app.db.models.project import NAME_INDEX
from app.repositories.protocols import ListPosition
from app.repositories.sql_auth import violated_constraint


class SqlProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, project: Project, settings: ProjectSettings) -> None:
        self._session.add(project)
        self.flush()
        self._session.add(settings)
        self.flush()

    def flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            if violated_constraint(error) == NAME_INDEX:
                raise ProjectNameTakenError("The owner already uses that name.") from error
            raise

    def get(self, project_id: uuid.UUID, owner_id: uuid.UUID) -> Project | None:
        statement = select(Project).where(
            Project.id == project_id,
            Project.owner_id == owner_id,
            Project.deleted_at.is_(None),
        )
        return self._session.scalars(statement).first()

    def get_for_update(self, project_id: uuid.UUID, owner_id: uuid.UUID) -> Project | None:
        statement = (
            select(Project)
            .where(
                Project.id == project_id,
                Project.owner_id == owner_id,
                Project.deleted_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).first()

    def get_settings(self, project_id: uuid.UUID) -> ProjectSettings:
        return self._session.get_one(ProjectSettings, project_id)

    def count_live(self, owner_id: uuid.UUID) -> int:
        statement = (
            select(func.count())
            .select_from(Project)
            .where(Project.owner_id == owner_id, Project.deleted_at.is_(None))
        )
        return self._session.scalar(statement) or 0

    def list_newest_first(
        self, owner_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[Project]:
        statement = select(Project).where(
            Project.owner_id == owner_id, Project.deleted_at.is_(None)
        )
        if after is not None:
            statement = statement.where(tuple_(Project.created_at, Project.id) < after)
        statement = statement.order_by(Project.created_at.desc(), Project.id.desc()).limit(limit)
        return list(self._session.scalars(statement))
