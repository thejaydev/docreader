from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from tests.api.helpers import API
from tests.api.test_chat_messages import ask, indexed_project
from tests.api.test_chat_sessions import CHATS, new_chat
from tests.api.test_projects import PROJECTS, SETTINGS, bearer
from tests.support import FakeOllama, FakeReranker


@pytest.fixture
def app(make_app: Callable[..., FastAPI]) -> FastAPI:
    return make_app(ollama=FakeOllama(["llama3.2:3b"]))


@pytest.fixture
def owner(app: FastAPI, member: User) -> TestClient:
    return bearer(app, member)


def test_the_available_strategies_are_listed(owner: TestClient) -> None:
    defaults = owner.get(f"{API}/settings/defaults").json()

    assert defaults["strategies"] == ["simple", "hybrid", "agentic", "graph"]


@pytest.mark.parametrize("strategy", ["hybrid_rerank"])
def test_an_unbuilt_strategy_is_refused(owner: TestClient, strategy: str) -> None:
    body = {**SETTINGS, "name": "Coastal study", "default_strategy": strategy}
    response = owner.post(PROJECTS, json=body)

    assert response.json()["code"] == "strategy_unavailable"


def test_search_says_which_search_found_each_passage(owner: TestClient, app: FastAPI) -> None:
    project_id = indexed_project(owner, app)
    address = f"{PROJECTS}/{project_id}/search"

    plain = owner.post(address, json={"query": "Dumas"}).json()["results"]
    hybrid = owner.post(address, json={"query": "Dumas", "strategy": "hybrid"}).json()["results"]

    assert plain[0]["semantic_rank"] == 1
    assert plain[0]["keyword_rank"] is None
    assert any(hit["keyword_rank"] == 1 for hit in hybrid)
    assert owner.post(address, json={"query": "Dumas", "strategy": "nonsense"}).status_code == 422


def test_a_chat_follows_its_projects_strategy(owner: TestClient, app: FastAPI) -> None:
    project_id = indexed_project(owner, app, default_strategy="hybrid")
    chat = new_chat(owner, project_id)

    events = dict(ask(owner, chat["id"]))

    assert "strategy" not in chat
    assert events["done"]["status"] == "complete"
    assert events["done"]["strategy"] == "hybrid"


def test_an_older_chat_follows_a_changed_project_strategy(owner: TestClient, app: FastAPI) -> None:
    project_id = indexed_project(owner, app)
    chat_id = new_chat(owner, project_id)["id"]
    first = dict(ask(owner, chat_id))["done"]

    owner.patch(f"{PROJECTS}/{project_id}", json={"default_strategy": "hybrid"})
    second = dict(ask(owner, chat_id))["done"]

    assert (first["strategy"], second["strategy"]) == ("simple", "hybrid")
    saved = owner.get(f"{CHATS}/{chat_id}/messages").json()["items"]
    assert {m["strategy"] for m in saved if m["role"] == "assistant"} == {"simple", "hybrid"}
    assert all(m["strategy"] is None for m in saved if m["role"] == "user")


def test_a_chat_no_longer_takes_its_own_strategy(owner: TestClient, app: FastAPI) -> None:
    chat_id = new_chat(owner, indexed_project(owner, app))["id"]

    assert owner.patch(f"{CHATS}/{chat_id}", json={"strategy": "hybrid"}).status_code == 422


RERANK = "hybrid_rerank"


@pytest.fixture
def reranker() -> FakeReranker:
    return FakeReranker(("Dumas",))


@pytest.fixture
def ollama() -> FakeOllama:
    return FakeOllama(["llama3.2:3b"], tokens=["Dumas beach [1]."])


def reranking_client(
    make_app: Callable[..., FastAPI], member: User, **options: object
) -> tuple[FastAPI, TestClient]:
    app = make_app(**options)
    return app, bearer(app, member)


def test_hybrid_rerank_is_offered_once_there_is_a_reranker(
    make_app: Callable[..., FastAPI], member: User, reranker: FakeReranker
) -> None:
    _, client = reranking_client(make_app, member, reranker=reranker)

    defaults = client.get(f"{API}/settings/defaults").json()

    assert defaults["strategies"] == ["simple", "hybrid", RERANK, "agentic", "graph"]


def test_a_model_that_is_not_downloaded_is_not_offered(
    make_app: Callable[..., FastAPI], member: User
) -> None:
    _, client = reranking_client(make_app, member, rerank_model="cross-encoder/not-here")

    assert client.get(f"{API}/settings/defaults").json()["strategies"] == [
        "simple",
        "hybrid",
        "agentic",
        "graph",
    ]


def test_search_reports_the_rerank_score(
    make_app: Callable[..., FastAPI], member: User, reranker: FakeReranker
) -> None:
    app, client = reranking_client(make_app, member, reranker=reranker)
    address = f"{PROJECTS}/{indexed_project(client, app)}/search"

    reranked = client.post(address, json={"query": "coast", "strategy": RERANK}).json()
    plain = client.post(address, json={"query": "coast"}).json()

    assert reranked["results"][0]["rerank_score"] == 0.9
    assert "Dumas" in reranked["results"][0]["text"]
    assert plain["results"][0]["rerank_score"] is None


@pytest.mark.parametrize(("cutoff", "asked"), [(None, True), (0.9, True), (0.95, False)])
def test_the_rerank_cut_off_decides_whether_the_model_is_asked(
    make_app: Callable[..., FastAPI],
    member: User,
    reranker: FakeReranker,
    ollama: FakeOllama,
    cutoff: float | None,
    asked: bool,
) -> None:
    app, client = reranking_client(
        make_app, member, reranker=reranker, ollama=ollama, rerank_min_score=cutoff
    )
    project_id = indexed_project(client, app, default_strategy=RERANK)

    events = dict(ask(client, new_chat(client, project_id)["id"]))

    assert bool(ollama.calls) is asked
    assert bool(events["sources"]["sources"]) is asked
