import re
from collections.abc import Callable
from datetime import timedelta

import httpx2 as httpx  # Starlette's TestClient is built on httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH, UserRole
from app.core.security import AccessTokenCodec
from app.db.models import User
from tests.api.helpers import (
    API,
    CHANGE_PASSWORD,
    LOGIN,
    LOGOUT,
    ME,
    NEW_PASSWORD,
    PASSWORD,
    REFRESH,
    USER_KEYS,
    cookie_value,
    login,
    refresh_cookie_header,
    sign_in,
    with_cookie,
)
from tests.fakes.auth import FakeClock, InMemoryAuthStore

EMAIL = "priya.shah@vnsgu.ac.in"


def refresh_with(app: FastAPI, token: str | None) -> httpx.Response:
    """Call refresh from a device that holds only the given cookie, as a second tab would."""
    return TestClient(app).post(REFRESH, headers=with_cookie(token) if token else {})


class TestRefresh:
    def test_exchanges_the_cookie_for_a_new_token_pair(self, app: FastAPI, member: User) -> None:
        _, session = sign_in(app, EMAIL)
        device = TestClient(app)
        first = login(device, EMAIL)

        response = device.post(REFRESH)

        assert response.status_code == 200
        assert response.json()["user"]["email"] == EMAIL
        assert cookie_value(response) not in {None, cookie_value(first)}
        assert response.json()["access_token"] != session["access_token"]

    def test_the_new_cookie_has_the_same_lockdown_attributes(
        self, app: FastAPI, member: User
    ) -> None:
        device = TestClient(app)
        login(device, EMAIL)

        lowered = refresh_cookie_header(device.post(REFRESH)).lower()

        assert "httponly" in lowered
        assert "samesite=strict" in lowered
        assert f"path={REFRESH_COOKIE_PATH}".lower() in lowered

    def test_replaying_an_old_cookie_later_is_refused_and_kills_the_session(
        self, app: FastAPI, member: User, clock: FakeClock
    ) -> None:
        device = TestClient(app)
        old = cookie_value(login(device, EMAIL))
        newest = cookie_value(device.post(REFRESH))
        clock.advance(11)

        replay = refresh_with(app, old)

        assert replay.status_code == 401
        assert replay.json()["code"] == "invalid_refresh_token"
        assert refresh_with(app, newest).status_code == 401

    def test_a_replay_inside_the_grace_window_asks_the_client_to_retry(
        self, app: FastAPI, member: User, clock: FakeClock
    ) -> None:
        device = TestClient(app)
        old = cookie_value(login(device, EMAIL))
        newest = cookie_value(device.post(REFRESH))
        clock.advance(3)

        replay = refresh_with(app, old)

        assert replay.status_code == 401
        assert replay.json()["code"] == "refresh_in_progress"
        assert refresh_with(app, newest).status_code == 200

    def test_no_cookie_is_not_authenticated(self, app: FastAPI) -> None:
        response = refresh_with(app, None)

        assert response.status_code == 401
        assert response.json()["code"] == "not_authenticated"

    @pytest.mark.parametrize("junk", ["x", "x" * 5000, "%00", "日本語".encode().hex(), "a.b.c"])
    def test_junk_cookies_are_refused_cleanly(self, app: FastAPI, junk: str) -> None:
        response = refresh_with(app, junk)

        assert response.status_code == 401
        assert response.json()["code"] == "invalid_refresh_token"

    def test_an_access_token_in_the_cookie_slot_is_refused(
        self, app: FastAPI, member: User
    ) -> None:
        _, session = sign_in(app, EMAIL)

        assert refresh_with(app, session["access_token"]).status_code == 401

    def test_a_token_in_the_body_or_query_string_is_ignored(
        self, app: FastAPI, member: User
    ) -> None:
        device = TestClient(app)
        raw = cookie_value(login(device, EMAIL))
        fresh = TestClient(app)

        by_body = fresh.post(REFRESH, json={"refresh_token": raw})
        by_query = fresh.post(f"{REFRESH}?refresh_token={raw}")

        assert (by_body.status_code, by_query.status_code) == (401, 401)

    def test_a_disabled_user_cannot_refresh(self, app: FastAPI, member: User) -> None:
        device = TestClient(app)
        login(device, EMAIL)
        member.is_active = False

        assert device.post(REFRESH).status_code == 401

    def test_the_refresh_endpoint_is_rate_limited(self, app: FastAPI, clock: FakeClock) -> None:
        device = TestClient(app)

        statuses = [device.post(REFRESH).status_code for _ in range(31)]

        assert statuses[:30] == [401] * 30
        assert statuses[30] == 429

    def test_an_unreachable_database_is_a_503_and_the_session_survives(
        self, app: FastAPI, member: User, store: InMemoryAuthStore
    ) -> None:
        device = TestClient(app)
        login(device, EMAIL)
        store.fail_commit = True

        assert device.post(REFRESH).status_code == 503

        store.fail_commit = False
        assert device.post(REFRESH).status_code == 200


class TestLogout:
    def test_ends_the_session_and_clears_the_cookie(self, app: FastAPI, member: User) -> None:
        device = TestClient(app)
        login(device, EMAIL)

        response = device.post(LOGOUT)

        lowered = refresh_cookie_header(response).lower()
        assert response.status_code == 204
        assert "max-age=0" in lowered
        assert f"path={REFRESH_COOKIE_PATH}".lower() in lowered
        assert device.post(REFRESH).status_code == 401

    def test_needs_only_the_cookie_so_an_expired_access_token_can_still_log_out(
        self, app: FastAPI, member: User, clock: FakeClock
    ) -> None:
        device = TestClient(app)
        login(device, EMAIL)
        clock.advance(3600)

        assert device.post(LOGOUT).status_code == 204
        assert device.post(REFRESH).status_code == 401

    @pytest.mark.parametrize("cookie", [None, "garbage", "x" * 5000])
    def test_nothing_to_log_out_is_still_a_204_that_clears_the_cookie(
        self, app: FastAPI, cookie: str | None
    ) -> None:
        response = TestClient(app).post(LOGOUT, headers=with_cookie(cookie) if cookie else {})

        assert response.status_code == 204
        assert "max-age=0" in refresh_cookie_header(response).lower()

    def test_logging_out_twice_is_fine(self, app: FastAPI, member: User) -> None:
        device = TestClient(app)
        login(device, EMAIL)

        assert device.post(LOGOUT).status_code == 204
        assert device.post(LOGOUT).status_code == 204

    def test_other_devices_stay_signed_in(self, app: FastAPI, member: User) -> None:
        laptop, phone = TestClient(app), TestClient(app)
        login(laptop, EMAIL)
        login(phone, EMAIL)

        laptop.post(LOGOUT)

        assert phone.post(REFRESH).status_code == 200

    def test_an_access_token_keeps_working_until_it_expires_a_known_limit(
        self, app: FastAPI, member: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        device, session = sign_in(app, EMAIL)
        device.post(LOGOUT)

        response = device.get(ME, headers={"Authorization": f"Bearer {session['access_token']}"})

        assert response.status_code == 200


class TestMe:
    def test_returns_the_current_user_and_nothing_sensitive(
        self, client: TestClient, member: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        response = client.get(ME, headers=bearer(member))

        assert response.status_code == 200
        assert set(response.json()) == USER_KEYS
        assert response.json()["email"] == EMAIL
        assert "no-store" in response.headers["cache-control"]

    @pytest.mark.parametrize(
        "authorization",
        ["", "Bearer", "Bearer ", "Basic cHJpeWE6cGFzcw==", "Token abc.def.ghi", "Bearer a b"],
        ids=["empty", "no token", "blank token", "basic", "wrong scheme", "two parts"],
    )
    def test_a_missing_or_malformed_header_is_a_401_with_a_challenge(
        self, client: TestClient, authorization: str
    ) -> None:
        response = client.get(ME, headers={"Authorization": authorization})

        assert response.status_code == 401
        assert response.json()["code"] == "not_authenticated"
        assert response.headers["www-authenticate"] == "Bearer"

    def test_no_header_at_all_is_the_same(self, client: TestClient) -> None:
        response = client.get(ME)

        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"

    def test_the_scheme_is_case_insensitive(
        self, client: TestClient, member: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        token = bearer(member)["Authorization"].split(" ", 1)[1]

        assert client.get(ME, headers={"Authorization": f"bearer {token}"}).status_code == 200

    def test_two_authorization_headers_are_refused_not_guessed_at(
        self, client: TestClient, member: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        good = bearer(member)["Authorization"]
        headers = httpx.Headers([("authorization", good), ("authorization", "Bearer junk")])

        assert client.get(ME, headers=headers).status_code == 401

    def test_a_ten_kilobyte_token_is_refused_cleanly(self, client: TestClient) -> None:
        response = client.get(ME, headers={"Authorization": "Bearer " + "A" * 10_000})

        assert response.status_code == 401
        assert response.json()["code"] == "token_invalid"

    def test_a_token_in_the_query_string_or_a_cookie_is_ignored(
        self, client: TestClient, member: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        token = bearer(member)["Authorization"].split(" ", 1)[1]

        by_query = client.get(f"{ME}?access_token={token}")
        by_cookie = client.get(ME, headers={"Cookie": f"access_token={token}"})

        assert (by_query.status_code, by_cookie.status_code) == (401, 401)
        assert by_query.json()["code"] == "not_authenticated"

    def test_an_expired_token_says_so_distinctly(
        self,
        client: TestClient,
        member: User,
        bearer: Callable[[User], dict[str, str]],
        clock: FakeClock,
    ) -> None:
        headers = bearer(member)
        clock.advance(15 * 60)

        response = client.get(ME, headers=headers)

        assert response.status_code == 401
        assert response.json()["code"] == "token_expired"
        assert response.headers["www-authenticate"].startswith("Bearer")

    def test_a_tampered_token_is_invalid(
        self, client: TestClient, member: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        token = bearer(member)["Authorization"].split(" ", 1)[1]
        tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")

        response = client.get(ME, headers={"Authorization": f"Bearer {tampered}"})

        assert response.status_code == 401
        assert response.json()["code"] == "token_invalid"

    def test_a_token_signed_with_another_secret_is_invalid(
        self, client: TestClient, member: User, clock: FakeClock
    ) -> None:
        stranger = AccessTokenCodec(secret="Q" * 43, ttl_seconds=900)
        token = stranger.encode(member.id, UserRole.ADMIN, now=clock())

        response = client.get(ME, headers={"Authorization": f"Bearer {token}"})

        assert response.json()["code"] == "token_invalid"

    def test_a_deleted_or_disabled_user_is_signed_out_immediately(
        self,
        client: TestClient,
        store: InMemoryAuthStore,
        member: User,
        bearer: Callable[[User], dict[str, str]],
    ) -> None:
        headers = bearer(member)
        member.is_active = False
        disabled = client.get(ME, headers=headers)
        store.delete_user(member)
        deleted = client.get(ME, headers=headers)

        assert (disabled.status_code, deleted.status_code) == (401, 401)
        assert disabled.json()["code"] == "not_authenticated"

    def test_the_role_in_the_response_is_the_database_role_not_the_token_claim(
        self, client: TestClient, member: User, codec: AccessTokenCodec, clock: FakeClock
    ) -> None:
        token = codec.encode(member.id, UserRole.ADMIN, now=clock())

        response = client.get(ME, headers={"Authorization": f"Bearer {token}"})

        assert response.json()["role"] == "user"

    def test_a_token_from_before_a_password_change_is_refused(
        self,
        client: TestClient,
        member: User,
        bearer: Callable[[User], dict[str, str]],
        clock: FakeClock,
    ) -> None:
        headers = bearer(member)
        member.password_changed_at = clock() + timedelta(minutes=2)
        clock.advance(180)

        assert client.get(ME, headers=headers).status_code == 401

    def test_an_unreachable_database_is_a_503(
        self,
        client: TestClient,
        member: User,
        store: InMemoryAuthStore,
        bearer: Callable[[User], dict[str, str]],
    ) -> None:
        headers = bearer(member)
        store.unavailable = True

        assert client.get(ME, headers=headers).status_code == 503


class TestForcedPasswordChange:
    @pytest.fixture
    def flagged(self, store: InMemoryAuthStore) -> User:
        return store.add_user("new.student@vnsgu.ac.in", must_change_password=True)

    def test_me_still_works_so_the_app_can_show_the_prompt(
        self, client: TestClient, flagged: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        response = client.get(ME, headers=bearer(flagged))

        assert response.status_code == 200
        assert response.json()["must_change_password"] is True

    @pytest.mark.parametrize("path", [f"{API}/models", f"{API}/config", f"{API}/health/ready"])
    def test_everything_else_is_locked_until_the_password_is_changed(
        self,
        client: TestClient,
        flagged: User,
        bearer: Callable[[User], dict[str, str]],
        path: str,
    ) -> None:
        response = client.get(path, headers=bearer(flagged))

        assert response.status_code == 403
        assert response.json()["code"] == "password_change_required"

    def test_changing_the_password_lifts_the_lock(
        self, app: FastAPI, flagged: User, bearer: Callable[[User], dict[str, str]]
    ) -> None:
        device = TestClient(app)

        changed = device.post(
            CHANGE_PASSWORD,
            headers=bearer(flagged),
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )

        assert changed.status_code == 200
        fresh = {"Authorization": f"Bearer {changed.json()['access_token']}"}
        assert device.get(f"{API}/models", headers=fresh).status_code == 200


class TestChangePassword:
    def body(self, current: str = PASSWORD, new: str = NEW_PASSWORD) -> dict[str, str]:
        return {"current_password": current, "new_password": new}

    def test_swaps_the_password_and_keeps_this_device_signed_in(
        self, app: FastAPI, member: User
    ) -> None:
        device, session = sign_in(app, EMAIL)
        headers = {"Authorization": f"Bearer {session['access_token']}"}

        response = device.post(CHANGE_PASSWORD, headers=headers, json=self.body())

        assert response.status_code == 200
        assert cookie_value(response)
        assert response.json()["user"]["must_change_password"] is False
        assert login(TestClient(app), EMAIL, NEW_PASSWORD).status_code == 200
        assert login(TestClient(app), EMAIL, PASSWORD).status_code == 401

    def test_other_devices_are_signed_out(self, app: FastAPI, member: User) -> None:
        laptop, session = sign_in(app, EMAIL)
        phone, _ = sign_in(app, EMAIL)
        headers = {"Authorization": f"Bearer {session['access_token']}"}

        laptop.post(CHANGE_PASSWORD, headers=headers, json=self.body())

        assert phone.post(REFRESH).status_code == 401

    def test_the_old_access_token_stops_working(
        self, app: FastAPI, member: User, clock: FakeClock
    ) -> None:
        device, session = sign_in(app, EMAIL)
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        clock.advance(120)

        device.post(CHANGE_PASSWORD, headers=headers, json=self.body())

        assert device.get(ME, headers=headers).status_code == 401

    def test_a_wrong_current_password_is_a_400_and_leaves_the_user_signed_in(
        self, app: FastAPI, member: User
    ) -> None:
        device, session = sign_in(app, EMAIL)
        headers = {"Authorization": f"Bearer {session['access_token']}"}

        response = device.post(
            CHANGE_PASSWORD, headers=headers, json=self.body("not-the-password-1")
        )

        assert response.status_code == 400
        assert response.json()["code"] == "invalid_current_password"
        assert device.get(ME, headers=headers).status_code == 200

    def test_five_wrong_current_passwords_lock_the_account_for_login(
        self, app: FastAPI, member: User, clock: FakeClock
    ) -> None:
        _, session = sign_in(app, EMAIL)
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        thief = TestClient(app)
        for _ in range(5):
            thief.post(CHANGE_PASSWORD, headers=headers, json=self.body("not-the-password-1"))
            clock.advance(15)

        assert login(TestClient(app), EMAIL, PASSWORD).status_code == 401

    @pytest.mark.parametrize(
        "payload",
        [
            {"current_password": PASSWORD, "new_password": PASSWORD},
            {"current_password": PASSWORD, "new_password": "short-pw-1"},
            {"current_password": PASSWORD, "new_password": "y" * 129},
            {"current_password": PASSWORD},
            {"new_password": NEW_PASSWORD},
            {"current_password": PASSWORD, "new_password": NEW_PASSWORD, "role": "admin"},
        ],
        ids=["same", "too short", "too long", "no new", "no current", "extra field"],
    )
    def test_invalid_bodies_are_422_and_never_echo_the_passwords(
        self,
        client: TestClient,
        member: User,
        bearer: Callable[[User], dict[str, str]],
        payload: dict[str, str],
    ) -> None:
        response = client.post(CHANGE_PASSWORD, headers=bearer(member), json=payload)

        assert response.status_code == 422
        assert PASSWORD not in response.text
        assert NEW_PASSWORD not in response.text

    def test_it_needs_a_login(self, client: TestClient) -> None:
        assert client.post(CHANGE_PASSWORD, json=self.body()).status_code == 401


def test_the_login_route_is_not_protected_by_the_access_token_check(client: TestClient) -> None:
    assert (
        client.post(LOGIN, json={"email": "nobody@vnsgu.ac.in", "password": PASSWORD}).status_code
        == 401
    )


def test_cookie_header_shape_matches_what_the_helpers_expect(
    client: TestClient, member: User
) -> None:
    response = login(client, EMAIL)

    assert re.fullmatch(
        rf"{REFRESH_COOKIE_NAME}=[A-Za-z0-9_-]+", refresh_cookie_header(response).split(";")[0]
    )


class TestChangePasswordCharacterRules:
    def test_a_new_password_without_a_capital_is_refused_and_the_old_one_still_works(
        self, client: TestClient, member: User
    ) -> None:
        headers = login(client, member.email).json()["access_token"]
        response = client.post(
            CHANGE_PASSWORD,
            headers={"Authorization": f"Bearer {headers}"},
            json={"current_password": PASSWORD, "new_password": "copper-window-82-slowly!"},
        )

        assert response.status_code == 422
        assert "uppercase" in response.json()["field_errors"][0]["message"]
        assert login(client, member.email, PASSWORD).status_code == 200
