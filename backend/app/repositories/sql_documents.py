import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.orm import Session

from app.constants.documents import ACTIVE_JOB_STATES, JobState, VersionState
from app.db.models import Document, IndexVersion, Job, Project, ProjectDocument
from app.repositories.protocols import ListPosition


class SqlDocumentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, document: Document) -> None:
        self._session.add(document)
        self._session.flush()

    def get(self, document_id: uuid.UUID, owner_id: uuid.UUID) -> Document | None:
        statement = select(Document).where(
            Document.id == document_id, Document.owner_id == owner_id
        )
        return self._session.scalars(statement).first()

    def get_by_hash(self, owner_id: uuid.UUID, sha256: str) -> Document | None:
        statement = select(Document).where(Document.owner_id == owner_id, Document.sha256 == sha256)
        return self._session.scalars(statement).first()

    def count(self, owner_id: uuid.UUID) -> int:
        statement = select(func.count()).select_from(Document).where(Document.owner_id == owner_id)
        return self._session.scalar(statement) or 0

    def count_all(self) -> int:
        return self._session.scalar(select(func.count()).select_from(Document)) or 0

    def count_in_live_projects(self, owner_id: uuid.UUID) -> int:
        statement = (
            select(func.count(func.distinct(ProjectDocument.document_id)))
            .join(Project, Project.id == ProjectDocument.project_id)
            .where(Project.owner_id == owner_id, Project.deleted_at.is_(None))
        )
        return self._session.scalar(statement) or 0

    def delete(self, document: Document) -> None:
        # The database removes the links, index versions and jobs along with it.
        self._session.execute(delete(Document).where(Document.id == document.id))

    def list_newest_first(
        self, owner_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[Document]:
        statement = select(Document).where(Document.owner_id == owner_id)
        if after is not None:
            statement = statement.where(tuple_(Document.created_at, Document.id) < after)
        statement = statement.order_by(Document.created_at.desc(), Document.id.desc())
        return list(self._session.scalars(statement.limit(limit)))

    def link(self, project_id: uuid.UUID, document_id: uuid.UUID, now: datetime) -> None:
        if not self.is_linked(project_id, document_id):
            self._session.add(
                ProjectDocument(project_id=project_id, document_id=document_id, added_at=now)
            )
            self._session.flush()

    def unlink(self, project_id: uuid.UUID, document_id: uuid.UUID) -> None:
        self._session.execute(
            delete(ProjectDocument).where(
                ProjectDocument.project_id == project_id,
                ProjectDocument.document_id == document_id,
            )
        )

    def is_linked(self, project_id: uuid.UUID, document_id: uuid.UUID) -> bool:
        return self._session.get(ProjectDocument, (project_id, document_id)) is not None

    def list_in_project(
        self, project_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[tuple[Document, datetime]]:
        statement = (
            select(Document, ProjectDocument.added_at)
            .join(ProjectDocument, ProjectDocument.document_id == Document.id)
            .where(ProjectDocument.project_id == project_id)
        )
        if after is not None:
            statement = statement.where(tuple_(ProjectDocument.added_at, Document.id) < after)
        statement = statement.order_by(ProjectDocument.added_at.desc(), Document.id.desc())
        return [(row[0], row[1]) for row in self._session.execute(statement.limit(limit))]

    def add_version(self, version: IndexVersion) -> None:
        self._session.add(version)
        self._session.flush()

    def get_version(self, version_id: uuid.UUID) -> IndexVersion | None:
        return self._session.get(IndexVersion, version_id)

    def find_version(
        self, document_id: uuid.UUID, chunk_size: int, chunk_overlap: int, embedding_model: str
    ) -> IndexVersion | None:
        statement = select(IndexVersion).where(
            IndexVersion.document_id == document_id,
            IndexVersion.chunk_size == chunk_size,
            IndexVersion.chunk_overlap == chunk_overlap,
            IndexVersion.embedding_model == embedding_model,
        )
        return self._session.scalars(statement).first()

    def versions_of(self, document_id: uuid.UUID) -> list[IndexVersion]:
        statement = (
            select(IndexVersion)
            .where(IndexVersion.document_id == document_id)
            .order_by(IndexVersion.created_at)
        )
        return list(self._session.scalars(statement))

    def ready_versions(
        self, project_id: uuid.UUID, chunk_size: int, chunk_overlap: int, embedding_model: str
    ) -> dict[uuid.UUID, Document]:
        statement = (
            select(IndexVersion.id, Document)
            .join(Document, Document.id == IndexVersion.document_id)
            .join(ProjectDocument, ProjectDocument.document_id == Document.id)
            .where(
                ProjectDocument.project_id == project_id,
                IndexVersion.chunk_size == chunk_size,
                IndexVersion.chunk_overlap == chunk_overlap,
                IndexVersion.embedding_model == embedding_model,
                IndexVersion.state == VersionState.READY,
            )
        )
        return {row[0]: row[1] for row in self._session.execute(statement)}


class SqlJobRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, job: Job) -> None:
        self._session.add(job)
        self._session.flush()

    def get(self, job_id: uuid.UUID) -> Job | None:
        return self._session.get(Job, job_id)

    def active_for_document(self, document_id: uuid.UUID) -> Job | None:
        statement = select(Job).where(
            Job.document_id == document_id, Job.state.in_(ACTIVE_JOB_STATES)
        )
        return self._session.scalars(statement).first()

    def active_for_version(self, version_id: uuid.UUID) -> Job | None:
        statement = select(Job).where(
            Job.index_version_id == version_id, Job.state.in_(ACTIVE_JOB_STATES)
        )
        return self._session.scalars(statement).first()

    def latest_for_document(self, document_id: uuid.UUID) -> Job | None:
        statement = (
            select(Job)
            .where(Job.document_id == document_id)
            .order_by(Job.created_at.desc(), Job.id.desc())
        )
        return self._session.scalars(statement.limit(1)).first()

    def claim_next(self, now: datetime) -> Job | None:
        """Take the oldest queued job; rows another worker holds are skipped, never shared."""
        statement = (
            select(Job)
            .where(Job.state == JobState.QUEUED)
            .order_by(Job.created_at, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = self._session.scalars(statement).first()
        if job is not None:
            job.state = JobState.RUNNING.value
            job.started_at = now
        return job

    def running(self) -> list[Job]:
        return list(self._session.scalars(select(Job).where(Job.state == JobState.RUNNING)))
