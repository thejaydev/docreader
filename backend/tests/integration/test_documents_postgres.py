import uuid
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, func, inspect, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import Document, Job
from app.providers.chroma import ChromaStore
from app.providers.embeddings import embedding_model_cached, load_embedding_provider
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.documents import DocumentService
from app.services.ingestion import IngestionService
from app.services.projects import ProjectDefaults, ProjectService
from app.services.search import SearchService
from app.services.storage import DocumentFiles
from app.workers.job_runner import JobRunner
from tests.integration.support import (
    errors_of,
    migrate_config,
    real_clock,
    run_concurrently,
    seed_user,
)
from tests.pdfs import MONSOON_PAGES, make_pdf

pytestmark = pytest.mark.integration

DEFAULTS = ProjectDefaults(chunk_size=800, chunk_overlap=120, top_k=4, temperature=0.1)


def documents_on(engine: Engine, folder: Path, vectors: ChromaStore) -> DocumentService:
    return DocumentService(
        unit_of_work=sql_unit_of_work_factory(engine),
        files=DocumentFiles(folder),
        vectors=vectors,
        defaults=DEFAULTS,
        embedding_model="test-model",
        max_pages=300,
        max_documents=50,
        clock=real_clock,
    )


def count(engine: Engine, model: type[Document] | type[Job]) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model)) or 0


def test_simultaneous_uploads_of_one_file_keep_one_document_and_job(
    migrated_engine: Engine, tmp_path: Path
) -> None:
    owner_id = seed_user(migrated_engine)
    documents = documents_on(migrated_engine, tmp_path, ChromaStore(tmp_path / "chroma"))
    content = make_pdf(MONSOON_PAGES)

    def send() -> object:
        return documents.upload(owner_id=owner_id, name="monsoon.pdf", content=content)

    results = run_concurrently(*[send] * 8)

    assert errors_of(results) == []
    assert (count(migrated_engine, Document), count(migrated_engine, Job)) == (1, 1)


def test_two_workers_never_claim_the_same_job(migrated_engine: Engine, tmp_path: Path) -> None:
    owner_id = seed_user(migrated_engine)
    documents = documents_on(migrated_engine, tmp_path, ChromaStore(tmp_path / "chroma"))
    documents.upload(owner_id=owner_id, name="a.pdf", content=make_pdf(["alpha"]))
    unit_of_work = sql_unit_of_work_factory(migrated_engine)

    def claim() -> uuid.UUID | None:
        with unit_of_work() as uow:
            job = uow.jobs.claim_next(real_clock())
            uow.commit()
            return job.id if job else None

    results = run_concurrently(claim, claim, claim, claim)

    assert len([r for r in results if r is not None]) == 1


def test_a_real_pdf_is_indexed_and_found_with_the_real_model(
    migrated_engine: Engine, tmp_path: Path, real_settings: Settings
) -> None:
    model, cache = real_settings.embedding_model, real_settings.embedding_cache_dir
    if not embedding_model_cached(model, cache):
        pytest.skip("The embedding model is not downloaded.")
    embedder = load_embedding_provider(model, cache, "cpu")
    vectors = ChromaStore(tmp_path / "chroma")
    unit_of_work = sql_unit_of_work_factory(migrated_engine)
    owner_id = seed_user(migrated_engine)
    projects = ProjectService(unit_of_work, DEFAULTS, real_clock)
    project = projects.create_project(owner_id=owner_id, name="Monsoon", settings=DEFAULTS)
    files = DocumentFiles(tmp_path)
    documents = DocumentService(
        unit_of_work=unit_of_work,
        files=files,
        vectors=vectors,
        defaults=DEFAULTS,
        embedding_model=embedder.model_name,
        max_pages=300,
        max_documents=50,
        clock=real_clock,
    )
    ingestion = IngestionService(
        unit_of_work, files, vectors, embedder, batch_size=16, max_pages=300, clock=real_clock
    )
    documents.upload(
        owner_id=owner_id,
        name="monsoon.pdf",
        content=make_pdf(MONSOON_PAGES),
        project_id=project.id,
    )

    JobRunner(ingestion).run_pending()
    hits = SearchService(unit_of_work, vectors, embedder).search(
        owner_id=owner_id, project_id=project.id, query="When do the rains arrive?", top_k=2
    )
    vectors.close()

    assert hits[0].page == 1


def test_the_documents_migration_reverses(temporary_database_url: str) -> None:
    config = migrate_config(temporary_database_url)
    database = create_engine(temporary_database_url)
    tables = {"documents", "project_documents", "index_versions", "jobs"}

    command.upgrade(config, "head")
    assert tables.issubset(inspect(database).get_table_names())

    command.downgrade(config, "0005")
    assert not tables & set(inspect(database).get_table_names())
    command.upgrade(config, "head")
    database.dispose()


def test_saved_documents_and_jobs_can_be_read_back_and_deleted(
    migrated_engine: Engine, tmp_path: Path
) -> None:
    owner_id = seed_user(migrated_engine)
    documents = documents_on(migrated_engine, tmp_path, ChromaStore(tmp_path / "chroma"))
    view, job = documents.upload(
        owner_id=owner_id, name="monsoon.pdf", content=make_pdf(MONSOON_PAGES)
    )
    assert job is not None

    listed, _ = documents.list_documents(owner_id=owner_id, limit=10, cursor=None)
    detail, versions = documents.get_document(owner_id=owner_id, document_id=view.document.id)
    queued = documents.get_job(owner_id=owner_id, job_id=job.id)

    assert [v.document.original_name for v in listed] == ["monsoon.pdf"]
    assert (detail.document.page_count, versions[0].chunk_size) == (2, 800)
    assert (job.state, queued.state) == ("queued", "queued")
    with sql_unit_of_work_factory(migrated_engine)() as uow:
        claimed = uow.jobs.claim_next(real_clock())
        assert claimed is not None
        claimed.state = "succeeded"
        uow.commit()
    documents.delete_document(owner_id=owner_id, document_id=view.document.id)
    assert (count(migrated_engine, Document), count(migrated_engine, Job)) == (0, 0)
