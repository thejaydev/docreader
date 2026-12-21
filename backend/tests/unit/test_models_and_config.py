from collections.abc import Callable

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.models import User
from app.main import create_app
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.support import FakeDatabase, FakeOllama, FakeVectorStore


def signed_in_client(
    settings: Settings,
    ollama: FakeOllama,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
) -> TestClient:
    app = create_app(
        settings,
        ollama=ollama,
        database=FakeDatabase(),
        vector_store=FakeVectorStore(),
        auth_unit_of_work=store.unit_of_work,
        password_hasher=hasher,
        clock=clock,
    )
    return TestClient(app)


def test_models_lists_each_role_with_its_readiness(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
    bearer: Callable[[User], dict[str, str]],
) -> None:
    client = signed_in_client(ready_settings, FakeOllama(["llama3.2:3b"]), store, hasher, clock)

    body = client.get("/api/v1/models", headers=bearer(store.add_user())).json()

    assert body["ollama_reachable"] is True
    assert body["installed_ollama_models"] == ["llama3.2:3b"]
    by_role = {model["role"]: model for model in body["models"]}
    assert by_role["answer"] == {"role": "answer", "name": "llama3.2:3b", "ready": True}
    assert by_role["judge"] == {"role": "judge", "name": "qwen2.5:7b", "ready": False}
    assert by_role["embedding"]["ready"] is True


def test_models_still_answers_when_ollama_is_down(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
    bearer: Callable[[User], dict[str, str]],
) -> None:
    client = signed_in_client(ready_settings, FakeOllama(installed=None), store, hasher, clock)

    response = client.get("/api/v1/models", headers=bearer(store.add_user()))

    assert response.status_code == 200
    body = response.json()
    assert body["ollama_reachable"] is False
    assert [model["ready"] for model in body["models"] if model["role"] != "embedding"] == [
        False,
        False,
    ]


def test_config_exposes_limits_and_model_names_but_no_secrets(
    settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
    bearer: Callable[[User], dict[str, str]],
) -> None:
    client = signed_in_client(settings, FakeOllama([]), store, hasher, clock)

    response = client.get("/api/v1/config", headers=bearer(store.add_user()))

    body = response.json()
    assert body["answer_model"] == "llama3.2:3b"
    assert body["max_request_bytes"] == 1048576
    for secret in ("Vn5gu-2026", settings.jwt_secret.get_secret_value()):
        assert secret not in response.text
    assert "database" not in response.text.lower()
    assert "jwt" not in response.text.lower()
