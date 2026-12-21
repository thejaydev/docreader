import pytest

from app.constants.auth import AuthEventType
from app.core.config import Settings
from app.core.errors import (
    EmailUnavailableError,
    InvalidCredentialsError,
    InvalidVerificationCodeError,
    RegistrationDisabledError,
)
from app.core.security import hash_verification_code
from app.services.auth import AuthService
from app.services.registration import (
    RegistrationService,
    VerificationCodeMailer,
    VerificationMessage,
)
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.fakes.email import RecordingEmailSender, code_in_last_email

EMAIL = "kavita.joshi@vnsgu.ac.in"
PASSWORD = "River-Bank-Lantern-42!"


def start(service: RegistrationService, email: str = EMAIL) -> VerificationMessage:
    started = service.start(email, PASSWORD)
    assert started.message is not None
    return started.message


class TestStart:
    def test_keeps_the_sign_up_pending_and_creates_no_account(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        message = start(registration_service)

        assert store.users == {}
        [pending] = store.pending.values()
        assert pending.email == EMAIL
        assert message.to == EMAIL
        assert len(message.code) == 6
        assert message.code.isdigit()
        assert message.valid_minutes == 10

    def test_stores_neither_the_code_nor_the_password_in_clear(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        message = start(registration_service)

        [pending] = store.pending.values()
        assert message.code not in pending.code_hash
        assert len(pending.code_hash) == 64
        assert PASSWORD not in pending.password_hash

    def test_lowercases_the_address(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        start(registration_service, "Kavita.Joshi@VNSGU.ac.in")

        assert [p.email for p in store.pending.values()] == [EMAIL]

    def test_gives_an_address_that_already_has_an_account_the_same_answer_and_no_code(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)
        fresh = registration_service.start("someone.new@vnsgu.ac.in", PASSWORD)

        existing = registration_service.start(EMAIL, PASSWORD)

        assert existing.message is None
        assert (existing.expires_in_seconds, existing.resend_after_seconds) == (
            fresh.expires_in_seconds,
            fresh.resend_after_seconds,
        )
        assert [p.email for p in store.pending.values()] == ["someone.new@vnsgu.ac.in"]

    def test_still_hashes_the_password_for_an_existing_address_so_timing_does_not_leak(
        self,
        registration_service: RegistrationService,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
    ) -> None:
        store.add_user(EMAIL)
        before = hasher.hash_calls

        registration_service.start(EMAIL, PASSWORD)

        assert hasher.hash_calls == before + 1

    def test_does_not_send_a_second_code_inside_the_cooldown_but_keeps_the_first_working(
        self, registration_service: RegistrationService, clock: FakeClock
    ) -> None:
        first = start(registration_service)
        clock.advance(10)

        second = registration_service.start(EMAIL, "Another-Long-Password-17!")

        assert second.message is None
        registration_service.verify(EMAIL, first.code)

    def test_sends_a_fresh_code_after_the_cooldown_and_the_old_one_stops_working(
        self,
        registration_service: RegistrationService,
        clock: FakeClock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        codes = iter(["111111", "222222"])
        monkeypatch.setattr(
            "app.services.registration.generate_verification_code", lambda: next(codes)
        )
        first = start(registration_service)
        clock.advance(61)
        second = start(registration_service)

        assert (first.code, second.code) == ("111111", "222222")
        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify(EMAIL, first.code)
        registration_service.verify(EMAIL, second.code)

    def test_is_refused_when_registration_is_off(
        self,
        mail_settings: Settings,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
        mail_auth_service: AuthService,
        clock: FakeClock,
    ) -> None:
        closed = RegistrationService(
            settings=mail_settings.model_copy(update={"allow_registration": False}),
            unit_of_work=store.unit_of_work,
            hasher=hasher,
            auth=mail_auth_service,
            clock=clock,
        )

        with pytest.raises(RegistrationDisabledError):
            closed.start(EMAIL, PASSWORD)

        assert hasher.hash_calls == 0

    def test_is_refused_when_email_is_not_configured(
        self,
        mail_settings: Settings,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
        mail_auth_service: AuthService,
        clock: FakeClock,
    ) -> None:
        no_mail = RegistrationService(
            settings=mail_settings.model_copy(update={"smtp_host": ""}),
            unit_of_work=store.unit_of_work,
            hasher=hasher,
            auth=mail_auth_service,
            clock=clock,
        )

        with pytest.raises(EmailUnavailableError):
            no_mail.start(EMAIL, PASSWORD)

    def test_is_audited_without_the_code(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        message = start(registration_service)

        [event] = store.events_of(AuthEventType.REGISTRATION_CODE_SENT.value)
        assert event.detail == {"outcome": "sent"}
        assert message.code not in str(event.detail)


class TestResend:
    def test_sends_a_new_code_after_the_cooldown(
        self, registration_service: RegistrationService, clock: FakeClock
    ) -> None:
        start(registration_service)
        clock.advance(61)

        again = registration_service.resend(EMAIL)

        assert again.message is not None

    def test_sends_nothing_inside_the_cooldown(
        self, registration_service: RegistrationService, clock: FakeClock
    ) -> None:
        start(registration_service)
        clock.advance(30)

        assert registration_service.resend(EMAIL).message is None

    def test_sends_nothing_for_an_address_with_no_sign_up_but_answers_the_same(
        self, registration_service: RegistrationService
    ) -> None:
        start(registration_service)

        unknown = registration_service.resend("nobody@vnsgu.ac.in")

        assert unknown.message is None
        assert unknown.expires_in_seconds == 600

    def test_stops_after_the_maximum_number_of_codes(
        self, registration_service: RegistrationService, clock: FakeClock
    ) -> None:
        start(registration_service)
        for _ in range(4):
            clock.advance(61)
            assert registration_service.resend(EMAIL).message is not None
        clock.advance(61)

        assert registration_service.resend(EMAIL).message is None


class TestVerify:
    def test_creates_the_account_with_the_chosen_password_and_signs_it_in(
        self,
        registration_service: RegistrationService,
        mail_auth_service: AuthService,
        store: InMemoryAuthStore,
    ) -> None:
        message = start(registration_service)

        result = registration_service.verify(EMAIL, message.code)

        user = store.users[result.user.id]
        assert (user.email, user.role, user.is_active) == (EMAIL, "user", True)
        assert user.must_change_password is False
        assert store.pending == {}
        assert result.access_token
        assert mail_auth_service.login(EMAIL, PASSWORD).user.id == user.id

    def test_the_code_works_only_once(self, registration_service: RegistrationService) -> None:
        message = start(registration_service)
        registration_service.verify(EMAIL, message.code)

        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify(EMAIL, message.code)

    def test_a_wrong_code_is_refused_and_the_right_one_still_works(
        self, registration_service: RegistrationService
    ) -> None:
        message = start(registration_service)
        wrong = "000000" if message.code != "000000" else "111111"

        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify(EMAIL, wrong)

        registration_service.verify(EMAIL, message.code)

    def test_five_wrong_codes_cancel_the_sign_up_even_for_the_right_code(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        message = start(registration_service)
        wrong = "000000" if message.code != "000000" else "111111"
        for _ in range(5):
            with pytest.raises(InvalidVerificationCodeError):
                registration_service.verify(EMAIL, wrong)

        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify(EMAIL, message.code)

        assert store.pending == {}
        assert store.users == {}
        outcomes = [
            (e.detail or {})["outcome"]
            for e in store.events_of(AuthEventType.REGISTRATION_CODE_FAILED.value)
        ]
        assert outcomes[-1] == "attempts_exhausted"

    def test_an_expired_code_is_refused(
        self, registration_service: RegistrationService, clock: FakeClock
    ) -> None:
        message = start(registration_service)
        clock.advance(10 * 60)

        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify(EMAIL, message.code)

    def test_a_code_for_one_address_does_not_work_for_another(
        self, registration_service: RegistrationService
    ) -> None:
        mine = start(registration_service, EMAIL)
        start(registration_service, "someone.else@vnsgu.ac.in")

        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify("someone.else@vnsgu.ac.in", mine.code)

    def test_an_address_with_no_sign_up_gets_the_same_refusal(
        self, registration_service: RegistrationService
    ) -> None:
        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify("nobody@vnsgu.ac.in", "123456")

    def test_refuses_and_clears_the_sign_up_if_an_account_appeared_meanwhile(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        message = start(registration_service)
        store.add_user(EMAIL)

        with pytest.raises(InvalidVerificationCodeError):
            registration_service.verify(EMAIL, message.code)

        assert store.pending == {}

    def test_is_audited_as_verified_by_email_code(
        self, registration_service: RegistrationService, store: InMemoryAuthStore
    ) -> None:
        message = start(registration_service)

        result = registration_service.verify(EMAIL, message.code, ip="10.0.0.5")

        [event] = store.events_of(AuthEventType.USER_REGISTERED.value)
        assert event.user_id == result.user.id
        assert event.ip_address == "10.0.0.5"
        assert event.detail == {"verified_by": "email_code"}

    def test_the_account_cannot_sign_in_before_the_code_is_entered(
        self, registration_service: RegistrationService, mail_auth_service: AuthService
    ) -> None:
        start(registration_service)

        with pytest.raises(InvalidCredentialsError):
            mail_auth_service.login(EMAIL, PASSWORD)


class TestCodeHashing:
    SECRET = "k7Vq2mXr9TzB4nLw8YcHd3FjA6sPe1UgZo5Rt0QiNx"

    def test_binds_the_code_to_the_address_and_the_server_secret(self) -> None:
        base = hash_verification_code(self.SECRET, EMAIL, "123456")

        assert base != hash_verification_code(self.SECRET, "other@vnsgu.ac.in", "123456")
        assert base != hash_verification_code("another-secret-" * 3, EMAIL, "123456")
        assert base != hash_verification_code(self.SECRET, EMAIL, "123457")

    def test_is_not_a_plain_sha256_of_the_code(self) -> None:
        import hashlib

        assert (
            hash_verification_code(self.SECRET, EMAIL, "123456")
            != hashlib.sha256(b"123456").hexdigest()
        )

    def test_keeps_leading_zeros(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import secrets

        from app.core.security import generate_verification_code

        monkeypatch.setattr(secrets, "randbelow", lambda _limit: 7)

        assert generate_verification_code() == "000007"


class TestMailer:
    MESSAGE = VerificationMessage(to=EMAIL, code="482913", valid_minutes=10)

    def test_sends_the_code_in_a_plain_email(self) -> None:
        sender = RecordingEmailSender()

        VerificationCodeMailer(sender).deliver(self.MESSAGE)

        [email] = sender.sent
        assert email.to == EMAIL
        assert code_in_last_email(sender) == "482913"
        assert "10 minutes" in email.body

    def test_logs_a_delivery_failure_without_the_code_and_does_not_raise(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        VerificationCodeMailer(RecordingEmailSender(fail=True)).deliver(self.MESSAGE)

        assert "could not be delivered" in caplog.text
        assert "482913" not in caplog.text
