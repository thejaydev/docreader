import uuid
from dataclasses import dataclass

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, func, inspect, select
from sqlalchemy.orm import Session

from app.core.errors import GraphBusyError
from app.db.models import (
    Document,
    GraphBuild,
    GraphEntity,
    GraphRelation,
    IndexVersion,
    Project,
)
from app.providers.chroma import ChunkRecord
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.graph_build import GraphBuildService
from app.services.projects import ProjectDefaults, ProjectService
from tests.integration.support import (
    errors_of,
    migrate_config,
    real_clock,
    run_concurrently,
    seed_user,
)
from tests.support import FakeOllama, FakeVectorStore

pytestmark = pytest.mark.integration

DEFAULTS = ProjectDefaults(chunk_size=800, chunk_overlap=120, top_k=4, temperature=0.1)
EMBEDDING_MODEL = "test-model"
SENTENCE = "Coastal Ecology requires Marine Biology."
REPLY = (
    '{"entities": [{"name": "Coastal Ecology", "type": "course"},'
    ' {"name": "Marine Biology", "type": "course"}],'
    ' "relations": [{"from": "Coastal Ecology", "type": "requires", "to": "Marine Biology",'
    f' "quote": "{SENTENCE}"}}]}}'
)


@dataclass
class Setup:
    engine: Engine
    owner_id: uuid.UUID
    project_id: uuid.UUID
    document_id: uuid.UUID
    version_id: uuid.UUID
    service: GraphBuildService
    vectors: FakeVectorStore


def graph_setup(engine: Engine) -> Setup:
    owner_id = seed_user(engine)
    unit_of_work = sql_unit_of_work_factory(engine)
    project = ProjectService(unit_of_work=unit_of_work, defaults=DEFAULTS, clock=real_clock)
    project_id = project.create_project(
        owner_id=owner_id, name="Coastal study", settings=DEFAULTS
    ).id
    document_id, version_id = uuid.uuid4(), uuid.uuid4()
    with unit_of_work() as uow:
        uow.documents.add(
            Document(
                id=document_id,
                owner_id=owner_id,
                sha256="a" * 64,
                original_name="handbook.pdf",
                storage_key=uuid.uuid4(),
                size_bytes=10,
                page_count=1,
            )
        )
        uow.documents.link(project_id, document_id, real_clock())
        uow.documents.add_version(
            IndexVersion(
                id=version_id,
                document_id=document_id,
                chunk_size=800,
                chunk_overlap=120,
                embedding_model=EMBEDDING_MODEL,
                chunk_count=1,
                state="ready",
            )
        )
        uow.commit()
    vectors = FakeVectorStore()
    vectors.upsert([ChunkRecord(version_id, 1, 0, SENTENCE, [1.0, 0.0])])
    ollama = FakeOllama(["qwen2.5:7b"])
    ollama.extractions[SENTENCE] = REPLY
    service = GraphBuildService(
        unit_of_work,
        vectors,
        ollama,
        model="qwen2.5:7b",
        embedding_model=EMBEDDING_MODEL,
        context_tokens=4096,
        clock=real_clock,
    )
    return Setup(engine, owner_id, project_id, document_id, version_id, service, vectors)


def count(engine: Engine, model: type[GraphBuild] | type[GraphEntity] | type[GraphRelation]) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model)) or 0


def built(setup: Setup) -> None:
    setup.service.start_build(owner_id=setup.owner_id, project_id=setup.project_id)
    assert setup.service.run_next()


def test_a_finished_graph_can_be_read_back_with_its_source(migrated_engine: Engine) -> None:
    setup = graph_setup(migrated_engine)

    built(setup)
    status = setup.service.status(owner_id=setup.owner_id, project_id=setup.project_id)
    items, more = setup.service.relations(
        owner_id=setup.owner_id, project_id=setup.project_id, limit=10, cursor=None
    )

    assert (status.status.value, status.usable, status.out_of_date) == ("ready", True, False)
    assert (items[0].source_name, items[0].relation, items[0].target_name) == (
        "Coastal Ecology",
        "requires",
        "Marine Biology",
    )
    assert (items[0].document_name, items[0].page, items[0].quote) == ("handbook.pdf", 1, SENTENCE)
    assert more is None


def test_deleting_a_document_removes_what_was_read_from_it(migrated_engine: Engine) -> None:
    setup = graph_setup(migrated_engine)
    built(setup)
    assert count(migrated_engine, GraphRelation) == 1

    with sql_unit_of_work_factory(migrated_engine)() as uow:
        document = uow.documents.get(setup.document_id, setup.owner_id)
        assert document is not None
        uow.documents.delete(document)
        uow.commit()

    assert count(migrated_engine, GraphRelation) == 0
    items, _ = setup.service.relations(
        owner_id=setup.owner_id, project_id=setup.project_id, limit=10, cursor=None
    )
    assert items == []


def test_removing_a_project_row_removes_its_graph(migrated_engine: Engine) -> None:
    setup = graph_setup(migrated_engine)
    built(setup)

    with Session(migrated_engine) as session:
        session.delete(session.get_one(Project, setup.project_id))
        session.commit()

    assert (count(migrated_engine, GraphEntity), count(migrated_engine, GraphRelation)) == (0, 0)
    assert count(migrated_engine, GraphBuild) == 0


def test_simultaneous_build_requests_leave_one_build(migrated_engine: Engine) -> None:
    setup = graph_setup(migrated_engine)

    def start() -> object:
        return setup.service.start_build(owner_id=setup.owner_id, project_id=setup.project_id)

    results = run_concurrently(*[start] * 8)

    assert len(errors_of(results)) == 7
    assert all(isinstance(error, GraphBusyError) for error in errors_of(results))
    assert count(migrated_engine, GraphBuild) == 1


def test_two_workers_never_claim_the_same_build(migrated_engine: Engine) -> None:
    setup = graph_setup(migrated_engine)
    setup.service.start_build(owner_id=setup.owner_id, project_id=setup.project_id)
    unit_of_work = sql_unit_of_work_factory(migrated_engine)

    def claim() -> uuid.UUID | None:
        with unit_of_work() as uow:
            build = uow.graphs.claim_next(real_clock())
            uow.commit()
            return build.id if build else None

    results = run_concurrently(claim, claim, claim, claim)

    assert len([r for r in results if r is not None]) == 1


def test_a_rebuild_replaces_the_old_graph_and_nothing_else(migrated_engine: Engine) -> None:
    setup = graph_setup(migrated_engine)
    built(setup)
    built(setup)

    assert (count(migrated_engine, GraphBuild), count(migrated_engine, GraphRelation)) == (1, 1)


def test_the_graph_migration_reverses(temporary_database_url: str) -> None:
    config = migrate_config(temporary_database_url)
    database = create_engine(temporary_database_url)
    tables = {"graph_builds", "graph_entities", "graph_relations"}

    command.upgrade(config, "head")
    assert tables.issubset(inspect(database).get_table_names())

    command.downgrade(config, "0017")
    assert not tables & set(inspect(database).get_table_names())
    command.upgrade(config, "head")
    database.dispose()
