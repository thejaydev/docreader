import re
from typing import Any

import httpx2 as httpx  # Starlette's TestClient is built on httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import REFRESH_COOKIE_NAME

API = "/api/v1"
LOGIN = f"{API}/auth/login"
REFRESH = f"{API}/auth/refresh"
LOGOUT = f"{API}/auth/logout"
ME = f"{API}/auth/me"
CHANGE_PASSWORD = f"{API}/auth/change-password"
USERS = f"{API}/users"

PASSWORD = "Harbour-Lantern-47-Quiet!"
NEW_PASSWORD = "Copper-Window-82-Slowly!"

ADMIN_USER_KEYS = {
    "id",
    "email",
    "role",
    "is_active",
    "must_change_password",
    "created_at",
    "last_login_at",
    "failed_login_count",
    "locked_until",
    "password_changed_at",
}
USER_KEYS = {
    "id",
    "email",
    "role",
    "is_active",
    "must_change_password",
    "created_at",
    "last_login_at",
}


def cookie_value(response: httpx.Response) -> str | None:
    """The refresh token set by a response, or None if it set no refresh cookie."""
    for header in response.headers.get_list("set-cookie"):
        match = re.match(rf"{REFRESH_COOKIE_NAME}=([^;]*)", header)
        if match:
            return match.group(1)
    return None


def refresh_cookie_header(response: httpx.Response) -> str:
    (header,) = [
        h for h in response.headers.get_list("set-cookie") if h.startswith(REFRESH_COOKIE_NAME)
    ]
    return header


def login(client: TestClient, email: str, password: str = PASSWORD) -> httpx.Response:
    return client.post(LOGIN, json={"email": email, "password": password})


def sign_in(
    app: FastAPI, email: str, password: str = PASSWORD
) -> tuple[TestClient, dict[str, Any]]:
    """A fresh client (its own cookie jar, like another device) that has logged in."""
    device = TestClient(app)
    response = login(device, email, password)
    assert response.status_code == 200, response.text
    return device, response.json()


def with_cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"{REFRESH_COOKIE_NAME}={token}"}


def without_trace(response: httpx.Response) -> dict[str, Any]:
    """The error body minus the per-request trace id, for comparing two failures."""
    return {k: v for k, v in response.json().items() if k != "trace_id"}
