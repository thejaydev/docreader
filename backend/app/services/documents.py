import hashlib
import logging
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.constants.documents import (
    MAX_FILE_NAME_LENGTH,
    IndexStatus,
    JobState,
    VersionState,
)
from app.core.errors import (
    DocumentBusyError,
    DocumentLimitError,
    DocumentNotFoundError,
    JobNotFoundError,
    ProjectNotFoundError,
    VectorStoreUnavailableError,
)
from app.db.models import Document, IndexVersion, Job, ProjectSettings
from app.providers.chroma import VectorStoreServer
from app.providers.pdf import count_pages
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory
from app.services.cursors import decode_cursor, encode_cursor
from app.services.projects import ProjectDefaults
from app.services.storage import DocumentFiles

logger = logging.getLogger(__name__)

DEFAULT_FILE_NAME = "document.pdf"


@dataclass(frozen=True)
class DocumentView:
    document: Document
    status: IndexStatus
    error_code: str | None
    job_id: uuid.UUID | None
    indexed_pages: int | None


class DocumentService:
    """A user's uploaded PDFs. Changes lock the user row, so simultaneous requests queue up."""

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        files: DocumentFiles,
        vectors: VectorStoreServer,
        defaults: ProjectDefaults,
        embedding_model: str,
        max_pages: int,
        max_documents: int,
        clock: Callable[[], datetime],
    ) -> None:
        self._unit_of_work = unit_of_work
        self._files = files
        self._vectors = vectors
        self._defaults = defaults
        self._embedding_model = embedding_model
        self._max_pages = max_pages
        self._max_documents = max_documents
        self._clock = clock

    def upload(
        self,
        *,
        owner_id: uuid.UUID,
        name: str,
        content: bytes,
        project_id: uuid.UUID | None = None,
    ) -> tuple[DocumentView, Job | None]:
        """Store a PDF once per user and queue indexing when it is needed."""
        page_count = count_pages(content, self._max_pages)
        digest = hashlib.sha256(content).hexdigest()
        now = self._clock()
        saved_key: uuid.UUID | None = None
        try:
            with self._unit_of_work() as uow:
                uow.users.get_for_update(owner_id)
                chunking = self._chunking(uow, owner_id, project_id)
                document = uow.documents.get_by_hash(owner_id, digest)
                if document is None:
                    if uow.documents.count(owner_id) >= self._max_documents:
                        raise DocumentLimitError()
                    document = Document(
                        id=uuid.uuid4(),
                        owner_id=owner_id,
                        sha256=digest,
                        original_name=_safe_name(name),
                        storage_key=uuid.uuid4(),
                        size_bytes=len(content),
                        page_count=page_count,
                        created_at=now,
                    )
                    self._files.save(owner_id, document.storage_key, content)
                    saved_key = document.storage_key
                    uow.documents.add(document)
                if project_id is not None:
                    uow.documents.link(project_id, document.id, now)
                job = self._ensure_indexed(uow, document, chunking)
                view = self._view(uow, document)
                uow.commit()
        except BaseException:
            if saved_key is not None:
                self._files.delete(owner_id, saved_key)
            raise
        return view, job

    def list_documents(
        self, *, owner_id: uuid.UUID, limit: int, cursor: str | None
    ) -> tuple[list[DocumentView], str | None]:
        after = decode_cursor(cursor) if cursor is not None else None
        with self._unit_of_work() as uow:
            rows = uow.documents.list_newest_first(owner_id, limit + 1, after)
            page = rows[:limit]
            views = [self._view(uow, document) for document in page]
        more = len(rows) > limit
        return views, encode_cursor(page[-1].created_at, page[-1].id) if more else None

    def get_document(
        self, *, owner_id: uuid.UUID, document_id: uuid.UUID
    ) -> tuple[DocumentView, list[IndexVersion]]:
        with self._unit_of_work() as uow:
            document = _owned(uow, owner_id, document_id)
            return self._view(uow, document), uow.documents.versions_of(document.id)

    def delete_document(self, *, owner_id: uuid.UUID, document_id: uuid.UUID) -> None:
        with self._unit_of_work() as uow:
            uow.users.get_for_update(owner_id)
            document = _owned(uow, owner_id, document_id)
            if uow.jobs.active_for_document(document.id) is not None:
                raise DocumentBusyError()
            version_ids = [version.id for version in uow.documents.versions_of(document.id)]
            uow.documents.delete(document)
            uow.commit()
        # Once the rows are gone nothing can reach these, so a failure here only leaves clutter.
        self._files.delete(owner_id, document.storage_key)
        try:
            self._vectors.delete_versions(version_ids)
        except VectorStoreUnavailableError:
            logger.error("chunks_not_removed", extra={"document_id": str(document_id)})

    def list_project_documents(
        self, *, owner_id: uuid.UUID, project_id: uuid.UUID, limit: int, cursor: str | None
    ) -> tuple[list[tuple[DocumentView, IndexStatus]], str | None]:
        after = decode_cursor(cursor) if cursor is not None else None
        with self._unit_of_work() as uow:
            chunking = self._chunking(uow, owner_id, project_id)
            rows = uow.documents.list_in_project(project_id, limit + 1, after)
            page = rows[:limit]
            items = [
                (self._view(uow, document), self._index_status(uow, document, chunking))
                for document, _ in page
            ]
        more = len(rows) > limit
        return items, encode_cursor(page[-1][1], page[-1][0].id) if more else None

    def add_to_project(
        self, *, owner_id: uuid.UUID, project_id: uuid.UUID, document_id: uuid.UUID
    ) -> None:
        with self._unit_of_work() as uow:
            uow.users.get_for_update(owner_id)
            self._chunking(uow, owner_id, project_id)
            document = _owned(uow, owner_id, document_id)
            uow.documents.link(project_id, document.id, self._clock())
            uow.commit()

    def remove_from_project(
        self, *, owner_id: uuid.UUID, project_id: uuid.UUID, document_id: uuid.UUID
    ) -> None:
        with self._unit_of_work() as uow:
            uow.users.get_for_update(owner_id)
            self._chunking(uow, owner_id, project_id)
            uow.documents.unlink(project_id, _owned(uow, owner_id, document_id).id)
            uow.commit()

    def request_index(
        self, *, owner_id: uuid.UUID, document_id: uuid.UUID, project_id: uuid.UUID
    ) -> tuple[DocumentView, Job | None]:
        """Queue indexing with a project's chunking; asking twice gives the same job."""
        with self._unit_of_work() as uow:
            uow.users.get_for_update(owner_id)
            chunking = self._chunking(uow, owner_id, project_id)
            document = _owned(uow, owner_id, document_id)
            if not uow.documents.is_linked(project_id, document.id):
                raise DocumentNotFoundError(f"Document {document_id} is not in that project.")
            job = self._ensure_indexed(uow, document, chunking)
            view = self._view(uow, document)
            uow.commit()
        return view, job

    def get_job(self, *, owner_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        with self._unit_of_work() as uow:
            job = uow.jobs.get(job_id)
            if job is None or job.owner_id != owner_id:
                raise JobNotFoundError(f"No job {job_id} for this user.")
            return job

    def _chunking(
        self, uow: AuthUnitOfWork, owner_id: uuid.UUID, project_id: uuid.UUID | None
    ) -> ProjectSettings | ProjectDefaults:
        if project_id is None:
            return self._defaults
        if uow.projects.get(project_id, owner_id) is None:
            raise ProjectNotFoundError(f"No project {project_id} for this user.")
        return uow.projects.get_settings(project_id)

    def _version(
        self,
        uow: AuthUnitOfWork,
        document: Document,
        chunking: ProjectSettings | ProjectDefaults,
    ) -> IndexVersion | None:
        return uow.documents.find_version(
            document.id, chunking.chunk_size, chunking.chunk_overlap, self._embedding_model
        )

    def _index_status(
        self,
        uow: AuthUnitOfWork,
        document: Document,
        chunking: ProjectSettings | ProjectDefaults,
    ) -> IndexStatus:
        version = self._version(uow, document, chunking)
        if version is None:
            return IndexStatus.NEEDS_REINDEX
        if version.state == VersionState.BUILDING:
            return IndexStatus.INDEXING
        return IndexStatus(version.state)

    def _ensure_indexed(
        self,
        uow: AuthUnitOfWork,
        document: Document,
        chunking: ProjectSettings | ProjectDefaults,
    ) -> Job | None:
        version = self._version(uow, document, chunking)
        if version is not None and version.state == VersionState.READY:
            return None
        if version is not None and version.state == VersionState.BUILDING:
            return uow.jobs.active_for_version(version.id)
        now = self._clock()
        if version is None:
            version = IndexVersion(
                id=uuid.uuid4(),
                document_id=document.id,
                chunk_size=chunking.chunk_size,
                chunk_overlap=chunking.chunk_overlap,
                embedding_model=self._embedding_model,
                chunk_count=0,
                state=VersionState.BUILDING.value,
                created_at=now,
            )
            uow.documents.add_version(version)
        version.state = VersionState.BUILDING.value
        job = Job(
            id=uuid.uuid4(),
            owner_id=document.owner_id,
            document_id=document.id,
            index_version_id=version.id,
            state=JobState.QUEUED.value,
            stage="queued",
            completed_count=0,
            total_count=document.page_count,
            created_at=now,
        )
        uow.jobs.add(job)
        return job

    @staticmethod
    def _view(uow: AuthUnitOfWork, document: Document) -> DocumentView:
        job = uow.jobs.latest_for_document(document.id)
        indexing = uow.jobs.active_for_document(document.id)
        if indexing is not None:
            status = IndexStatus.INDEXING
        elif any(v.state == VersionState.READY for v in uow.documents.versions_of(document.id)):
            status = IndexStatus.READY
        else:
            status = IndexStatus.FAILED
        error_code = job.error_code if job and status == IndexStatus.FAILED else None
        return DocumentView(
            document,
            status,
            error_code,
            job.id if job else None,
            indexing.completed_count if indexing else None,
        )


def _owned(uow: AuthUnitOfWork, owner_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    document = uow.documents.get(document_id, owner_id)
    if document is None:
        raise DocumentNotFoundError(f"No document {document_id} for this user.")
    return document


def _safe_name(name: str) -> str:
    """The name shown to the user: no folders, no control characters. Never used as a path."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    printable = "".join(c for c in base if unicodedata.category(c) not in {"Cc", "Cs"}).strip()
    return printable[:MAX_FILE_NAME_LENGTH] or DEFAULT_FILE_NAME
