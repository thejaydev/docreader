from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.constants.auth import AuthEventType
from tests.api.helpers import API, ME, USER_KEYS, cookie_value, login
from tests.fakes.auth import FakeClock, InMemoryAuthStore
from tests.fakes.email import RecordingEmailSender, code_in_last_email

REGISTER = f"{API}/auth/register"
RESEND = f"{API}/auth/register/resend"
VERIFY = f"{API}/auth/register/verify"
OPTIONS = f"{API}/auth/options"
EMAIL = "kavita.joshi@vnsgu.ac.in"
PASSWORD = "River-Bank-Lantern-42!"

MAIL_ON = {
    "smtp_host": "smtp.vnsgu.example",
    "smtp_from_address": "no-reply@vnsgu.example",
    "public_app_url": "http://localhost:5173",
}


def body(**overrides: object) -> dict[str, object]:
    return {"email": EMAIL, "password": PASSWORD, **overrides}


@pytest.fixture
def open_client(make_app: Callable[..., FastAPI], emails: RecordingEmailSender) -> TestClient:
    return TestClient(make_app(email_sender=emails, allow_registration=True, **MAIL_ON))


def verify_body(emails: RecordingEmailSender, **overrides: object) -> dict[str, object]:
    return {"email": EMAIL, "code": code_in_last_email(emails), **overrides}


class TestOptions:
    def test_says_what_is_switched_on(
        self, client: TestClient, make_app: Callable[..., FastAPI]
    ) -> None:
        assert client.get(OPTIONS).json() == {
            "registration_enabled": False,
            "password_reset_enabled": False,
        }
        full = TestClient(make_app(allow_registration=True, **MAIL_ON))

        assert full.get(OPTIONS).json() == {
            "registration_enabled": True,
            "password_reset_enabled": True,
        }

    def test_sign_up_is_not_offered_without_email_even_when_the_switch_is_on(
        self, make_app: Callable[..., FastAPI]
    ) -> None:
        client = TestClient(make_app(allow_registration=True))

        assert client.get(OPTIONS).json()["registration_enabled"] is False


class TestStartingSignUp:
    def test_emails_a_six_digit_code_and_creates_no_account(
        self, open_client: TestClient, emails: RecordingEmailSender, store: InMemoryAuthStore
    ) -> None:
        response = open_client.post(REGISTER, json=body())

        assert response.status_code == 202
        assert response.json() == {"expires_in_seconds": 600, "resend_after_seconds": 60}
        [email] = emails.sent
        assert email.to == EMAIL
        assert len(code_in_last_email(emails)) == 6
        assert store.users == {}
        assert login(open_client, EMAIL, PASSWORD).status_code == 401

    def test_answers_an_address_that_already_has_an_account_exactly_like_a_new_one(
        self, open_client: TestClient, emails: RecordingEmailSender, store: InMemoryAuthStore
    ) -> None:
        fresh = open_client.post(REGISTER, json=body(email="someone.new@vnsgu.ac.in"))
        emails.sent.clear()
        store.add_user(EMAIL)

        existing = open_client.post(REGISTER, json=body())

        assert (existing.status_code, existing.json()) == (fresh.status_code, fresh.json())
        assert emails.sent == []

    def test_still_answers_the_same_when_the_mail_server_fails(
        self, make_app: Callable[..., FastAPI]
    ) -> None:
        client = TestClient(
            make_app(
                email_sender=RecordingEmailSender(fail=True), allow_registration=True, **MAIL_ON
            )
        )

        assert client.post(REGISTER, json=body()).status_code == 202

    def test_cannot_be_used_to_become_an_administrator_or_skip_flags(
        self, open_client: TestClient, store: InMemoryAuthStore
    ) -> None:
        for extra in ({"role": "admin"}, {"is_active": False}, {"must_change_password": True}):
            assert open_client.post(REGISTER, json=body(**extra)).status_code == 422

        assert store.pending == {}

    def test_rejects_a_weak_password_and_an_invalid_email(self, open_client: TestClient) -> None:
        assert open_client.post(REGISTER, json=body(password="short")).status_code == 422
        assert open_client.post(REGISTER, json=body(email="nope")).status_code == 422

    def test_is_refused_when_registration_is_switched_off(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore
    ) -> None:
        client = TestClient(make_app(allow_registration=False, **MAIL_ON))
        response = client.post(REGISTER, json=body())

        assert response.status_code == 403
        assert response.json()["code"] == "registration_disabled"
        assert store.pending == {}

    def test_is_unavailable_without_email(self, make_app: Callable[..., FastAPI]) -> None:
        client = TestClient(make_app(allow_registration=True))

        response = client.post(REGISTER, json=body())

        assert response.status_code == 503
        assert response.json()["code"] == "email_unavailable"

    def test_slows_down_repeated_requests_from_one_address_and_for_one_email(
        self, make_app: Callable[..., FastAPI], clock: FakeClock
    ) -> None:
        client = TestClient(
            make_app(
                email_sender=RecordingEmailSender(),
                allow_registration=True,
                register_rate_limit_per_minute=2,
                **MAIL_ON,
            )
        )
        for index in range(2):
            assert (
                client.post(REGISTER, json=body(email=f"user{index}@vnsgu.ac.in")).status_code
                == 202
            )

        response = client.post(REGISTER, json=body(email="user9@vnsgu.ac.in"))

        assert response.status_code == 429
        assert int(response.headers["retry-after"]) >= 1
        clock.advance(61)
        assert client.post(REGISTER, json=body(email="user9@vnsgu.ac.in")).status_code == 202


class TestResendingTheCode:
    def test_sends_a_new_code_after_the_wait_and_not_before(
        self, open_client: TestClient, emails: RecordingEmailSender, clock: FakeClock
    ) -> None:
        open_client.post(REGISTER, json=body())
        assert open_client.post(RESEND, json={"email": EMAIL}).status_code == 202
        assert len(emails.sent) == 1
        clock.advance(61)

        response = open_client.post(RESEND, json={"email": EMAIL})

        assert response.status_code == 202
        assert len(emails.sent) == 2

    def test_answers_an_unknown_address_the_same_and_sends_nothing(
        self, open_client: TestClient, emails: RecordingEmailSender
    ) -> None:
        known = open_client.post(REGISTER, json=body())
        emails.sent.clear()

        unknown = open_client.post(RESEND, json={"email": "nobody@vnsgu.ac.in"})

        assert (unknown.status_code, unknown.json()) == (known.status_code, known.json())
        assert emails.sent == []


class TestVerifying:
    def test_the_emailed_code_creates_the_account_and_signs_it_in(
        self, open_client: TestClient, emails: RecordingEmailSender, store: InMemoryAuthStore
    ) -> None:
        open_client.post(REGISTER, json=body())

        response = open_client.post(VERIFY, json=verify_body(emails))

        assert response.status_code == 201
        payload = response.json()
        assert payload["user"]["email"] == EMAIL
        assert payload["user"]["role"] == "user"
        assert set(payload["user"]) == USER_KEYS
        assert cookie_value(response)
        me = open_client.get(ME, headers={"Authorization": f"Bearer {payload['access_token']}"})
        assert me.json()["email"] == EMAIL
        assert len(store.events_of(AuthEventType.USER_REGISTERED.value)) == 1

    def test_the_new_user_signs_in_later_with_the_chosen_password(
        self, open_client: TestClient, emails: RecordingEmailSender
    ) -> None:
        open_client.post(REGISTER, json=body())
        open_client.post(VERIFY, json=verify_body(emails))

        assert login(open_client, EMAIL, PASSWORD).status_code == 200

    def test_a_wrong_code_is_refused_with_a_plain_message(
        self, open_client: TestClient, emails: RecordingEmailSender, store: InMemoryAuthStore
    ) -> None:
        open_client.post(REGISTER, json=body())
        right = code_in_last_email(emails)
        wrong = "000000" if right != "000000" else "111111"

        response = open_client.post(VERIFY, json={"email": EMAIL, "code": wrong})

        assert response.status_code == 400
        assert response.json()["code"] == "invalid_verification_code"
        assert store.users == {}

    def test_five_wrong_codes_cancel_the_sign_up(
        self, open_client: TestClient, emails: RecordingEmailSender, store: InMemoryAuthStore
    ) -> None:
        open_client.post(REGISTER, json=body())
        right = code_in_last_email(emails)
        wrong = "000000" if right != "000000" else "111111"
        for _ in range(5):
            open_client.post(VERIFY, json={"email": EMAIL, "code": wrong})

        response = open_client.post(VERIFY, json={"email": EMAIL, "code": right})

        assert response.status_code == 400
        assert store.users == {}

    def test_a_code_expires_after_ten_minutes(
        self,
        open_client: TestClient,
        emails: RecordingEmailSender,
        clock: FakeClock,
        store: InMemoryAuthStore,
    ) -> None:
        open_client.post(REGISTER, json=body())
        code = code_in_last_email(emails)
        clock.advance(10 * 60)

        response = open_client.post(VERIFY, json={"email": EMAIL, "code": code})

        assert response.status_code == 400
        assert store.users == {}

    def test_a_code_works_only_once(
        self, open_client: TestClient, emails: RecordingEmailSender
    ) -> None:
        open_client.post(REGISTER, json=body())
        payload = verify_body(emails)
        assert open_client.post(VERIFY, json=payload).status_code == 201

        assert open_client.post(VERIFY, json=payload).status_code == 400

    @pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "12 456", "١٢٣٤٥٦", ""])
    def test_a_code_that_is_not_six_digits_is_rejected_before_any_lookup(
        self, open_client: TestClient, code: str
    ) -> None:
        response = open_client.post(VERIFY, json={"email": EMAIL, "code": code})

        assert response.status_code == 422

    def test_slows_down_a_caller_who_guesses_codes(self, make_app: Callable[..., FastAPI]) -> None:
        client = TestClient(
            make_app(
                email_sender=RecordingEmailSender(),
                allow_registration=True,
                verification_rate_limit_per_minute=3,
                **MAIL_ON,
            )
        )
        for _ in range(3):
            assert client.post(VERIFY, json={"email": EMAIL, "code": "123456"}).status_code == 400

        assert client.post(VERIFY, json={"email": EMAIL, "code": "123456"}).status_code == 429


class TestWhenTheMailServerIsDown:
    def down_client(self, make_app: Callable[..., FastAPI]) -> TestClient:
        return TestClient(
            make_app(
                email_sender=RecordingEmailSender(unreachable=True),
                allow_registration=True,
                **MAIL_ON,
            )
        )

    def test_starting_a_sign_up_says_so_plainly_and_stores_nothing(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore
    ) -> None:
        response = self.down_client(make_app).post(REGISTER, json=body())

        assert response.status_code == 503
        assert response.json()["code"] == "email_delivery_failed"
        assert store.pending == {}

    def test_an_address_that_already_has_an_account_gets_the_very_same_answer(
        self, make_app: Callable[..., FastAPI], store: InMemoryAuthStore
    ) -> None:
        client = self.down_client(make_app)
        new = client.post(REGISTER, json=body(email="someone.new@vnsgu.ac.in"))
        store.add_user(EMAIL)

        existing = client.post(REGISTER, json=body())

        assert (existing.status_code, existing.json()["code"]) == (
            new.status_code,
            new.json()["code"],
        )

    def test_asking_for_a_new_code_says_so_too(self, make_app: Callable[..., FastAPI]) -> None:
        response = self.down_client(make_app).post(RESEND, json={"email": EMAIL})

        assert response.status_code == 503
        assert response.json()["code"] == "email_delivery_failed"

    def test_a_working_server_is_checked_but_changes_nothing_for_the_user(
        self, make_app: Callable[..., FastAPI]
    ) -> None:
        sender = RecordingEmailSender()
        client = TestClient(make_app(email_sender=sender, allow_registration=True, **MAIL_ON))

        assert client.post(REGISTER, json=body()).status_code == 202
        assert sender.checks == 1

    def test_registration_switched_off_is_still_reported_as_that_not_as_a_mail_problem(
        self, make_app: Callable[..., FastAPI]
    ) -> None:
        client = TestClient(
            make_app(
                email_sender=RecordingEmailSender(unreachable=True),
                allow_registration=False,
                **MAIL_ON,
            )
        )

        assert client.post(REGISTER, json=body()).json()["code"] == "registration_disabled"


class TestPasswordCharacterRules:
    @pytest.mark.parametrize(
        ("weak", "missing"),
        [
            ("harbour-lantern-58-x", "uppercase"),
            ("HARBOUR-LANTERN-58-X", "lowercase"),
            ("Harbour-Lantern-Quiet", "number"),
            ("HarbourLantern5858xx", "special"),
        ],
    )
    def test_a_password_missing_a_kind_of_character_is_refused_with_a_clear_field_error(
        self, open_client: TestClient, store: InMemoryAuthStore, weak: str, missing: str
    ) -> None:
        response = open_client.post(REGISTER, json=body(password=weak))

        assert response.status_code == 422
        [error] = response.json()["field_errors"]
        assert error["field"] == "body.password"
        assert missing in error["message"]
        assert weak not in response.text
        assert store.pending == {}

    def test_every_missing_kind_is_listed_together(self, open_client: TestClient) -> None:
        response = open_client.post(REGISTER, json=body(password="a" * 14))

        message = response.json()["field_errors"][0]["message"]
        assert "uppercase" in message
        assert "number" in message
        assert "special" in message
