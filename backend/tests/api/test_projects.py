import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from tests.api.helpers import API, sign_in
from tests.fakes.auth import FakeClock, InMemoryAuthStore

PROJECTS = f"{API}/projects"
PROJECT_KEYS = {"id", "name", "description", "default_strategy", "created_at", "updated_at"}
UNKNOWN_ID = "7d3f2a91-5c48-4e6b-9a17-2b8d4f0c6e35"
THESIS = "Thesis: Monsoon Rainfall Study"
SETTINGS = {"chunk_size": 800, "chunk_overlap": 120, "top_k": 4, "temperature": 0.1}


def bearer(app: FastAPI, user: User) -> TestClient:
    client, body = sign_in(app, user.email)
    client.headers["Authorization"] = f"Bearer {body['access_token']}"
    return client


@pytest.fixture
def owner(app: FastAPI, member: User) -> TestClient:
    return bearer(app, member)


@pytest.fixture
def stranger(app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    return bearer(app, store.add_user("arjun.desai@vnsgu.ac.in"))


def create(client: TestClient, name: str = THESIS, **fields: Any) -> dict[str, Any]:
    response = client.post(PROJECTS, json={**SETTINGS, "name": name, **fields})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def project_requests(project_id: str) -> list[tuple[str, str, dict[str, Any] | None]]:
    return [
        ("GET", f"{PROJECTS}/{project_id}", None),
        ("PATCH", f"{PROJECTS}/{project_id}", {"name": "Renamed"}),
        ("DELETE", f"{PROJECTS}/{project_id}", None),
        ("GET", f"{PROJECTS}/{project_id}/settings", None),
        ("PATCH", f"{PROJECTS}/{project_id}/settings", {"top_k": 6}),
    ]


ALL_REQUESTS = [
    ("GET", PROJECTS, None),
    ("POST", PROJECTS, {**SETTINGS, "name": THESIS}),
    ("GET", f"{API}/settings/defaults", None),
    *project_requests(UNKNOWN_ID),
]


# --- Access ---


@pytest.mark.parametrize(("method", "url", "body"), ALL_REQUESTS)
@pytest.mark.parametrize("authorization", [None, "Bearer not-a-real-token"])
def test_every_route_requires_a_valid_token(
    client: TestClient, method: str, url: str, body: Any, authorization: str | None
) -> None:
    headers = {"Authorization": authorization} if authorization else {}

    response = client.request(method, url, json=body, headers=headers)

    assert response.status_code == 401


def test_an_expired_token_is_refused(owner: TestClient, clock: FakeClock) -> None:
    clock.advance(16 * 60)

    assert owner.get(PROJECTS).status_code == 401


@pytest.mark.parametrize(("method", "url", "body"), ALL_REQUESTS)
def test_a_user_who_must_change_password_is_refused(
    app: FastAPI, store: InMemoryAuthStore, method: str, url: str, body: Any
) -> None:
    newcomer = bearer(app, store.add_user("kavya.mehta@vnsgu.ac.in", must_change_password=True))

    response = newcomer.request(method, url, json=body)

    assert response.status_code == 403
    assert response.json()["code"] == "password_change_required"


@pytest.mark.parametrize("intruder_role", ["user", "admin"])
def test_another_users_project_always_looks_missing(
    app: FastAPI, store: InMemoryAuthStore, owner: TestClient, intruder_role: str
) -> None:
    project_id = create(owner)["id"]
    intruder = bearer(app, store.add_user("rohan.joshi@vnsgu.ac.in", role=intruder_role))

    for method, url, body in project_requests(project_id):
        assert intruder.request(method, url, json=body).status_code == 404, (method, url)
    assert intruder.get(PROJECTS).json()["items"] == []
    assert owner.get(f"{PROJECTS}/{project_id}").json()["name"] == THESIS


# --- Create ---


def test_creating_a_project_returns_it_with_default_settings(owner: TestClient) -> None:
    project = create(owner, description="Rainfall reports from 1990 to 2025.")

    settings = owner.get(f"{PROJECTS}/{project['id']}/settings").json()
    assert set(project) == PROJECT_KEYS
    assert project["name"] == THESIS
    assert project["description"] == "Rainfall reports from 1990 to 2025."
    assert project["default_strategy"] == "simple"
    assert (
        settings["chunk_size"],
        settings["chunk_overlap"],
        settings["top_k"],
        settings["temperature"],
    ) == (800, 120, 4, 0.1)


def test_the_name_and_description_are_trimmed_and_description_is_optional(
    owner: TestClient,
) -> None:
    project = create(owner, f"  {THESIS}  ")

    assert project["name"] == THESIS
    assert project["description"] == ""


@pytest.mark.parametrize("name", ["", "    ", "x" * 121, None, 42])
def test_an_invalid_name_is_rejected(owner: TestClient, name: Any) -> None:
    response = owner.post(PROJECTS, json={**SETTINGS, "name": name})

    assert response.status_code == 422
    assert response.json()["field_errors"][0]["field"] == "body.name"


@pytest.mark.parametrize("name", ["x", "x" * 120])
def test_a_name_at_the_length_limits_is_accepted(owner: TestClient, name: str) -> None:
    assert create(owner, name)["name"] == name


def test_the_description_length_limit(owner: TestClient) -> None:
    create(owner, "Exactly at the limit", description="d" * 2000)

    response = owner.post(PROJECTS, json={**SETTINGS, "name": "Over", "description": "d" * 2001})

    assert response.status_code == 422


@pytest.mark.parametrize(
    "text",
    [
        "ચોમાસાનો અભ્યાસ",
        "मानसून अध्ययन 🌧️👩‍🔬",
        "'; DROP TABLE projects; --",
        "<script>alert(1)</script>",
        "SQL injection notes",
    ],
)
def test_text_is_stored_exactly_as_typed(owner: TestClient, text: str) -> None:
    project = create(owner, text, description=text)

    stored = owner.get(f"{PROJECTS}/{project['id']}").json()
    assert (stored["name"], stored["description"]) == (text, text)


def test_a_multi_line_description_keeps_its_lines(owner: TestClient) -> None:
    text = "Sources:\n\t- IMD bulletins\r\n\t- State reports"

    assert create(owner, description=text)["description"] == text


@pytest.mark.parametrize("field", ["name", "description"])
@pytest.mark.parametrize("bad", ["\x00", "\x07", "\x1b[31m", "\ud800"])
def test_control_characters_are_rejected(owner: TestClient, field: str, bad: str) -> None:
    payload = {**SETTINGS, "name": "Field notes", field: f"Field{bad}notes"}
    body = json.dumps(payload).encode()

    response = owner.post(PROJECTS, content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422


def test_a_duplicate_name_in_any_capitals_conflicts(owner: TestClient) -> None:
    create(owner)

    response = owner.post(PROJECTS, json={**SETTINGS, "name": THESIS.upper()})

    assert response.status_code == 409
    assert response.json()["code"] == "project_name_taken"


def test_two_users_may_use_the_same_name(owner: TestClient, stranger: TestClient) -> None:
    create(owner)

    create(stranger)


@pytest.mark.parametrize("strategy", ["graph", "hybrid_rerank"])
def test_a_strategy_that_is_not_built_yet_is_refused(owner: TestClient, strategy: str) -> None:
    response = owner.post(PROJECTS, json={**SETTINGS, "name": THESIS, "default_strategy": strategy})

    assert response.status_code == 422
    assert response.json()["code"] == "strategy_unavailable"


@pytest.mark.parametrize(
    "extra",
    [{"default_strategy": "magic"}, {"owner_id": UNKNOWN_ID}, {"id": UNKNOWN_ID}],
)
def test_unknown_values_and_fields_are_rejected(owner: TestClient, extra: dict[str, str]) -> None:
    assert owner.post(PROJECTS, json={**SETTINGS, "name": THESIS, **extra}).status_code == 422


def test_an_oversized_body_and_broken_json_are_refused(owner: TestClient) -> None:
    huge = owner.post(PROJECTS, json={**SETTINGS, "name": "Huge", "description": "d" * 1_100_000})
    broken = owner.post(
        PROJECTS, content=b'{"name": ', headers={"Content-Type": "application/json"}
    )

    assert (huge.status_code, broken.status_code) == (413, 422)


def test_the_chosen_settings_are_saved_with_the_project(owner: TestClient) -> None:
    chosen: dict[str, Any] = {
        "chunk_size": 400,
        "chunk_overlap": 200,
        "top_k": 10,
        "temperature": 0,
    }

    project = create(owner, **chosen)

    saved = owner.get(f"{PROJECTS}/{project['id']}/settings").json()
    assert {key: saved[key] for key in chosen} == chosen
    assert saved["settings_version"] == 1


@pytest.mark.parametrize("missing", sorted(SETTINGS))
def test_every_setting_must_be_sent(
    owner: TestClient, store: InMemoryAuthStore, missing: str
) -> None:
    body = {key: value for key, value in SETTINGS.items() if key != missing}

    response = owner.post(PROJECTS, json={"name": THESIS, **body})

    assert response.status_code == 422
    assert response.json()["field_errors"][0]["field"] == f"body.{missing}"
    assert store.projects == {}


@pytest.mark.parametrize(
    "change",
    [
        {"chunk_size": 199},
        {"chunk_size": 2001},
        {"chunk_overlap": -1},
        {"chunk_overlap": 401},
        {"top_k": 0},
        {"top_k": 11},
        {"top_k": 2.5},
        {"top_k": True},
        {"chunk_size": "800"},
        {"temperature": 1.1},
    ],
)
def test_an_invalid_setting_creates_nothing(
    owner: TestClient, store: InMemoryAuthStore, change: dict[str, Any]
) -> None:
    response = owner.post(PROJECTS, json={**SETTINGS, "name": THESIS, **change})

    assert response.status_code == 422
    assert response.json()["field_errors"][0]["field"] == f"body.{next(iter(change))}"
    assert store.projects == {}


def test_a_temperature_that_is_not_a_number_is_refused(owner: TestClient) -> None:
    body = json.dumps({**SETTINGS, "name": THESIS, "temperature": float("nan")})

    response = owner.post(PROJECTS, content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422


# --- List and read ---


def names(page: dict[str, Any]) -> list[str]:
    return [item["name"] for item in page["items"]]


def create_in_order(owner: TestClient, clock: FakeClock, count: int) -> list[str]:
    """Create numbered projects a second apart and return their names, newest first."""
    created = []
    for number in range(1, count + 1):
        clock.advance(1)
        created.append(create(owner, f"Survey batch {number:02d}")["name"])
    return created[::-1]


def test_no_projects_gives_an_empty_page(owner: TestClient) -> None:
    assert owner.get(PROJECTS).json() == {"items": [], "next_cursor": None}


def test_only_my_live_projects_are_listed_newest_first(
    owner: TestClient, stranger: TestClient, clock: FakeClock
) -> None:
    newest_first = create_in_order(owner, clock, 3)
    create(stranger, "Someone else's project")
    deleted = owner.get(PROJECTS).json()["items"][1]
    owner.delete(f"{PROJECTS}/{deleted['id']}")

    assert names(owner.get(PROJECTS).json()) == [newest_first[0], newest_first[2]]


def test_scrolling_returns_every_project_once(owner: TestClient, clock: FakeClock) -> None:
    newest_first = create_in_order(owner, clock, 25)

    first = owner.get(PROJECTS).json()
    second = owner.get(PROJECTS, params={"cursor": first["next_cursor"]}).json()

    assert len(first["items"]) == 20
    assert names(first) + names(second) == newest_first
    assert second["next_cursor"] is None


def test_projects_created_at_the_same_instant_are_not_skipped(owner: TestClient) -> None:
    created = {create(owner, f"Same moment {number}")["name"] for number in range(5)}
    seen: list[str] = []
    cursor = None

    for _ in range(3):
        params: dict[str, Any] = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = owner.get(PROJECTS, params=params).json()
        seen += names(page)
        cursor = page["next_cursor"]

    assert sorted(seen) == sorted(created)
    assert cursor is None


def test_a_project_added_while_scrolling_does_not_repeat_others(
    owner: TestClient, clock: FakeClock
) -> None:
    newest_first = create_in_order(owner, clock, 4)
    first = owner.get(PROJECTS, params={"limit": 2}).json()
    clock.advance(1)
    create(owner, "Added while scrolling")

    second = owner.get(PROJECTS, params={"limit": 2, "cursor": first["next_cursor"]}).json()

    assert names(second) == newest_first[2:]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"cursor": "not-a-cursor"},
        {"cursor": "bm90fGEtY3Vyc29y"},
        {"cursor": "%%%"},
        {"cursor": "a" * 500},
    ],
)
def test_bad_paging_values_are_rejected(owner: TestClient, params: dict[str, Any]) -> None:
    assert owner.get(PROJECTS, params=params).status_code == 422


def test_a_missing_or_malformed_id(owner: TestClient) -> None:
    assert owner.get(f"{PROJECTS}/{UNKNOWN_ID}").status_code == 404
    assert owner.get(f"{PROJECTS}/not-an-id").status_code == 422


# --- Update and delete ---


def test_changing_one_field_leaves_the_others(owner: TestClient, clock: FakeClock) -> None:
    project = create(owner, description="First draft.")
    clock.advance(60)

    updated = owner.patch(
        f"{PROJECTS}/{project['id']}", json={"description": "Second draft."}
    ).json()

    assert updated["name"] == THESIS
    assert updated["description"] == "Second draft."
    assert updated["updated_at"] > project["updated_at"]


@pytest.mark.parametrize(
    "body", [{}, {"name": None}, {"description": None}, {"name": "  "}, {"owner_id": UNKNOWN_ID}]
)
def test_an_invalid_update_is_rejected(owner: TestClient, body: dict[str, Any]) -> None:
    project = create(owner)

    assert owner.patch(f"{PROJECTS}/{project['id']}", json=body).status_code == 422


def test_renaming_only_the_capitals_works_but_taking_another_name_conflicts(
    owner: TestClient,
) -> None:
    project = create(owner)
    create(owner, "Coastal Erosion Survey")
    url = f"{PROJECTS}/{project['id']}"

    assert owner.patch(url, json={"name": THESIS.upper()}).status_code == 200
    assert owner.patch(url, json={"name": "coastal erosion survey"}).status_code == 409
    assert owner.get(url).json()["name"] == THESIS.upper()


def test_a_deleted_project_is_gone_and_its_name_is_free(
    owner: TestClient, store: InMemoryAuthStore
) -> None:
    project_id = create(owner)["id"]

    assert owner.delete(f"{PROJECTS}/{project_id}").status_code == 204

    for method, url, body in project_requests(project_id):
        assert owner.request(method, url, json=body).status_code == 404, (method, url)
    assert len(store.projects) == 1
    create(owner)


def test_a_failed_save_leaves_no_half_created_project(
    owner: TestClient, store: InMemoryAuthStore
) -> None:
    store.fail_commit = True

    assert owner.post(PROJECTS, json={**SETTINGS, "name": THESIS}).status_code == 503
    assert (store.projects, store.project_settings) == ({}, {})


def test_the_browser_is_allowed_to_send_delete(
    make_app: Callable[..., FastAPI],
) -> None:
    client = TestClient(make_app())

    response = client.options(
        f"{PROJECTS}/{UNKNOWN_ID}",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "DELETE",
        },
    )

    assert response.status_code == 200
