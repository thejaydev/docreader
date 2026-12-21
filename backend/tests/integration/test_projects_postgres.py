import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ProjectNameTakenError
from app.db.models import Project, ProjectSettings
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.projects import ProjectDefaults, ProjectService
from tests.integration.support import (
    errors_of,
    migrate_config,
    real_clock,
    run_concurrently,
    seed_user,
    successes_of,
)

pytestmark = pytest.mark.integration

DEFAULTS = ProjectDefaults(chunk_size=800, chunk_overlap=120, top_k=4, temperature=0.1)
BROKEN = ProjectDefaults(chunk_size=1, chunk_overlap=0, top_k=4, temperature=0.1)


def service_on(engine: Engine) -> ProjectService:
    return ProjectService(
        unit_of_work=sql_unit_of_work_factory(engine), defaults=DEFAULTS, clock=real_clock
    )


def count(engine: Engine, model: type[Project] | type[ProjectSettings]) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model)) or 0


def test_simultaneous_creates_with_one_name_keep_exactly_one(migrated_engine: Engine) -> None:
    owner_id = seed_user(migrated_engine)
    projects = service_on(migrated_engine)

    def create() -> object:
        return projects.create_project(owner_id=owner_id, name="Monsoon Study", settings=DEFAULTS)

    results = run_concurrently(*[create] * 8)

    assert len(successes_of(results)) == 1
    assert all(isinstance(error, ProjectNameTakenError) for error in errors_of(results))
    assert (count(migrated_engine, Project), count(migrated_engine, ProjectSettings)) == (1, 1)


def test_a_project_is_never_saved_without_its_settings(migrated_engine: Engine) -> None:
    owner_id = seed_user(migrated_engine)
    projects = service_on(migrated_engine)

    with pytest.raises(IntegrityError):
        projects.create_project(owner_id=owner_id, name="Half saved", settings=BROKEN)

    assert count(migrated_engine, Project) == 0


def test_paging_and_soft_delete_on_the_real_database(migrated_engine: Engine) -> None:
    owner_id = seed_user(migrated_engine)
    projects = service_on(migrated_engine)
    created = [
        projects.create_project(owner_id=owner_id, name=f"Batch {number}", settings=DEFAULTS).id
        for number in range(5)
    ]
    projects.delete_project(owner_id=owner_id, project_id=created[0])

    first, cursor = projects.list_projects(owner_id=owner_id, limit=3, cursor=None)
    second, end = projects.list_projects(owner_id=owner_id, limit=3, cursor=cursor)

    assert [p.id for p in first + second] == created[:0:-1]
    assert end is None
    projects.create_project(owner_id=owner_id, name="Batch 0", settings=DEFAULTS)


def test_the_projects_migration_reverses(temporary_database_url: str) -> None:
    config = migrate_config(temporary_database_url)
    database = create_engine(temporary_database_url)
    tables = {"projects", "project_settings"}

    command.upgrade(config, "head")
    assert tables.issubset(inspect(database).get_table_names())

    command.downgrade(config, "0004")
    assert not tables & set(inspect(database).get_table_names())
    command.upgrade(config, "head")
    database.dispose()
