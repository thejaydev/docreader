from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from tests.api.helpers import API
from tests.api.test_documents import new_project, uploaded
from tests.api.test_projects import bearer
from tests.fakes.auth import InMemoryAuthStore

STATS = f"{API}/admin/stats"


@pytest.fixture
def admin(app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    return bearer(app, store.add_user("meera.iyer@vnsgu.ac.in", role="admin"))


def test_an_admin_sees_totals_across_all_accounts(
    app: FastAPI, admin: TestClient, member: User, store: InMemoryAuthStore
) -> None:
    store.add_user("rohan.joshi@vnsgu.ac.in", is_active=False)
    student = bearer(app, member)
    uploaded(student, project_id=new_project(student))

    assert admin.get(STATS).json() == {
        "users": 3,
        "active_users": 2,
        "admins": 1,
        "documents": 1,
    }


def test_the_answer_holds_numbers_only(admin: TestClient) -> None:
    assert all(isinstance(value, int) for value in admin.get(STATS).json().values())


def test_an_ordinary_user_is_refused(app: FastAPI, member: User) -> None:
    assert bearer(app, member).get(STATS).status_code == 403


def test_it_needs_a_login(make_app: Callable[..., FastAPI]) -> None:
    assert TestClient(make_app()).get(STATS).status_code == 401
