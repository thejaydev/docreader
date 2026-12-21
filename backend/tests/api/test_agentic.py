from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from app.services.prompts import REFUSAL_ANSWER
from tests.api.test_chat_messages import ask, history, indexed_project
from tests.api.test_chat_sessions import new_chat
from tests.api.test_documents import new_project, uploaded
from tests.api.test_projects import PROJECTS, bearer
from tests.fakes.agent import choose, verdict
from tests.pdfs import make_pdf
from tests.support import FakeOllama

DRAFT = "Dumas beach is eroding [1]."


@pytest.fixture
def fake_ollama() -> FakeOllama:
    return FakeOllama(["llama3.2:3b"])


@pytest.fixture
def agentic_app(make_app: Callable[..., FastAPI], fake_ollama: FakeOllama) -> FastAPI:
    return make_app(ollama=fake_ollama)


@pytest.fixture
def owner(agentic_app: FastAPI, member: User) -> TestClient:
    return bearer(agentic_app, member)


def plan(ollama: FakeOllama, choices: list[str], drafts: list[str], verdicts: list[str]) -> None:
    ollama.choices, ollama.drafts, ollama.verdicts = choices, drafts, verdicts


def one_search(ollama: FakeOllama) -> None:
    plan(ollama, [choose("search", query="Dumas")], [DRAFT], [verdict(True)])


def chat_in(client: TestClient, app: FastAPI) -> str:
    project_id = indexed_project(client, app, default_strategy="agentic")
    return str(new_chat(client, project_id)["id"])


def test_steps_are_streamed_before_the_checked_answer_and_saved(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    chat_id = chat_in(owner, agentic_app)
    one_search(fake_ollama)

    events = ask(owner, chat_id)

    names = [name for name, _ in events]
    assert names == ["question", "step", "step", "sources", "token", "done"]
    assert events[1][1]["action"] == "search"
    assert events[-1][1]["content"] == DRAFT
    saved = history(owner, chat_id)[0]
    assert [step["action"] for step in saved["steps"]] == ["search", "check"]
    assert saved["sources"][0]["number"] == 1


def test_a_model_that_dies_mid_way_keeps_the_steps_taken(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    chat_id = chat_in(owner, agentic_app)
    plan(fake_ollama, [choose("search", query="Dumas")], [REFUSAL_ANSWER], [])

    events = dict(ask(owner, chat_id))

    assert events["error"]["code"] == "model_unavailable"
    saved = history(owner, chat_id)[0]
    assert [step["action"] for step in saved["steps"]] == ["search", "check"]


def test_a_greeting_does_not_start_the_agent(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    chat_id = chat_in(owner, agentic_app)

    events = ask(owner, chat_id, "hello")

    assert "step" not in [name for name, _ in events]
    assert fake_ollama.json_calls == []


def test_an_empty_project_does_not_start_the_agent(
    owner: TestClient, fake_ollama: FakeOllama
) -> None:
    project_id = new_project(owner, default_strategy="agentic")

    events = dict(ask(owner, new_chat(owner, project_id)["id"]))

    assert events["done"]["status"] == "no_sources"
    assert fake_ollama.json_calls == []


def test_another_strategy_records_no_steps(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    chat_id = new_chat(owner, indexed_project(owner, agentic_app))["id"]

    ask(owner, chat_id)

    assert history(owner, chat_id)[0]["steps"] == []
    assert fake_ollama.json_calls == []


def search(client: TestClient, project_id: str) -> Any:
    body = {"query": "Which beach is losing shoreline?", "strategy": "agentic"}
    return client.post(f"{PROJECTS}/{project_id}/search", json=body)


def test_search_returns_what_the_agent_gathered_and_did(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    project_id = indexed_project(owner, agentic_app)
    one_search(fake_ollama)

    body = search(owner, project_id).json()

    assert body["results"]
    assert [step["action"] for step in body["steps"]] == ["search", "check"]


def test_search_says_when_the_model_is_unavailable(owner: TestClient, agentic_app: FastAPI) -> None:
    response = search(owner, indexed_project(owner, agentic_app))

    assert (response.status_code, response.json()["code"]) == (503, "model_unavailable")


def test_the_agent_cannot_read_a_document_from_another_project(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    elsewhere = new_project(owner, name="Salary review")
    uploaded(owner, content=make_pdf(["Salary bands"]), name="salaries.pdf", project_id=elsewhere)
    project_id = indexed_project(owner, agentic_app)
    plan(fake_ollama, [choose("read_page", document="salaries.pdf", page=1), "stop"], [], [])

    body = search(owner, project_id).json()

    assert body["results"] == []
    assert body["steps"][0]["result"] == "rejected: no such page"


def test_the_agent_can_read_a_page_of_its_own_project(
    owner: TestClient, agentic_app: FastAPI, fake_ollama: FakeOllama
) -> None:
    project_id = indexed_project(owner, agentic_app)
    name = owner.get(f"{PROJECTS}/{project_id}/documents").json()["items"][0]["name"]
    plan(fake_ollama, [choose("read_page", document=name, page=1)], [DRAFT], [verdict(True)])

    body = search(owner, project_id).json()

    assert [(hit["page"], hit["distance"]) for hit in body["results"]] == [(1, None)]
