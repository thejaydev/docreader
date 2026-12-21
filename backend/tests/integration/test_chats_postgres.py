import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, inspect

from app.core.errors import ChatNotFoundError, ProjectNotFoundError
from app.db.models import ChatSession
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.chats import ChatService
from app.services.projects import ProjectDefaults, ProjectService
from tests.integration.support import (
    errors_of,
    migrate_config,
    real_clock,
    run_concurrently,
    seed_user,
)

pytestmark = pytest.mark.integration

DEFAULTS = ProjectDefaults(chunk_size=800, chunk_overlap=120, top_k=4, temperature=0.1)


def test_chats_are_saved_listed_renamed_and_hidden(migrated_engine: Engine) -> None:
    unit_of_work = sql_unit_of_work_factory(migrated_engine)
    owner_id = seed_user(migrated_engine)
    projects = ProjectService(unit_of_work, DEFAULTS, real_clock)
    chats = ChatService(unit_of_work, real_clock)
    project = projects.create_project(owner_id=owner_id, name="Monsoon", settings=DEFAULTS)
    for title in ("first", "second", "third"):
        chats.create_chat(owner_id=owner_id, project_id=project.id, title=title)

    page, cursor = chats.list_chats(owner_id=owner_id, project_id=project.id, limit=2, cursor=None)
    rest, _ = chats.list_chats(owner_id=owner_id, project_id=project.id, limit=2, cursor=cursor)
    renamed = chats.update_chat(owner_id=owner_id, chat_id=rest[0].id, title="renamed")
    chats.delete_chat(owner_id=owner_id, chat_id=page[0].id)

    assert [c.title for c in page] + [renamed.title] == ["third", "second", "renamed"]
    with pytest.raises(ChatNotFoundError):
        chats.get_chat(owner_id=owner_id, chat_id=page[0].id)


def test_a_chat_created_while_its_project_is_deleted_stays_unreachable(
    migrated_engine: Engine,
) -> None:
    unit_of_work = sql_unit_of_work_factory(migrated_engine)
    owner_id = seed_user(migrated_engine)
    projects = ProjectService(unit_of_work, DEFAULTS, real_clock)
    chats = ChatService(unit_of_work, real_clock)
    project = projects.create_project(owner_id=owner_id, name="Monsoon", settings=DEFAULTS)
    created: list[ChatSession] = []

    def create() -> None:
        created.append(chats.create_chat(owner_id=owner_id, project_id=project.id, title="t"))

    def delete() -> None:
        projects.delete_project(owner_id=owner_id, project_id=project.id)

    results = run_concurrently(create, delete, create, create)

    assert all(isinstance(error, ProjectNotFoundError) for error in errors_of(results))
    for chat in created:
        with pytest.raises(ChatNotFoundError):
            chats.get_chat(owner_id=owner_id, chat_id=chat.id)


def test_the_chat_migration_reverses(temporary_database_url: str) -> None:
    config = migrate_config(temporary_database_url)
    database = create_engine(temporary_database_url)

    command.upgrade(config, "head")
    assert "chat_sessions" in inspect(database).get_table_names()

    command.downgrade(config, "0006")
    assert "chat_sessions" not in inspect(database).get_table_names()
    command.upgrade(config, "head")
    database.dispose()
