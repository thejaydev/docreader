"""In-memory stand-ins for the document and job repositories."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from app.constants.documents import ACTIVE_JOB_STATES, JobState, VersionState
from app.db.models import Document, IndexVersion, Job, ProjectDocument
from app.repositories.protocols import ListPosition

if TYPE_CHECKING:
    from tests.fakes.auth import InMemoryAuthStore


class InMemoryDocuments:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, document: Document) -> None:
        self._store.documents[document.id] = document

    def get(self, document_id: uuid.UUID, owner_id: uuid.UUID) -> Document | None:
        document = self._store.documents.get(document_id)
        return document if document and document.owner_id == owner_id else None

    def get_by_hash(self, owner_id: uuid.UUID, sha256: str) -> Document | None:
        return next(
            (d for d in self._mine(owner_id) if d.sha256 == sha256),
            None,
        )

    def count(self, owner_id: uuid.UUID) -> int:
        return len(self._mine(owner_id))

    def count_all(self) -> int:
        return len(self._store.documents)

    def count_in_live_projects(self, owner_id: uuid.UUID) -> int:
        live = {
            p.id
            for p in self._store.projects.values()
            if p.owner_id == owner_id and p.deleted_at is None
        }
        return len(
            {link.document_id for link in self._store.links.values() if link.project_id in live}
        )

    def delete(self, document: Document) -> None:
        store = self._store
        del store.documents[document.id]
        for rows in (store.versions, store.jobs):
            for key in [k for k, row in rows.items() if row.document_id == document.id]:
                del rows[key]
        for link in [k for k in store.links if k[1] == document.id]:
            del store.links[link]

    def list_newest_first(
        self, owner_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[Document]:
        rows = sorted(self._mine(owner_id), key=lambda d: (d.created_at, d.id), reverse=True)
        if after is not None:
            rows = [d for d in rows if (d.created_at, d.id) < after]
        return rows[:limit]

    def link(self, project_id: uuid.UUID, document_id: uuid.UUID, now: datetime) -> None:
        self._store.links.setdefault(
            (project_id, document_id),
            ProjectDocument(project_id=project_id, document_id=document_id, added_at=now),
        )

    def unlink(self, project_id: uuid.UUID, document_id: uuid.UUID) -> None:
        self._store.links.pop((project_id, document_id), None)

    def is_linked(self, project_id: uuid.UUID, document_id: uuid.UUID) -> bool:
        return (project_id, document_id) in self._store.links

    def list_in_project(
        self, project_id: uuid.UUID, limit: int, after: ListPosition | None
    ) -> list[tuple[Document, datetime]]:
        rows = sorted(
            (
                (self._store.documents[link.document_id], link.added_at)
                for link in self._store.links.values()
                if link.project_id == project_id
            ),
            key=lambda row: (row[1], row[0].id),
            reverse=True,
        )
        if after is not None:
            rows = [row for row in rows if (row[1], row[0].id) < after]
        return rows[:limit]

    def add_version(self, version: IndexVersion) -> None:
        self._store.versions[version.id] = version

    def get_version(self, version_id: uuid.UUID) -> IndexVersion | None:
        return self._store.versions.get(version_id)

    def find_version(
        self, document_id: uuid.UUID, chunk_size: int, chunk_overlap: int, embedding_model: str
    ) -> IndexVersion | None:
        wanted = (chunk_size, chunk_overlap, embedding_model)
        return next(
            (
                v
                for v in self.versions_of(document_id)
                if (v.chunk_size, v.chunk_overlap, v.embedding_model) == wanted
            ),
            None,
        )

    def versions_of(self, document_id: uuid.UUID) -> list[IndexVersion]:
        return [v for v in self._store.versions.values() if v.document_id == document_id]

    def ready_versions(
        self, project_id: uuid.UUID, chunk_size: int, chunk_overlap: int, embedding_model: str
    ) -> dict[uuid.UUID, Document]:
        found = {}
        for link in self._store.links.values():
            if link.project_id != project_id:
                continue
            version = self.find_version(
                link.document_id, chunk_size, chunk_overlap, embedding_model
            )
            if version and version.state == VersionState.READY:
                found[version.id] = self._store.documents[link.document_id]
        return found

    def _mine(self, owner_id: uuid.UUID) -> list[Document]:
        return [d for d in self._store.documents.values() if d.owner_id == owner_id]


class InMemoryJobs:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, job: Job) -> None:
        self._store.jobs[job.id] = job

    def get(self, job_id: uuid.UUID) -> Job | None:
        return self._store.jobs.get(job_id)

    def active_for_document(self, document_id: uuid.UUID) -> Job | None:
        return next(
            (
                j
                for j in self._store.jobs.values()
                if j.document_id == document_id and j.state in ACTIVE_JOB_STATES
            ),
            None,
        )

    def active_for_version(self, version_id: uuid.UUID) -> Job | None:
        return next(
            (
                j
                for j in self._store.jobs.values()
                if j.index_version_id == version_id and j.state in ACTIVE_JOB_STATES
            ),
            None,
        )

    def latest_for_document(self, document_id: uuid.UUID) -> Job | None:
        mine = [j for j in self._store.jobs.values() if j.document_id == document_id]
        return mine[-1] if mine else None

    def claim_next(self, now: datetime) -> Job | None:
        job = next((j for j in self._store.jobs.values() if j.state == JobState.QUEUED), None)
        if job is not None:
            job.state = JobState.RUNNING.value
            job.started_at = now
        return job

    def running(self) -> list[Job]:
        return [j for j in self._store.jobs.values() if j.state == JobState.RUNNING]
