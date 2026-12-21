from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.db.models import User
from tests.api.helpers import API, USERS
from tests.api.test_projects import PROJECTS, SETTINGS, bearer
from tests.fakes.auth import FakeClock, InMemoryAuthStore

LIMIT = 3


@pytest.fixture
def limited(make_app: Callable[..., FastAPI]) -> FastAPI:
    return make_app(api_rate_limit_per_minute=LIMIT)


@pytest.mark.parametrize("url", [PROJECTS, f"{API}/settings/defaults", USERS])
def test_a_user_is_slowed_down_after_the_limit(limited: FastAPI, admin: User, url: str) -> None:
    client = bearer(limited, admin)

    statuses = [client.get(url).status_code for _ in range(LIMIT + 1)]

    assert statuses == [200, 200, 200, 429]
    assert int(client.get(url).headers["Retry-After"]) > 0


def test_the_allowance_is_shared_between_routes(limited: FastAPI, admin: User) -> None:
    client = bearer(limited, admin)
    for url in (PROJECTS, USERS, PROJECTS):
        client.get(url)

    response = client.post(PROJECTS, json={**SETTINGS, "name": "Glacier Retreat Survey"})

    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"


def test_one_users_calls_do_not_limit_another(limited: FastAPI, admin: User, member: User) -> None:
    busy = bearer(limited, admin)
    for _ in range(LIMIT + 1):
        busy.get(PROJECTS)

    assert bearer(limited, member).get(PROJECTS).status_code == 200


def test_the_limit_lifts_after_a_minute(
    limited: FastAPI, store: InMemoryAuthStore, clock: FakeClock
) -> None:
    client = bearer(limited, store.add_user("nisha.patel@vnsgu.ac.in"))
    for _ in range(LIMIT + 1):
        client.get(PROJECTS)

    clock.advance(61)

    assert client.get(PROJECTS).status_code == 200
