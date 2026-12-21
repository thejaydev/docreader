from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.db.models import User
from tests.api.helpers import (
    LOGIN,
    PASSWORD,
    cookie_value,
    login,
    refresh_cookie_header,
    without_trace,
)
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher

EMAIL = "priya.shah@vnsgu.ac.in"
WRONG = "Copper-Window-82-Slowly!"


class TestSuccessfulLogin:
    def test_returns_a_bearer_token_and_the_user_but_no_secrets(
        self, client: TestClient, member: User
    ) -> None:
        response = login(client, EMAIL)

        body = response.json()
        assert response.status_code == 200
        assert body["token_type"] == "bearer"
        assert body["expires_in"] == 900
        assert body["user"]["email"] == EMAIL
        assert set(body) == {"access_token", "token_type", "expires_in", "user"}
        assert "password_hash" not in response.text

    def test_the_refresh_token_travels_in_a_locked_down_cookie_not_the_body(
        self, client: TestClient, member: User
    ) -> None:
        response = login(client, EMAIL)

        cookie = refresh_cookie_header(response)
        raw = cookie_value(response)
        lowered = cookie.lower()
        assert raw
        assert raw not in response.text
        assert "httponly" in lowered
        assert f"path={REFRESH_COOKIE_PATH}".lower() in lowered
        assert "samesite=strict" in lowered
        assert f"max-age={7 * 24 * 3600}" in lowered
        assert "secure" not in lowered.replace("samesite", "")

    def test_the_cookie_is_marked_secure_when_configured(
        self, make_app: Callable[..., FastAPI], member: User
    ) -> None:
        client = TestClient(make_app(cookie_secure=True), base_url="https://testserver")

        response = login(client, EMAIL)

        assert "; secure" in refresh_cookie_header(response).lower()

    def test_token_responses_must_not_be_cached(self, client: TestClient, member: User) -> None:
        response = login(client, EMAIL)

        assert "no-store" in response.headers["cache-control"]

    def test_the_email_may_be_written_in_any_case(self, client: TestClient, member: User) -> None:
        assert login(client, "Priya.Shah@VNSGU.ac.in").status_code == 200

    def test_two_logins_give_two_independent_cookies(self, app: FastAPI, member: User) -> None:
        first = login(TestClient(app), EMAIL)
        second = login(TestClient(app), EMAIL)

        assert cookie_value(first) != cookie_value(second)


class TestFailuresLookIdentical:
    @pytest.fixture
    def failures(
        self, client: TestClient, store: InMemoryAuthStore, member: User, clock: FakeClock
    ) -> dict[str, Any]:
        store.add_user("disabled@vnsgu.ac.in", is_active=False)
        store.add_user(
            "locked@vnsgu.ac.in",
            failed_login_count=5,
            locked_until=clock() + timedelta(minutes=10),
        )
        return {
            "wrong password": login(client, EMAIL, WRONG),
            "unknown email": login(client, "nobody@vnsgu.ac.in", PASSWORD),
            "disabled account": login(client, "disabled@vnsgu.ac.in", PASSWORD),
            "locked account": login(client, "locked@vnsgu.ac.in", PASSWORD),
        }

    def test_every_failure_is_a_401_with_the_same_code_and_message(
        self, failures: dict[str, Any]
    ) -> None:
        bodies = {name: without_trace(r) for name, r in failures.items()}

        assert {r.status_code for r in failures.values()} == {401}
        assert {str(sorted(b.items())) for b in bodies.values()} == {
            str(sorted(bodies["wrong password"].items()))
        }
        assert bodies["wrong password"]["code"] == "invalid_credentials"

    def test_no_failure_sets_a_cookie_or_a_token(self, failures: dict[str, Any]) -> None:
        for response in failures.values():
            assert "set-cookie" not in response.headers
            assert "access_token" not in response.text


class TestRequestValidation:
    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"email": EMAIL},
            {"password": PASSWORD},
            {"email": EMAIL, "password": PASSWORD, "role": "admin"},
            {"email": EMAIL, "password": ""},
            {"email": "priya.shah@@vnsgu", "password": PASSWORD},
            {"email": 123, "password": PASSWORD},
            {"email": EMAIL, "password": ["a", "b"]},
        ],
        ids=[
            "empty",
            "no password",
            "no email",
            "extra role field",
            "empty password",
            "malformed email",
            "email not text",
            "password not text",
        ],
    )
    def test_bad_bodies_are_422_in_the_standard_shape(
        self, client: TestClient, member: User, payload: dict[str, Any]
    ) -> None:
        response = client.post(LOGIN, json=payload)

        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"
        assert PASSWORD not in response.text

    def test_a_password_over_128_characters_is_refused_before_any_hashing(
        self, client: TestClient, member: User, hasher: SpyPasswordHasher
    ) -> None:
        response = client.post(LOGIN, json={"email": EMAIL, "password": "x" * 129})

        assert response.status_code == 422
        assert (hasher.verify_calls, hasher.missing_account_calls) == (0, 0)

    @pytest.mark.parametrize(
        ("content", "content_type"),
        [("not json at all", "application/json"), ("email=a&password=b", "text/plain")],
    )
    def test_a_body_that_is_not_json_is_a_client_error_not_a_crash(
        self, client: TestClient, content: str, content_type: str
    ) -> None:
        response = client.post(LOGIN, content=content, headers={"content-type": content_type})

        assert response.status_code in {415, 422}

    def test_a_nul_byte_in_the_password_is_a_plain_failed_login(
        self, client: TestClient, member: User
    ) -> None:
        response = client.post(LOGIN, json={"email": EMAIL, "password": "harbour\x00-lantern-47"})

        assert response.status_code == 401

    def test_a_nul_byte_in_the_email_is_a_validation_error(
        self, client: TestClient, member: User
    ) -> None:
        response = client.post(LOGIN, json={"email": "priya\x00@vnsgu.ac.in", "password": PASSWORD})

        assert response.status_code == 422

    @pytest.mark.parametrize(
        "email", ["' OR '1'='1", "priya.shah@vnsgu.ac.in'; DROP TABLE users;--", '" OR 1=1 --']
    )
    def test_injection_strings_are_rejected_and_the_data_is_untouched(
        self, client: TestClient, member: User, store: InMemoryAuthStore, email: str
    ) -> None:
        response = client.post(LOGIN, json={"email": email, "password": PASSWORD})

        assert response.status_code == 422
        assert len(store.users) == 1


class TestRateLimiting:
    def test_the_sixth_attempt_in_a_minute_is_refused_even_with_the_right_password(
        self, client: TestClient, member: User
    ) -> None:
        for _ in range(5):
            login(client, EMAIL, WRONG)

        response = login(client, EMAIL, PASSWORD)

        assert response.status_code == 429
        assert response.json()["code"] == "rate_limited"
        assert 1 <= int(response.headers["retry-after"]) <= 60
        assert "set-cookie" not in response.headers

    def test_the_limit_lifts_after_the_window(
        self, client: TestClient, member: User, clock: FakeClock, store: InMemoryAuthStore
    ) -> None:
        for _ in range(5):
            login(client, "nobody@vnsgu.ac.in", WRONG)
        assert login(client, "nobody@vnsgu.ac.in", WRONG).status_code == 429

        clock.advance(61)

        assert login(client, "nobody@vnsgu.ac.in", WRONG).status_code == 401

    def test_attempts_against_one_account_from_many_addresses_are_still_limited(
        self, make_app: Callable[..., FastAPI], member: User
    ) -> None:
        client = TestClient(make_app(trust_proxy_headers=True))
        for number in range(5):
            client.post(
                LOGIN,
                json={"email": EMAIL, "password": WRONG},
                headers={"X-Forwarded-For": f"198.51.100.{number + 1}"},
            )

        response = client.post(
            LOGIN,
            json={"email": EMAIL, "password": WRONG},
            headers={"X-Forwarded-For": "198.51.100.99"},
        )

        assert response.status_code == 429

    def test_a_spoofed_forwarding_header_buys_nothing_unless_a_proxy_is_trusted(
        self, client: TestClient, member: User
    ) -> None:
        for number in range(5):
            client.post(
                LOGIN,
                json={"email": f"student{number}@vnsgu.ac.in", "password": WRONG},
                headers={"X-Forwarded-For": f"198.51.100.{number + 1}"},
            )

        response = client.post(
            LOGIN,
            json={"email": "student9@vnsgu.ac.in", "password": WRONG},
            headers={"X-Forwarded-For": "198.51.100.99"},
        )

        assert response.status_code == 429


class TestInfrastructureFailure:
    def test_an_unreachable_database_is_a_503_without_internals(
        self, client: TestClient, member: User, store: InMemoryAuthStore
    ) -> None:
        store.unavailable = True

        response = login(client, EMAIL)

        body = response.json()
        assert response.status_code == 503
        assert body["code"] == "service_unavailable"
        assert "postgres" not in response.text.lower()
        assert "Traceback" not in response.text

    def test_a_failed_save_after_a_correct_password_issues_no_cookie(
        self, client: TestClient, member: User, store: InMemoryAuthStore
    ) -> None:
        store.fail_commit = True

        response = login(client, EMAIL)

        assert response.status_code == 503
        assert "set-cookie" not in response.headers
        assert store.tokens == {}


def test_the_cookie_name_constant_is_what_the_server_sets(client: TestClient, member: User) -> None:
    assert refresh_cookie_header(login(client, EMAIL)).startswith(f"{REFRESH_COOKIE_NAME}=")
