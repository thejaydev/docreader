from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.models import User
from app.main import create_app
from app.providers.embeddings import Embedder
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.fakes.email import RecordingEmailSender
from tests.support import FakeDatabase, FakeEmbedder, FakeOllama, FakeReranker, FakeVectorStore

BOTH_MODELS = ["llama3.2:3b", "qwen2.5:7b"]


@pytest.fixture
def make_app(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
) -> Callable[..., FastAPI]:
    """Build the app on in-memory fakes, optionally overriding settings for one test."""

    def build(
        email_sender: RecordingEmailSender | None = None,
        ollama: FakeOllama | None = None,
        reranker: FakeReranker | None = None,
        embedder: Embedder | None = None,
        **setting_overrides: Any,
    ) -> FastAPI:
        return create_app(
            ready_settings.model_copy(update=setting_overrides),
            ollama=ollama or FakeOllama(BOTH_MODELS),
            database=FakeDatabase(),
            vector_store=FakeVectorStore(),
            auth_unit_of_work=store.unit_of_work,
            password_hasher=hasher,
            clock=clock,
            email_sender=email_sender,
            embedder=embedder or FakeEmbedder(),
            reranker=reranker,
        )

    return build


@pytest.fixture
def app(make_app: Callable[..., FastAPI]) -> FastAPI:
    return make_app()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def admin(store: InMemoryAuthStore) -> User:
    return store.add_user("meera.iyer@vnsgu.ac.in", role="admin")


@pytest.fixture
def member(store: InMemoryAuthStore) -> User:
    return store.add_user("priya.shah@vnsgu.ac.in")


@pytest.fixture
def emails() -> RecordingEmailSender:
    return RecordingEmailSender()
