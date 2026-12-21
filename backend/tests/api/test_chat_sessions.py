from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from tests.api.helpers import API
from tests.api.test_projects import PROJECTS, UNKNOWN_ID, bearer, create
from tests.fakes.auth import FakeClock, InMemoryAuthStore

CHATS = f"{API}/chat-sessions"
CHAT_KEYS = {"id", "project_id", "title", "strategy", "created_at", "updated_at"}


@pytest.fixture
def owner(app: FastAPI, member: User) -> TestClient:
    return bearer(app, member)


def chats_of(project_id: str) -> str:
    return f"{PROJECTS}/{project_id}/chat-sessions"


def new_chat(client: TestClient, project_id: str, **body: Any) -> dict[str, Any]:
    response = client.post(chats_of(project_id), json=body)
    assert response.status_code == 201, response.text
    chat: dict[str, Any] = response.json()
    return chat


def titles(client: TestClient, project_id: str) -> list[str]:
    return [chat["title"] for chat in client.get(chats_of(project_id)).json()["items"]]


def test_a_chat_without_a_title_is_called_new_chat(owner: TestClient) -> None:
    project_id = create(owner)["id"]

    chat = new_chat(owner, project_id)
    bodiless = owner.post(chats_of(project_id))

    assert set(chat) == CHAT_KEYS
    assert (chat["title"], chat["strategy"], chat["project_id"]) == (
        "New chat",
        "simple",
        project_id,
    )
    assert bodiless.status_code == 201
    assert bodiless.json()["title"] == "New chat"


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ("  Rainfall questions  ", "Rainfall questions"),
        ("ચોમાસું और मानसून 🌧", "ચોમાસું और मानसून 🌧"),
        ("t" * 200, "t" * 200),
        ("'; DROP TABLE chat_sessions; --", "'; DROP TABLE chat_sessions; --"),
    ],
)
def test_a_given_title_is_saved_trimmed(owner: TestClient, sent: str, kept: str) -> None:
    project_id = create(owner)["id"]

    assert new_chat(owner, project_id, title=sent)["title"] == kept


@pytest.mark.parametrize(
    "body",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "t" * 201},
        {"title": "two\nlines"},
        {"title": "null\x00byte"},
        {"title": None},
        {"title": 7},
        {"title": "ok", "owner_id": UNKNOWN_ID},
        {"strategy": "simple"},
    ],
)
def test_an_invalid_chat_is_rejected(owner: TestClient, body: dict[str, Any]) -> None:
    project_id = create(owner)["id"]

    assert owner.post(chats_of(project_id), json=body).status_code == 422
    assert titles(owner, project_id) == []


def test_two_chats_may_share_a_title(owner: TestClient) -> None:
    project_id = create(owner)["id"]

    first = new_chat(owner, project_id, title="Rainfall")
    second = new_chat(owner, project_id, title="Rainfall")

    assert first["id"] != second["id"]


def test_chats_scroll_newest_first_without_repeats(owner: TestClient, clock: FakeClock) -> None:
    project_id = create(owner)["id"]
    for number in range(5):
        new_chat(owner, project_id, title=f"Chat {number}")
        clock.advance(1)

    seen: list[str] = []
    cursor = None
    for _ in range(3):
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = owner.get(chats_of(project_id), params=params).json()
        seen += [chat["title"] for chat in page["items"]]
        cursor = page["next_cursor"]

    assert seen == [f"Chat {number}" for number in (4, 3, 2, 1, 0)]
    assert cursor is None


def test_a_project_without_chats_gives_an_empty_list(owner: TestClient) -> None:
    project_id = create(owner)["id"]

    response = owner.get(chats_of(project_id))

    assert response.json() == {"items": [], "next_cursor": None}


@pytest.mark.parametrize("params", [{"cursor": "not-a-cursor"}, {"limit": 0}, {"limit": 101}])
def test_a_bad_cursor_or_page_size_is_refused(owner: TestClient, params: dict[str, Any]) -> None:
    project_id = create(owner)["id"]

    assert owner.get(chats_of(project_id), params=params).status_code == 422


def test_chats_of_another_project_never_appear(owner: TestClient) -> None:
    first = create(owner)["id"]
    second = create(owner, "Coastal Survey")["id"]
    new_chat(owner, first, title="Monsoon")
    new_chat(owner, second, title="Erosion")

    assert titles(owner, first) == ["Monsoon"]


def test_renaming_changes_only_the_title_and_updated_time(
    owner: TestClient, clock: FakeClock
) -> None:
    chat = new_chat(owner, create(owner)["id"])
    clock.advance(300)

    renamed = owner.patch(f"{CHATS}/{chat['id']}", json={"title": " Rainfall trends "}).json()

    assert renamed["title"] == "Rainfall trends"
    assert renamed["updated_at"] > chat["updated_at"]
    assert renamed == {**chat, "title": "Rainfall trends", "updated_at": renamed["updated_at"]}
    assert owner.get(f"{CHATS}/{chat['id']}").json() == renamed


@pytest.mark.parametrize(
    "body", [{}, {"title": ""}, {"title": None}, {"title": "t" * 201}, {"strategy": "graph"}]
)
def test_an_invalid_rename_is_rejected(owner: TestClient, body: dict[str, Any]) -> None:
    chat = new_chat(owner, create(owner)["id"])

    assert owner.patch(f"{CHATS}/{chat['id']}", json=body).status_code == 422


def test_a_deleted_chat_is_gone(owner: TestClient) -> None:
    project_id = create(owner)["id"]
    chat = new_chat(owner, project_id)
    url = f"{CHATS}/{chat['id']}"

    assert owner.delete(url).status_code == 204

    assert titles(owner, project_id) == []
    assert owner.get(url).status_code == 404
    assert owner.patch(url, json={"title": "Back"}).status_code == 404
    assert owner.delete(url).status_code == 404


@pytest.mark.parametrize("role", ["user", "admin"])
def test_another_users_chats_look_missing(
    app: FastAPI, store: InMemoryAuthStore, owner: TestClient, role: str
) -> None:
    project_id = create(owner)["id"]
    url = f"{CHATS}/{new_chat(owner, project_id, title='Private')['id']}"
    intruder = bearer(app, store.add_user("rohan.joshi@vnsgu.ac.in", role=role))

    responses = [
        intruder.post(chats_of(project_id), json={}),
        intruder.get(chats_of(project_id)),
        intruder.get(url),
        intruder.patch(url, json={"title": "Taken"}),
        intruder.delete(url),
    ]

    assert [r.status_code for r in responses] == [404] * len(responses)
    assert titles(owner, project_id) == ["Private"]


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("POST", chats_of(UNKNOWN_ID)),
        ("GET", chats_of(UNKNOWN_ID)),
        ("GET", f"{CHATS}/{UNKNOWN_ID}"),
        ("PATCH", f"{CHATS}/{UNKNOWN_ID}"),
        ("DELETE", f"{CHATS}/{UNKNOWN_ID}"),
    ],
)
def test_chat_routes_require_a_login(client: TestClient, method: str, url: str) -> None:
    assert client.request(method, url).status_code == 401


def test_deleting_a_project_makes_its_chats_unreachable(owner: TestClient) -> None:
    project_id = create(owner)["id"]
    chat = new_chat(owner, project_id)

    owner.delete(f"{PROJECTS}/{project_id}")

    assert owner.get(chats_of(project_id)).status_code == 404
    assert owner.post(chats_of(project_id), json={}).status_code == 404
    assert owner.get(f"{CHATS}/{chat['id']}").status_code == 404


def test_the_api_limit_applies_to_chats(make_app: Callable[..., FastAPI], member: User) -> None:
    client = bearer(make_app(api_rate_limit_per_minute=2), member)

    responses = [client.get(f"{CHATS}/{UNKNOWN_ID}") for _ in range(3)]

    assert [r.status_code for r in responses] == [404, 404, 429]
