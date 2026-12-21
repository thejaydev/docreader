import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.models import User
from app.main import create_app
from tests.api.test_projects import bearer
from tests.evaluation.fake_judge import FakeJudge
from tests.evaluation.fakes import InMemoryEvalStore
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.support import FakeDatabase, FakeEmbedder, FakeOllama, FakeVectorStore


@pytest.fixture
def evaluations() -> InMemoryEvalStore:
    return InMemoryEvalStore()


@pytest.fixture
def vectors() -> FakeVectorStore:
    return FakeVectorStore()


@pytest.fixture
def ollama() -> FakeOllama:
    return FakeOllama([], tokens=["Fifty metres ", "apart [1]."])


@pytest.fixture
def judge() -> FakeJudge:
    return FakeJudge()


@pytest.fixture
def app(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
    evaluations: InMemoryEvalStore,
    vectors: FakeVectorStore,
    ollama: FakeOllama,
    judge: FakeJudge,
) -> FastAPI:
    return create_app(
        ready_settings,
        ollama=ollama,
        database=FakeDatabase(),
        vector_store=vectors,
        auth_unit_of_work=store.unit_of_work,
        password_hasher=hasher,
        clock=clock,
        embedder=FakeEmbedder(),
        evaluation_store=evaluations,
        evaluation_judge=judge,
    )


@pytest.fixture
def admin(app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    return bearer(app, store.add_user("meera.iyer@vnsgu.ac.in", role="admin"))


@pytest.fixture
def student(app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    member: User = store.add_user("priya.shah@vnsgu.ac.in")
    return bearer(app, member)
