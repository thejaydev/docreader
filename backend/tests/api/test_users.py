import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import AuthEventType
from app.db.models import User
from tests.api.helpers import (
    ADMIN_USER_KEYS,
    ME,
    NEW_PASSWORD,
    PASSWORD,
    USERS,
    login,
    sign_in,
)
from tests.fakes.auth import NOW, FakeClock, InMemoryAuthStore

NEW_EMAIL = "arjun.mehta@vnsgu.ac.in"
Bearer = Callable[[User], dict[str, str]]


def new_user_body(**overrides: Any) -> dict[str, Any]:
    return {"email": NEW_EMAIL, "password": PASSWORD, **overrides}


class TestCreateUser:
    def test_an_admin_creates_a_user_who_must_change_the_password(
        self, client: TestClient, admin: User, bearer: Bearer, store: InMemoryAuthStore
    ) -> None:
        response = client.post(
            USERS, headers=bearer(admin), json=new_user_body(email="Arjun.Mehta@VNSGU.ac.in")
        )

        body = response.json()
        assert response.status_code == 201
        assert set(body) == ADMIN_USER_KEYS
        assert body["email"] == NEW_EMAIL
        assert (body["role"], body["must_change_password"], body["is_active"]) == (
            "user",
            True,
            True,
        )
        assert PASSWORD not in response.text
        (event,) = store.events_of(AuthEventType.USER_CREATED)
        assert event.detail == {"actor_id": str(admin.id)}

    def test_the_new_user_can_log_in_straight_away(
        self, app: FastAPI, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        client.post(USERS, headers=bearer(admin), json=new_user_body())

        response = login(TestClient(app), NEW_EMAIL)

        assert response.status_code == 200
        assert response.json()["user"]["must_change_password"] is True

    def test_another_admin_can_be_created(
        self, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        response = client.post(USERS, headers=bearer(admin), json=new_user_body(role="admin"))

        assert response.json()["role"] == "admin"

    @pytest.mark.parametrize("email", [NEW_EMAIL, "ARJUN.MEHTA@VNSGU.AC.IN"])
    def test_a_duplicate_email_in_any_case_is_a_409(
        self, client: TestClient, admin: User, bearer: Bearer, store: InMemoryAuthStore, email: str
    ) -> None:
        store.add_user(NEW_EMAIL)

        response = client.post(USERS, headers=bearer(admin), json=new_user_body(email=email))

        assert response.status_code == 409
        assert response.json()["code"] == "email_taken"

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"email": NEW_EMAIL},
            {"password": PASSWORD},
            {"email": "arjun@@vnsgu", "password": PASSWORD},
            {"email": NEW_EMAIL, "password": "short-pw-1"},
            {"email": NEW_EMAIL, "password": PASSWORD, "role": "superuser"},
            {"email": NEW_EMAIL, "password": PASSWORD, "is_active": False},
            {"email": NEW_EMAIL, "password": PASSWORD, "failed_login_count": 9},
            {"email": "a" * 310 + "@vnsgu.ac.in", "password": PASSWORD},
        ],
        ids=[
            "empty",
            "no password",
            "no email",
            "bad email",
            "weak password",
            "unknown role",
            "is_active not allowed",
            "counter not allowed",
            "email over 320",
        ],
    )
    def test_invalid_bodies_are_422_and_never_echo_the_password(
        self, client: TestClient, admin: User, bearer: Bearer, payload: dict[str, Any]
    ) -> None:
        response = client.post(USERS, headers=bearer(admin), json=payload)

        assert response.status_code == 422
        assert PASSWORD not in response.text


ADMIN_ONLY_ROUTES = [
    ("POST", "/users", {"json": new_user_body()}),
    ("GET", "/users", {}),
    ("GET", f"/users/{uuid.uuid4()}", {}),
    ("PATCH", f"/users/{uuid.uuid4()}", {"json": {"is_active": False}}),
    ("POST", f"/users/{uuid.uuid4()}/reset-password", {"json": {"new_password": NEW_PASSWORD}}),
    ("POST", f"/users/{uuid.uuid4()}/unlock", {}),
]


class TestWhoMayCall:
    @pytest.mark.parametrize(("method", "path", "kwargs"), ADMIN_ONLY_ROUTES)
    def test_a_regular_user_is_forbidden(
        self,
        client: TestClient,
        member: User,
        bearer: Bearer,
        method: str,
        path: str,
        kwargs: dict[str, Any],
    ) -> None:
        response = client.request(method, f"/api/v1{path}", headers=bearer(member), **kwargs)

        assert response.status_code == 403
        assert response.json()["code"] == "forbidden"

    @pytest.mark.parametrize(("method", "path", "kwargs"), ADMIN_ONLY_ROUTES)
    def test_no_token_is_a_401(
        self, client: TestClient, method: str, path: str, kwargs: dict[str, Any]
    ) -> None:
        assert client.request(method, f"/api/v1{path}", **kwargs).status_code == 401

    def test_a_disabled_admin_loses_access_at_once(
        self, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        headers = bearer(admin)
        admin.is_active = False

        assert client.get(USERS, headers=headers).status_code == 401

    def test_a_demoted_admin_loses_admin_rights_on_the_next_request(
        self, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        headers = bearer(admin)
        admin.role = "user"

        assert client.get(USERS, headers=headers).status_code == 403

    def test_a_regular_user_cannot_read_their_own_record_here(
        self, client: TestClient, member: User, bearer: Bearer
    ) -> None:
        response = client.get(f"{USERS}/{member.id}", headers=bearer(member))

        assert response.status_code == 403


class TestListAndGet:
    def test_the_default_page_has_the_standard_paging_envelope(
        self, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        response = client.get(USERS, headers=bearer(admin))

        body = response.json()
        assert response.status_code == 200
        assert set(body) == {"items", "total", "limit", "offset"}
        assert (body["total"], body["limit"], body["offset"]) == (2, 20, 0)
        assert all(set(item) == ADMIN_USER_KEYS for item in body["items"])

    def test_paging_walks_through_everyone_exactly_once(
        self, client: TestClient, admin: User, bearer: Bearer, store: InMemoryAuthStore
    ) -> None:
        for number in range(6):
            store.add_user(f"student{number}@vnsgu.ac.in", created_at=NOW)

        seen: list[str] = []
        for offset in (0, 3, 6):
            page = client.get(f"{USERS}?limit=3&offset={offset}", headers=bearer(admin)).json()
            seen += [item["id"] for item in page["items"]]

        assert len(seen) == len(set(seen)) == 7

    def test_an_offset_past_the_end_is_an_empty_page_with_the_true_total(
        self, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        body = client.get(f"{USERS}?offset=500", headers=bearer(admin)).json()

        assert (body["items"], body["total"]) == ([], 1)

    @pytest.mark.parametrize(
        "query", ["limit=0", "limit=101", "limit=-1", "limit=abc", "offset=-1", "offset=1.5"]
    )
    def test_bad_paging_numbers_are_422(
        self, client: TestClient, admin: User, bearer: Bearer, query: str
    ) -> None:
        assert client.get(f"{USERS}?{query}", headers=bearer(admin)).status_code == 422

    def test_one_user_by_id(
        self, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        response = client.get(f"{USERS}/{member.id}", headers=bearer(admin))

        assert response.status_code == 200
        assert response.json()["email"] == member.email
        assert "password_hash" not in response.text

    def test_an_unknown_id_is_404_and_a_malformed_id_is_422(
        self, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        assert client.get(f"{USERS}/{uuid.uuid4()}", headers=bearer(admin)).status_code == 404
        for bad in ["not-a-uuid", "1 OR 1=1", "%27%20OR%201%3D1"]:
            assert client.get(f"{USERS}/{bad}", headers=bearer(admin)).status_code == 422


class TestUpdateUser:
    def test_a_role_change_takes_effect_on_the_targets_next_request(
        self, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        member_headers = bearer(member)
        assert client.get(USERS, headers=member_headers).status_code == 403

        response = client.patch(
            f"{USERS}/{member.id}", headers=bearer(admin), json={"role": "admin"}
        )

        assert response.status_code == 200
        assert client.get(USERS, headers=member_headers).status_code == 200

    def test_the_email_is_lowercased_and_a_taken_one_is_a_409(
        self, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        ok = client.patch(
            f"{USERS}/{member.id}", headers=bearer(admin), json={"email": "Priya.S@VNSGU.ac.in"}
        )
        taken = client.patch(
            f"{USERS}/{member.id}", headers=bearer(admin), json={"email": admin.email.upper()}
        )

        assert ok.json()["email"] == "priya.s@vnsgu.ac.in"
        assert taken.status_code == 409
        assert taken.json()["code"] == "email_taken"

    def test_deactivating_signs_the_user_out_everywhere_immediately(
        self, app: FastAPI, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        device, session = sign_in(app, member.email)
        user_headers = {"Authorization": f"Bearer {session['access_token']}"}

        client.patch(f"{USERS}/{member.id}", headers=bearer(admin), json={"is_active": False})

        assert device.get(ME, headers=user_headers).status_code == 401
        assert login(TestClient(app), member.email).status_code == 401

    def test_reactivating_lets_them_back_in(
        self, app: FastAPI, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        member.is_active = False

        client.patch(f"{USERS}/{member.id}", headers=bearer(admin), json={"is_active": True})

        assert login(TestClient(app), member.email).status_code == 200

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"role": None},
            {"is_active": None},
            {"role": "Admin"},
            {"role": "root"},
            {"password_hash": "$argon2id$x"},
            {"failed_login_count": 0},
            {"email": "not-an-email"},
        ],
        ids=[
            "empty",
            "null role",
            "null active",
            "capitalised role",
            "unknown role",
            "hash not writable",
            "counter not writable",
            "bad email",
        ],
    )
    def test_invalid_updates_are_422(
        self, client: TestClient, admin: User, member: User, bearer: Bearer, payload: dict[str, Any]
    ) -> None:
        response = client.patch(f"{USERS}/{member.id}", headers=bearer(admin), json=payload)

        assert response.status_code == 422

    def test_an_unknown_user_is_404_and_a_malformed_id_is_422(
        self, client: TestClient, admin: User, bearer: Bearer
    ) -> None:
        assert (
            client.patch(
                f"{USERS}/{uuid.uuid4()}", headers=bearer(admin), json={"is_active": False}
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"{USERS}/nope", headers=bearer(admin), json={"is_active": False}
            ).status_code
            == 422
        )

    @pytest.mark.parametrize("change", [{"role": "user"}, {"is_active": False}])
    def test_an_admin_cannot_demote_or_deactivate_themselves(
        self,
        client: TestClient,
        admin: User,
        bearer: Bearer,
        store: InMemoryAuthStore,
        change: dict[str, Any],
    ) -> None:
        store.add_user("second.admin@vnsgu.ac.in", role="admin")

        response = client.patch(f"{USERS}/{admin.id}", headers=bearer(admin), json=change)

        assert response.status_code == 409
        assert response.json()["code"] == "cannot_modify_self"

    def test_one_admin_can_deactivate_another_and_the_deactivated_admin_is_locked_out(
        self, client: TestClient, admin: User, store: InMemoryAuthStore, bearer: Bearer
    ) -> None:
        colleague = store.add_user("second.admin@vnsgu.ac.in", role="admin")
        colleague_headers = bearer(colleague)

        response = client.patch(
            f"{USERS}/{colleague.id}", headers=bearer(admin), json={"is_active": False}
        )

        assert response.status_code == 200
        assert client.get(USERS, headers=colleague_headers).status_code == 401
        assert admin.is_active is True


class TestResetPassword:
    def test_sets_the_password_forces_a_change_and_signs_everyone_out(
        self, app: FastAPI, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        device, _ = sign_in(app, member.email)

        response = client.post(
            f"{USERS}/{member.id}/reset-password",
            headers=bearer(admin),
            json={"new_password": NEW_PASSWORD},
        )

        assert response.status_code == 204
        assert response.content == b""
        assert device.post("/api/v1/auth/refresh").status_code == 401
        assert login(TestClient(app), member.email, PASSWORD).status_code == 401
        fresh = login(TestClient(app), member.email, NEW_PASSWORD)
        assert fresh.json()["user"]["must_change_password"] is True

    def test_a_reset_lifts_a_lockout(
        self,
        app: FastAPI,
        client: TestClient,
        admin: User,
        member: User,
        bearer: Bearer,
        clock: FakeClock,
    ) -> None:
        member.failed_login_count = 5
        member.locked_until = clock() + timedelta(minutes=10)

        client.post(
            f"{USERS}/{member.id}/reset-password",
            headers=bearer(admin),
            json={"new_password": NEW_PASSWORD},
        )

        assert login(TestClient(app), member.email, NEW_PASSWORD).status_code == 200

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"new_password": "short-pw-1"},
            {"new_password": "y" * 129},
            {"new_password": NEW_PASSWORD, "role": "admin"},
        ],
    )
    def test_invalid_bodies_are_422_without_echoing_the_password(
        self, client: TestClient, admin: User, member: User, bearer: Bearer, payload: dict[str, str]
    ) -> None:
        response = client.post(
            f"{USERS}/{member.id}/reset-password", headers=bearer(admin), json=payload
        )

        assert response.status_code == 422
        assert NEW_PASSWORD not in response.text

    def test_an_unknown_user_is_404(self, client: TestClient, admin: User, bearer: Bearer) -> None:
        response = client.post(
            f"{USERS}/{uuid.uuid4()}/reset-password",
            headers=bearer(admin),
            json={"new_password": NEW_PASSWORD},
        )

        assert response.status_code == 404


class TestUnlock:
    def test_unlocks_a_locked_account(
        self,
        app: FastAPI,
        client: TestClient,
        admin: User,
        member: User,
        bearer: Bearer,
        clock: FakeClock,
    ) -> None:
        member.failed_login_count = 5
        member.locked_until = clock() + timedelta(minutes=10)
        assert login(TestClient(app), member.email).status_code == 401

        response = client.post(f"{USERS}/{member.id}/unlock", headers=bearer(admin))

        assert response.status_code == 204
        assert login(TestClient(app), member.email).status_code == 200

    def test_unlocking_an_unlocked_account_is_fine(
        self, client: TestClient, admin: User, member: User, bearer: Bearer
    ) -> None:
        assert client.post(f"{USERS}/{member.id}/unlock", headers=bearer(admin)).status_code == 204

    def test_an_unknown_user_is_404(self, client: TestClient, admin: User, bearer: Bearer) -> None:
        assert (
            client.post(f"{USERS}/{uuid.uuid4()}/unlock", headers=bearer(admin)).status_code == 404
        )
