from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.models import User
from app.main import create_app
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.support import FakeDatabase, FakeOllama, FakeVectorStore

BOTH_MODELS = ["llama3.2:3b", "qwen2.5:7b"]
Report = tuple[int, dict[str, Any]]
ReadyReport = Callable[..., Report]


@pytest.fixture
def ready_report(
    store: InMemoryAuthStore,
    clock: FakeClock,
    hasher: SpyPasswordHasher,
    bearer: Callable[[User], dict[str, str]],
) -> ReadyReport:
    """Call /health/ready as a logged-in user and return the status code and JSON body."""
    user = store.add_user()

    def report(
        settings: Settings,
        ollama: FakeOllama,
        database: FakeDatabase | None = None,
        vector_store: FakeVectorStore | None = None,
    ) -> Report:
        app = create_app(
            settings,
            ollama=ollama,
            database=database or FakeDatabase(),
            vector_store=vector_store or FakeVectorStore(),
            auth_unit_of_work=store.unit_of_work,
            password_hasher=hasher,
            clock=clock,
        )
        response = TestClient(app).get("/api/v1/health/ready", headers=bearer(user))
        return response.status_code, response.json()

    return report


def statuses(report: dict[str, Any]) -> dict[str, str]:
    return {check["name"]: check["status"] for check in report["checks"]}


def test_everything_in_place_reports_ready(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(ready_settings, FakeOllama(BOTH_MODELS))

    assert status_code == 200
    assert report["status"] == "ready"
    assert set(statuses(report).values()) == {"pass"}
    assert {"database", "vector_store"} <= set(statuses(report))


def test_an_unreachable_ollama_is_not_ready_and_says_how_to_fix_it(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(ready_settings, FakeOllama(installed=None))

    assert status_code == 503
    assert report["status"] == "not_ready"
    assert statuses(report)["ollama"] == "fail"
    ollama_check = next(c for c in report["checks"] if c["name"] == "ollama")
    assert "ollama serve" in ollama_check["remediation"]


def test_a_missing_answer_model_is_not_ready_and_names_the_pull_command(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(ready_settings, FakeOllama(["qwen2.5:7b"]))

    assert status_code == 503
    check = next(c for c in report["checks"] if c["name"] == "answer_model")
    assert check["status"] == "fail"
    assert "ollama pull llama3.2:3b" in check["remediation"]


def test_a_missing_judge_model_only_degrades_readiness(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(ready_settings, FakeOllama(["llama3.2:3b"]))

    assert status_code == 200
    assert report["status"] == "degraded"
    assert statuses(report)["judge_model"] == "warn"


def test_a_missing_embedding_cache_is_not_ready(
    ready_settings: Settings, tmp_path: Path, ready_report: ReadyReport
) -> None:
    empty_cache = tmp_path / "empty-cache"
    empty_cache.mkdir()
    settings = ready_settings.model_copy(update={"embedding_cache_dir": empty_cache})

    status_code, report = ready_report(settings, FakeOllama(BOTH_MODELS))

    assert status_code == 503
    assert statuses(report)["embedding_model"] == "fail"


def test_a_missing_data_folder_is_not_ready(
    ready_settings: Settings, tmp_path: Path, ready_report: ReadyReport
) -> None:
    settings = ready_settings.model_copy(update={"data_dir": tmp_path / "never-created"})

    status_code, report = ready_report(settings, FakeOllama(BOTH_MODELS))

    assert status_code == 503
    assert statuses(report)["data_dir"] == "fail"


def test_an_unreachable_database_is_not_ready_and_says_how_to_start_it(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(
        ready_settings, FakeOllama(BOTH_MODELS), FakeDatabase(reachable=False)
    )

    assert status_code == 503
    check = next(c for c in report["checks"] if c["name"] == "database")
    assert check["status"] == "fail"
    assert "docker compose up -d" in check["remediation"]


def test_a_database_behind_the_latest_migration_is_not_ready(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(
        ready_settings, FakeOllama(BOTH_MODELS), FakeDatabase(current=None)
    )

    assert status_code == 503
    check = next(c for c in report["checks"] if c["name"] == "database")
    assert check["status"] == "fail"
    assert "alembic upgrade head" in check["remediation"]


def test_an_unopenable_vector_store_is_not_ready_and_names_the_setting(
    ready_settings: Settings, ready_report: ReadyReport
) -> None:
    status_code, report = ready_report(
        ready_settings, FakeOllama(BOTH_MODELS), vector_store=FakeVectorStore(reachable=False)
    )

    assert status_code == 503
    check = next(c for c in report["checks"] if c["name"] == "vector_store")
    assert check["status"] == "fail"
    assert "CHROMA_DIR" in check["remediation"]


def test_the_connections_are_closed_when_the_app_shuts_down(ready_settings: Settings) -> None:
    ollama = FakeOllama(BOTH_MODELS)
    database = FakeDatabase()
    vector_store = FakeVectorStore()

    app = create_app(ready_settings, ollama=ollama, database=database, vector_store=vector_store)
    with TestClient(app):
        assert (ollama.closed, database.closed, vector_store.closed) == (False, False, False)

    assert (ollama.closed, database.closed, vector_store.closed) == (True, True, True)
