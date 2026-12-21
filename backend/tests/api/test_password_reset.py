from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import REFRESH_COOKIE_NAME
from tests.api.helpers import API, ME, cookie_value, login
from tests.fakes.auth import FakeClock, InMemoryAuthStore
from tests.fakes.email import RecordingEmailSender

FORGOT = f"{API}/auth/forgot-password"
RESET = f"{API}/auth/reset-password"
EMAIL = "priya.shah@vnsgu.ac.in"
OLD = "Harbour-Lantern-47-Quiet!"
NEW = "Copper-Window-82-Slowly!"

MAIL_ON = {
    "smtp_host": "smtp.vnsgu.example",
    "smtp_from_address": "no-reply@vnsgu.example",
    "public_app_url": "http://localhost:5173",
}


@pytest.fixture
def mail_client(make_app: Callable[..., FastAPI], emails: RecordingEmailSender) -> TestClient:
    return TestClient(make_app(email_sender=emails, **MAIL_ON))


class TestForgotPassword:
    def test_emails_a_reset_link_to_an_existing_account(
        self, mail_client: TestClient, store: InMemoryAuthStore, emails: RecordingEmailSender
    ) -> None:
        store.add_user(EMAIL)

        response = mail_client.post(FORGOT, json={"email": EMAIL})

        assert response.status_code == 202
        assert response.content == b""
        [email] = emails.sent
        assert email.to == EMAIL
        assert "http://localhost:5173/reset-password#token=" in email.body

    def test_answers_an_unknown_address_exactly_like_a_known_one_and_sends_nothing(
        self, mail_client: TestClient, store: InMemoryAuthStore, emails: RecordingEmailSender
    ) -> None:
        store.add_user(EMAIL)
        known = mail_client.post(FORGOT, json={"email": EMAIL})
        emails.sent.clear()

        unknown = mail_client.post(FORGOT, json={"email": "nobody@vnsgu.ac.in"})

        assert (unknown.status_code, unknown.content) == (known.status_code, known.content)
        assert emails.sent == []

    def test_sends_nothing_to_a_disabled_account_but_answers_the_same(
        self, mail_client: TestClient, store: InMemoryAuthStore, emails: RecordingEmailSender
    ) -> None:
        store.add_user(EMAIL, is_active=False)

        response = mail_client.post(FORGOT, json={"email": EMAIL})

        assert response.status_code == 202
        assert emails.sent == []

    def test_answers_the_same_even_when_the_mail_server_fails(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)
        client = TestClient(make_app(email_sender=RecordingEmailSender(fail=True), **MAIL_ON))

        response = client.post(FORGOT, json={"email": EMAIL})

        assert response.status_code == 202

    def test_is_unavailable_when_email_is_not_configured(
        self, client: TestClient, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)

        response = client.post(FORGOT, json={"email": EMAIL})

        assert response.status_code == 503
        assert response.json()["code"] == "password_reset_unavailable"

    def test_rejects_an_invalid_address(self, mail_client: TestClient) -> None:
        assert mail_client.post(FORGOT, json={"email": "nope"}).status_code == 422

    def test_slows_down_repeated_requests_for_one_address(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        store.add_user(EMAIL)
        client = TestClient(
            make_app(
                email_sender=RecordingEmailSender(),
                forgot_password_rate_limit_per_minute=2,
                **MAIL_ON,
            )
        )
        assert client.post(FORGOT, json={"email": EMAIL}).status_code == 202
        assert client.post(FORGOT, json={"email": EMAIL}).status_code == 202

        response = client.post(FORGOT, json={"email": EMAIL})

        assert response.status_code == 429
        assert int(response.headers["retry-after"]) >= 1


def request_token(client: TestClient, emails: RecordingEmailSender) -> str:
    assert client.post(FORGOT, json={"email": EMAIL}).status_code == 202
    return emails.token_in_last_email()


class TestResetPassword:
    def test_sets_the_new_password_so_only_it_works_afterwards(
        self, mail_client: TestClient, store: InMemoryAuthStore, emails: RecordingEmailSender
    ) -> None:
        store.add_user(EMAIL, OLD)
        token = request_token(mail_client, emails)

        response = mail_client.post(RESET, json={"token": token, "new_password": NEW})

        assert response.status_code == 204
        assert response.headers["cache-control"] == "no-store"
        assert login(mail_client, EMAIL, NEW).status_code == 200
        assert login(mail_client, EMAIL, OLD).status_code == 401

    def test_signs_out_every_device(
        self,
        mail_client: TestClient,
        store: InMemoryAuthStore,
        emails: RecordingEmailSender,
        clock: FakeClock,
    ) -> None:
        store.add_user(EMAIL, OLD)
        first = login(mail_client, EMAIL, OLD)
        old_cookie = cookie_value(first)
        old_access = first.json()["access_token"]
        clock.advance(120)
        token = request_token(mail_client, emails)

        mail_client.post(RESET, json={"token": token, "new_password": NEW})

        refreshed = mail_client.post(
            f"{API}/auth/refresh", headers={"Cookie": f"{REFRESH_COOKIE_NAME}={old_cookie}"}
        )
        assert refreshed.status_code == 401
        assert (
            mail_client.get(ME, headers={"Authorization": f"Bearer {old_access}"}).status_code
            == 401
        )

    def test_a_link_works_only_once(
        self, mail_client: TestClient, store: InMemoryAuthStore, emails: RecordingEmailSender
    ) -> None:
        store.add_user(EMAIL, OLD)
        token = request_token(mail_client, emails)
        mail_client.post(RESET, json={"token": token, "new_password": NEW})

        again = mail_client.post(
            RESET, json={"token": token, "new_password": "Another-Long-Password-17!"}
        )

        assert again.status_code == 400
        assert again.json()["code"] == "invalid_reset_token"
        assert login(mail_client, EMAIL, NEW).status_code == 200

    def test_a_link_expires_after_thirty_minutes(
        self,
        mail_client: TestClient,
        store: InMemoryAuthStore,
        emails: RecordingEmailSender,
        clock: FakeClock,
    ) -> None:
        store.add_user(EMAIL, OLD)
        token = request_token(mail_client, emails)
        clock.advance(31 * 60)

        response = mail_client.post(RESET, json={"token": token, "new_password": NEW})

        assert response.status_code == 400
        assert response.json()["code"] == "invalid_reset_token"
        assert login(mail_client, EMAIL, OLD).status_code == 200

    def test_a_made_up_token_is_refused_with_the_same_answer(
        self, mail_client: TestClient, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL, OLD)

        response = mail_client.post(RESET, json={"token": "a" * 43, "new_password": NEW})

        assert response.status_code == 400
        assert response.json()["code"] == "invalid_reset_token"

    @pytest.mark.parametrize(
        "token", ["short", "has spaces " * 4, "../../etc/passwd" * 2, "é" * 30]
    )
    def test_a_token_that_is_not_url_safe_text_is_rejected_before_any_lookup(
        self, mail_client: TestClient, token: str
    ) -> None:
        response = mail_client.post(RESET, json={"token": token, "new_password": NEW})

        assert response.status_code == 422

    def test_the_new_password_must_follow_the_same_rules(
        self, mail_client: TestClient, store: InMemoryAuthStore, emails: RecordingEmailSender
    ) -> None:
        store.add_user(EMAIL, OLD)
        token = request_token(mail_client, emails)

        response = mail_client.post(RESET, json={"token": token, "new_password": "short"})

        assert response.status_code == 422
        assert (
            mail_client.post(RESET, json={"token": token, "new_password": NEW}).status_code == 204
        )

    def test_works_without_email_being_configured_for_a_link_already_issued(
        self, client: TestClient
    ) -> None:
        response = client.post(RESET, json={"token": "b" * 43, "new_password": NEW})

        assert response.status_code == 400

    def test_slows_down_a_caller_who_guesses_tokens(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore
    ) -> None:
        client = TestClient(
            make_app(
                email_sender=RecordingEmailSender(),
                reset_password_rate_limit_per_minute=3,
                **MAIL_ON,
            )
        )
        for _ in range(3):
            assert (
                client.post(RESET, json={"token": "c" * 43, "new_password": NEW}).status_code == 400
            )

        response = client.post(RESET, json={"token": "c" * 43, "new_password": NEW})

        assert response.status_code == 429


class TestWhenTheMailServerIsDown:
    def test_forgot_password_says_so_plainly_for_known_and_unknown_addresses_alike(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)
        client = TestClient(
            make_app(email_sender=RecordingEmailSender(unreachable=True), **MAIL_ON)
        )

        known = client.post(FORGOT, json={"email": EMAIL})
        unknown = client.post(FORGOT, json={"email": "nobody@vnsgu.ac.in"})

        assert known.status_code == unknown.status_code == 503
        assert known.json()["code"] == unknown.json()["code"] == "email_delivery_failed"
        assert store.reset_tokens == {}
