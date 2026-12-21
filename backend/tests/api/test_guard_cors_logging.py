import logging
import re
import uuid
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import AuthEventType
from app.db.models import User
from tests.api.helpers import (
    API,
    CHANGE_PASSWORD,
    LOGIN,
    LOGOUT,
    NEW_PASSWORD,
    PASSWORD,
    REFRESH,
    USERS,
    cookie_value,
    login,
)
from tests.fakes.auth import FakeClock, InMemoryAuthStore

Bearer = Callable[[User], dict[str, str]]
ORIGIN = "http://localhost:5173"

PUBLIC_ROUTES = {
    ("GET", f"{API}/health/live"),
    ("POST", f"{API}/auth/login"),
    ("POST", f"{API}/auth/refresh"),
    ("POST", f"{API}/auth/logout"),
    ("GET", f"{API}/auth/options"),
    ("POST", f"{API}/auth/register"),
    ("POST", f"{API}/auth/register/resend"),
    ("POST", f"{API}/auth/register/verify"),
    ("POST", f"{API}/auth/forgot-password"),
    ("POST", f"{API}/auth/reset-password"),
}


def api_routes(app: FastAPI) -> set[tuple[str, str]]:
    """Every (method, path) under /api/v1, read from the OpenAPI schema FastAPI builds."""
    return {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith(API)
        for method in operations
    }


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


class TestEveryRouteIsGuarded:
    def test_each_route_not_on_the_public_list_demands_a_login(
        self, app: FastAPI, client: TestClient
    ) -> None:
        routes = api_routes(app)

        assert routes >= PUBLIC_ROUTES
        unguarded = {
            (method, path)
            for method, path in routes - PUBLIC_ROUTES
            if client.request(method, concrete(path)).status_code != 401
        }
        assert unguarded == set()

    def test_the_status_pages_that_leak_internals_need_a_login_but_not_the_admin_role(
        self, client: TestClient, member: User, bearer: Bearer
    ) -> None:
        for path in ("models", "config", "health/ready"):
            anonymous = client.get(f"{API}/{path}")
            signed_in = client.get(f"{API}/{path}", headers=bearer(member))

            assert anonymous.status_code == 401
            assert signed_in.status_code in {200, 503}

    def test_the_liveness_probe_stays_public(self, client: TestClient) -> None:
        assert client.get(f"{API}/health/live").json() == {"status": "ok"}

    def test_unknown_routes_keep_the_standard_404_shape(self, client: TestClient) -> None:
        response = client.get(f"{API}/nothing-here")

        assert response.status_code == 404
        assert response.json()["code"] == "not_found"


class TestErrorShapes:
    def test_401_has_the_standard_body_a_matching_trace_id_and_a_challenge(
        self, client: TestClient
    ) -> None:
        response = client.get(f"{API}/models")

        body = response.json()
        assert set(body) == {"code", "message", "trace_id"}
        assert body["trace_id"] == response.headers["x-trace-id"]
        assert response.headers["www-authenticate"] == "Bearer"

    def test_403_has_the_standard_body_and_no_challenge(
        self, client: TestClient, member: User, bearer: Bearer
    ) -> None:
        response = client.get(USERS, headers=bearer(member))

        body = response.json()
        assert response.status_code == 403
        assert set(body) == {"code", "message", "trace_id"}
        assert body["trace_id"] == response.headers["x-trace-id"]
        assert "www-authenticate" not in response.headers

    def test_429_has_the_standard_body_and_a_retry_after_header(self, client: TestClient) -> None:
        for _ in range(5):
            client.post(LOGIN, json={"email": "nobody@vnsgu.ac.in", "password": PASSWORD})

        response = client.post(LOGIN, json={"email": "nobody@vnsgu.ac.in", "password": PASSWORD})

        body = response.json()
        assert response.status_code == 429
        assert set(body) == {"code", "message", "trace_id"}
        assert body["trace_id"] == response.headers["x-trace-id"]
        assert int(response.headers["retry-after"]) >= 1

    def test_a_caller_supplied_trace_id_is_carried_into_the_error(self, client: TestClient) -> None:
        trace = "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"

        response = client.get(f"{API}/models", headers={"x-trace-id": trace})

        assert response.json()["trace_id"] == trace


class TestCors:
    def test_an_allowed_origin_is_echoed_back_with_credentials(self, client: TestClient) -> None:
        response = client.get(f"{API}/health/live", headers={"Origin": ORIGIN})

        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert response.headers["access-control-allow-credentials"] == "true"
        assert "origin" in response.headers["vary"].lower()

    @pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://localhost:5174"])
    def test_any_other_origin_gets_no_permission(self, client: TestClient, origin: str) -> None:
        response = client.get(f"{API}/health/live", headers={"Origin": origin})

        assert "access-control-allow-origin" not in response.headers

    def test_the_wildcard_is_never_sent(self, client: TestClient) -> None:
        response = client.get(f"{API}/health/live", headers={"Origin": ORIGIN})

        assert response.headers["access-control-allow-origin"] != "*"

    def test_a_preflight_needs_no_login_and_allows_the_auth_headers(
        self, client: TestClient
    ) -> None:
        response = client.options(
            LOGIN,
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )

        allowed_headers = response.headers["access-control-allow-headers"].lower()
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert "post" in response.headers["access-control-allow-methods"].lower()
        assert "authorization" in allowed_headers
        assert "content-type" in allowed_headers

    def test_a_preflight_from_another_origin_is_refused(self, client: TestClient) -> None:
        response = client.options(
            LOGIN,
            headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
        )

        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers

    def test_error_responses_carry_the_cors_headers_so_the_browser_can_read_them(
        self, client: TestClient
    ) -> None:
        response = client.get(f"{API}/models", headers={"Origin": ORIGIN})

        assert response.status_code == 401
        assert response.headers["access-control-allow-origin"] == ORIGIN

    def test_the_trace_id_header_is_readable_by_the_browser(self, client: TestClient) -> None:
        response = client.get(f"{API}/health/live", headers={"Origin": ORIGIN})

        assert "x-trace-id" in response.headers["access-control-expose-headers"].lower()


class TestNoSecretsInLogs:
    SECRETS = (
        PASSWORD,
        NEW_PASSWORD,
        "wrong-password-attempt-9",
        "priya.shah@vnsgu.ac.in",
        "arjun.mehta@vnsgu.ac.in",
        "nobody@vnsgu.ac.in",
    )

    def run_every_flow(self, app: FastAPI, admin: User, member: User, bearer: Bearer) -> list[str]:
        device = TestClient(app)
        collected: list[str] = []
        login(device, "nobody@vnsgu.ac.in", "wrong-password-attempt-9")
        login(device, member.email, "wrong-password-attempt-9")
        good = login(device, member.email)
        collected += [cookie_value(good) or "", good.json()["access_token"]]
        refreshed = device.post(REFRESH)
        collected += [cookie_value(refreshed) or "", refreshed.json()["access_token"]]
        device.post(
            CHANGE_PASSWORD,
            headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"},
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )
        device.post(LOGOUT)
        created = device.post(
            USERS,
            headers=bearer(admin),
            json={"email": "arjun.mehta@vnsgu.ac.in", "password": PASSWORD},
        )
        device.post(
            f"{USERS}/{created.json()['id']}/reset-password",
            headers=bearer(admin),
            json={"new_password": NEW_PASSWORD},
        )
        return [c for c in collected if c]

    def test_no_log_line_contains_a_password_a_token_or_an_email_address(
        self,
        app: FastAPI,
        admin: User,
        member: User,
        bearer: Bearer,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.DEBUG)

        tokens = self.run_every_flow(app, admin, member, bearer)

        everything = "\n".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
        assert caplog.records
        for secret in (*self.SECRETS, *tokens):
            assert secret not in everything

    def test_audit_rows_carry_the_request_trace_id_and_client_address(
        self, client: TestClient, member: User, store: InMemoryAuthStore
    ) -> None:
        response = login(client, member.email)

        (event,) = store.events_of(AuthEventType.LOGIN_SUCCEEDED)
        assert event.trace_id == response.headers["x-trace-id"]
        assert event.ip_address == "testclient"

    def test_a_failed_login_is_audited_with_the_trace_id_of_that_request(
        self, client: TestClient, member: User, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        response = login(client, member.email, "wrong-password-attempt-9")

        (event,) = store.events_of(AuthEventType.LOGIN_FAILED)
        assert event.trace_id == response.headers["x-trace-id"]
