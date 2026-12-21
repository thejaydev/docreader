import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import cast

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, inspect

from app.core.config import Settings
from app.core.errors import AnswerInProgressError, OllamaUnavailableError
from app.providers.ollama import OllamaClient, is_model_installed
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.chats import ChatService
from app.services.messages import MessageService
from app.services.projects import ProjectDefaults, ProjectService
from app.services.search import SearchService
from tests.integration.support import (
    errors_of,
    migrate_config,
    real_clock,
    run_concurrently,
    seed_user,
)
from tests.support import FakeOllama

pytestmark = pytest.mark.integration

DEFAULTS = ProjectDefaults(chunk_size=800, chunk_overlap=120, top_k=4, temperature=0.1)


class NoSources:
    def search(self, **_: object) -> list[object]:
        return []


def new_chat(engine: Engine) -> tuple[uuid.UUID, uuid.UUID]:
    unit_of_work = sql_unit_of_work_factory(engine)
    owner_id = seed_user(engine)
    project = ProjectService(unit_of_work, DEFAULTS, real_clock).create_project(
        owner_id=owner_id, name="Monsoon", settings=DEFAULTS
    )
    chat = ChatService(unit_of_work, real_clock).create_chat(
        owner_id=owner_id, project_id=project.id
    )
    return owner_id, chat.id


def messages_on(engine: Engine) -> MessageService:
    return MessageService(
        sql_unit_of_work_factory(engine),
        cast(SearchService, NoSources()),
        ollama=FakeOllama(),
        model="llama3.2:3b",
        history_messages=6,
        context_tokens=8192,
        max_distance=None,
        clock=real_clock,
    )


def test_simultaneous_questions_leave_one_answer_in_progress(migrated_engine: Engine) -> None:
    owner_id, chat_id = new_chat(migrated_engine)
    service = messages_on(migrated_engine)

    def send() -> object:
        return service.ask(owner_id=owner_id, chat_id=chat_id, content="Hello")

    results = run_concurrently(*[send] * 6)

    assert len(errors_of(results)) == 5
    assert all(isinstance(error, AnswerInProgressError) for error in errors_of(results))


def test_a_conversation_is_saved_and_read_back(migrated_engine: Engine) -> None:
    owner_id, chat_id = new_chat(migrated_engine)
    service = messages_on(migrated_engine)

    exchange = service.ask(owner_id=owner_id, chat_id=chat_id, content="Which beach?")
    events = [event.name for event in service.answer(exchange)]
    saved, _ = service.list_messages(owner_id=owner_id, chat_id=chat_id, limit=10, cursor=None)

    assert events == ["question", "sources", "token", "done"]
    assert [(m.role, m.status) for m in saved] == [
        ("assistant", "no_sources"),
        ("user", "complete"),
    ]


def test_the_local_model_streams_an_answer(real_settings: Settings) -> None:
    client = OllamaClient(str(real_settings.ollama_base_url), real_settings.ollama_timeout_seconds)
    try:
        installed = client.list_installed_models()
    except OllamaUnavailableError:
        pytest.skip("Ollama is not running.")
    if not is_model_installed(real_settings.answer_model, installed):
        pytest.skip("The answer model is not installed.")

    with ThreadPoolExecutor() as pool:
        pieces = pool.submit(
            lambda: list(
                client.chat_stream(
                    real_settings.answer_model,
                    [{"role": "user", "content": "Reply with the single word: ready"}],
                    temperature=0,
                    context_tokens=2048,
                )
            )
        ).result()
    client.close()

    assert "ready" in "".join(pieces).lower()


def test_the_messages_migration_reverses(temporary_database_url: str) -> None:
    config = migrate_config(temporary_database_url)
    database = create_engine(temporary_database_url)

    command.upgrade(config, "head")
    assert "chat_messages" in inspect(database).get_table_names()

    command.downgrade(config, "0007")
    assert "chat_messages" not in inspect(database).get_table_names()
    command.upgrade(config, "head")
    database.dispose()
