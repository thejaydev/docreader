from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from tests.api.helpers import API
from tests.api.test_chat_sessions import CHATS, new_chat
from tests.api.test_documents import new_project, uploaded
from tests.api.test_projects import PROJECTS, bearer
from tests.fakes.auth import InMemoryAuthStore
from tests.pdfs import make_pdf

STATS = f"{API}/stats"
NOTHING = {"projects": 0, "documents": 0, "chat_sessions": 0}


@pytest.fixture
def owner(app: FastAPI, member: User) -> TestClient:
    return bearer(app, member)


def test_a_new_user_has_nothing(owner: TestClient) -> None:
    assert owner.get(STATS).json() == NOTHING


def test_it_counts_what_the_user_made_and_a_shared_document_once(owner: TestClient) -> None:
    first, second = new_project(owner), new_project(owner, "Second study")
    report = make_pdf(["Coastal erosion near Dumas beach."])
    uploaded(owner, content=report, project_id=first)
    uploaded(owner, content=report, project_id=second)
    uploaded(owner, content=make_pdf(["Monsoon rainfall."]), project_id=first)
    for project in (first, first, second):
        new_chat(owner, project)

    assert owner.get(STATS).json() == {"projects": 2, "documents": 2, "chat_sessions": 3}


def test_deleted_things_are_not_counted(owner: TestClient) -> None:
    kept, dropped = new_project(owner), new_project(owner, "Second study")
    uploaded(owner, content=make_pdf(["Only in the dropped project."]), project_id=dropped)
    new_chat(owner, dropped)
    chat = new_chat(owner, kept)["id"]
    new_chat(owner, kept)

    owner.delete(f"{PROJECTS}/{dropped}")
    owner.delete(f"{CHATS}/{chat}")

    assert owner.get(STATS).json() == {"projects": 1, "documents": 0, "chat_sessions": 1}


@pytest.mark.parametrize("role", ["user", "admin"])
def test_another_users_things_are_never_counted(
    app: FastAPI, owner: TestClient, store: InMemoryAuthStore, role: str
) -> None:
    project = new_project(owner)
    uploaded(owner, project_id=project)
    new_chat(owner, project)
    other = bearer(app, store.add_user("rohan.joshi@vnsgu.ac.in", role=role))

    assert other.get(STATS).json() == NOTHING


def test_it_needs_a_login(make_app: Callable[..., FastAPI]) -> None:
    assert TestClient(make_app()).get(STATS).status_code == 401
