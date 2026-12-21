from datetime import timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.api.helpers import API
from tests.api.test_projects import bearer
from tests.fakes.auth import NOW, InMemoryAuthStore

USERS = f"{API}/users"


def admin_with_twelve_students(app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
    for number in range(1, 13):
        store.add_user(
            f"student{number:02}@vnsgu.ac.in", created_at=NOW + timedelta(minutes=number)
        )
    return bearer(app, admin)


def test_newest_first_returns_the_latest_ten_accounts(
    app: FastAPI, store: InMemoryAuthStore
) -> None:
    admin = admin_with_twelve_students(app, store)

    page = admin.get(USERS, params={"order": "newest", "limit": 10}).json()

    assert [user["email"] for user in page["items"]][:2] == [
        "student12@vnsgu.ac.in",
        "student11@vnsgu.ac.in",
    ]
    assert (len(page["items"]), page["total"]) == (10, 13)


def test_the_list_stays_oldest_first_unless_asked(app: FastAPI, store: InMemoryAuthStore) -> None:
    admin = admin_with_twelve_students(app, store)

    first = admin.get(USERS).json()["items"][0]["email"]

    assert first == "meera.iyer@vnsgu.ac.in"


def test_an_unknown_order_is_rejected(app: FastAPI, store: InMemoryAuthStore) -> None:
    admin = admin_with_twelve_students(app, store)

    assert admin.get(USERS, params={"order": "email; drop table"}).status_code == 422
