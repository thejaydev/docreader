import logging
import uuid
from collections.abc import Callable
from datetime import datetime

from app.constants.documents import JobState, VersionState
from app.core.errors import (
    ApiError,
    EmbeddingModelMissingError,
    VectorStoreUnavailableError,
)
from app.db.models import Job
from app.providers.chroma import ChunkRecord, VectorStoreServer
from app.providers.embeddings import Embedder
from app.providers.pdf import read_pages
from app.repositories.protocols import UnitOfWorkFactory
from app.services.chunking import split_pages
from app.services.storage import DocumentFiles

logger = logging.getLogger(__name__)

# Safe messages shown to the user; exception text is never stored.
FAILURES = {
    "no_text": "No readable text was found. Scanned pages are not supported.",
    "interrupted": "Indexing was interrupted when the server stopped. Try again.",
    "embedding_unavailable": "The embedding model is not installed on the server.",
    "unreadable_pdf": "The PDF could not be read.",
    "indexing_failed": "Indexing failed. Try again.",
}


class NoTextError(Exception):
    """Raised when no page of a document holds any text."""


class IngestionService:
    """Turns a queued job into searchable chunks: parse, chunk, embed, store."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        files: DocumentFiles,
        vectors: VectorStoreServer,
        embedder: Embedder,
        *,
        batch_size: int,
        max_pages: int,
        clock: Callable[[], datetime],
    ) -> None:
        self._unit_of_work = unit_of_work
        self._files = files
        self._vectors = vectors
        self._embedder = embedder
        self._batch_size = batch_size
        self._max_pages = max_pages
        self._clock = clock

    def run_next(self) -> bool:
        """Index the oldest queued document; say whether there was one."""
        with self._unit_of_work() as uow:
            job = uow.jobs.claim_next(self._clock())
            uow.commit()
        if job is None:
            return False
        try:
            self._index(job)
        except NoTextError:
            self._fail(job.id, "no_text")
        except EmbeddingModelMissingError:
            self._fail(job.id, "embedding_unavailable")
        except ApiError:
            self._fail(job.id, "unreadable_pdf")
        except Exception as error:  # the worker boundary: one bad file must not stop the queue
            logger.error(
                "indexing_failed",
                extra={"job_id": str(job.id), "exception_type": type(error).__name__},
            )
            self._fail(job.id, "indexing_failed")
        return True

    def recover(self) -> None:
        """Fail jobs a previous process left running; queued ones are simply picked up again."""
        with self._unit_of_work() as uow:
            stuck = [job.id for job in uow.jobs.running()]
        for job_id in stuck:
            self._fail(job_id, "interrupted")

    def _index(self, job: Job) -> None:
        with self._unit_of_work() as uow:
            document = uow.documents.get(job.document_id, job.owner_id)
            version = uow.documents.get_version(job.index_version_id)
        if document is None or version is None:
            return
        self._progress(job.id, "parse", 0)
        content = self._files.read(document.owner_id, document.storage_key)
        pages = read_pages(content, self._max_pages)
        chunks = split_pages(pages, version.chunk_size, version.chunk_overlap)
        if not chunks:
            raise NoTextError()

        # Clearing first makes a retry safe: it never leaves two copies of a chunk.
        self._vectors.delete_versions([version.id])
        for start in range(0, len(chunks), self._batch_size):
            batch = chunks[start : start + self._batch_size]
            embeddings = self._embedder.embed([chunk.text for chunk in batch])
            self._vectors.upsert(
                [
                    ChunkRecord(
                        version_id=version.id,
                        page=chunk.page,
                        index=chunk.index,
                        text=chunk.text,
                        embedding=embedding,
                    )
                    for chunk, embedding in zip(batch, embeddings, strict=True)
                ]
            )
            self._progress(job.id, "embed", batch[-1].page)

        with self._unit_of_work() as uow:
            finished = uow.jobs.get(job.id)
            saved = uow.documents.get_version(version.id)
            if finished is None or saved is None:
                return
            saved.state = VersionState.READY.value
            saved.chunk_count = len(chunks)
            finished.state = JobState.SUCCEEDED.value
            finished.stage = "done"
            finished.completed_count = finished.total_count
            finished.finished_at = self._clock()
            uow.commit()

    def _progress(self, job_id: uuid.UUID, stage: str, completed: int) -> None:
        with self._unit_of_work() as uow:
            job = uow.jobs.get(job_id)
            if job is None:
                return
            job.stage = stage
            job.completed_count = completed
            uow.commit()

    def _fail(self, job_id: uuid.UUID, code: str) -> None:
        with self._unit_of_work() as uow:
            job = uow.jobs.get(job_id)
            if job is None:
                return
            version = uow.documents.get_version(job.index_version_id)
            job.state = JobState.FAILED.value
            job.error_code = code
            job.error_message = FAILURES[code]
            job.finished_at = self._clock()
            if version is not None:
                version.state = VersionState.FAILED.value
            version_id = job.index_version_id
            uow.commit()
        try:
            self._vectors.delete_versions([version_id])
        except VectorStoreUnavailableError:
            logger.error("chunks_not_removed", extra={"job_id": str(job_id)})
