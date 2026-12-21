from datetime import timedelta

import pytest

from app.constants.auth import AuthEventType
from app.core.config import Settings
from app.core.errors import InvalidResetTokenError, PasswordResetUnavailableError
from app.core.security import hash_reset_token
from app.providers.email import OutgoingEmail
from app.services.password_reset import PasswordResetMailer, PasswordResetService
from tests.fakes.auth import FAST_HASHER, FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.fakes.email import RecordingEmailSender

EMAIL = "priya.shah@vnsgu.ac.in"
OLD = "Harbour-Lantern-47-Quiet!"
NEW = "Copper-Window-82-Slowly!"


def password_matches(stored: str, password: str) -> bool:
    return FAST_HASHER.verify(password, stored)


def token_of(link: str) -> str:
    return link.split("#token=", 1)[1]


class TestRequestingAReset:
    def test_gives_an_active_account_a_one_time_link_valid_for_thirty_minutes(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user(EMAIL)

        message = reset_service.request(EMAIL)

        assert message is not None
        assert message.to == EMAIL
        assert message.valid_minutes == 30
        assert message.link.startswith("http://localhost:5173/reset-password#token=")
        [stored] = store.reset_tokens_of(user)
        assert stored.expires_at == clock() + timedelta(minutes=30)
        assert stored.used_at is None

    def test_links_to_the_default_frontend_address_when_no_app_address_is_set(
        self,
        mail_settings: Settings,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
        clock: FakeClock,
    ) -> None:
        store.add_user(EMAIL)
        service = PasswordResetService(
            settings=mail_settings.model_copy(update={"public_app_url": ""}),
            unit_of_work=store.unit_of_work,
            hasher=hasher,
            clock=clock,
        )

        message = service.request(EMAIL)

        assert message is not None
        assert message.link.startswith("http://localhost:5173/reset-password#token=")

    def test_stores_only_the_hash_of_the_token(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(EMAIL)

        message = reset_service.request(EMAIL)

        assert message is not None
        token = token_of(message.link)
        [stored] = store.reset_tokens_of(user)
        assert stored.token_hash == hash_reset_token(token)
        assert token not in stored.token_hash

    def test_matches_the_email_without_regard_to_case(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)

        assert reset_service.request("Priya.Shah@VNSGU.ac.in") is not None

    def test_a_new_request_cancels_the_earlier_link(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)
        first = reset_service.request(EMAIL)
        second = reset_service.request(EMAIL)

        assert first is not None
        assert second is not None
        with pytest.raises(InvalidResetTokenError):
            reset_service.complete(token_of(first.link), NEW)
        reset_service.complete(token_of(second.link), NEW)

    def test_an_unknown_email_gets_nothing_and_leaves_no_token(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        assert reset_service.request("nobody@vnsgu.ac.in") is None

        assert store.reset_tokens == {}
        [event] = store.events_of(AuthEventType.PASSWORD_RESET_REQUESTED.value)
        assert event.user_id is None
        assert event.detail == {"outcome": "ignored"}

    def test_a_disabled_account_gets_nothing(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL, is_active=False)

        assert reset_service.request(EMAIL) is None
        assert store.reset_tokens == {}

    def test_is_audited_without_the_token(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(EMAIL)

        message = reset_service.request(EMAIL, ip="10.0.0.9", trace_id="t-2")

        assert message is not None
        [event] = store.events_of(AuthEventType.PASSWORD_RESET_REQUESTED.value)
        assert event.user_id == user.id
        assert event.ip_address == "10.0.0.9"
        assert token_of(message.link) not in str(event.detail)

    def test_is_unavailable_when_email_is_not_configured(
        self,
        settings: Settings,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
        clock: FakeClock,
    ) -> None:
        store.add_user(EMAIL)
        service = PasswordResetService(
            settings=settings, unit_of_work=store.unit_of_work, hasher=hasher, clock=clock
        )

        with pytest.raises(PasswordResetUnavailableError):
            service.request(EMAIL)


class TestCompletingAReset:
    def request_link(self, service: PasswordResetService) -> str:
        message = service.request(EMAIL)
        assert message is not None
        return token_of(message.link)

    def test_sets_the_new_password_and_marks_the_token_used(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user(EMAIL, OLD, must_change_password=True)
        token = self.request_link(reset_service)
        clock.advance(60)

        reset_service.complete(token, NEW)

        assert user.password_changed_at == clock()
        assert user.must_change_password is False
        assert store.reset_tokens_of(user)[0].used_at == clock()
        assert password_matches(user.password_hash, NEW)
        assert not password_matches(user.password_hash, OLD)

    def test_ends_every_session_of_the_account(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user(EMAIL, OLD)
        store.add_refresh_token(user)
        store.add_refresh_token(user)
        token = self.request_link(reset_service)

        reset_service.complete(token, NEW)

        assert store.active_tokens_of(user, clock()) == []

    def test_clears_a_lockout(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user(
            EMAIL, OLD, failed_login_count=5, locked_until=clock() + timedelta(minutes=10)
        )
        token = self.request_link(reset_service)

        reset_service.complete(token, NEW)

        assert user.failed_login_count == 0
        assert user.locked_until is None

    def test_a_link_works_only_once(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL, OLD)
        token = self.request_link(reset_service)
        reset_service.complete(token, NEW)

        with pytest.raises(InvalidResetTokenError):
            reset_service.complete(token, "Another-Long-Password-17!")

    def test_a_link_expires_after_thirty_minutes(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user(EMAIL, OLD)
        token = self.request_link(reset_service)
        clock.advance(30 * 60)

        with pytest.raises(InvalidResetTokenError):
            reset_service.complete(token, NEW)

        assert password_matches(user.password_hash, OLD)

    def test_an_unknown_token_is_refused(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL, OLD)

        with pytest.raises(InvalidResetTokenError):
            reset_service.complete("x" * 43, NEW)

    def test_a_disabled_account_cannot_be_reset(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(EMAIL, OLD)
        token = self.request_link(reset_service)
        user.is_active = False

        with pytest.raises(InvalidResetTokenError):
            reset_service.complete(token, NEW)

    def test_a_refused_reset_changes_nothing(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user(EMAIL, OLD)
        token = self.request_link(reset_service)
        store.add_refresh_token(user)
        clock.advance(31 * 60)

        with pytest.raises(InvalidResetTokenError):
            reset_service.complete(token, NEW)

        assert len(store.active_tokens_of(user, clock())) == 1
        assert store.reset_tokens_of(user)[0].used_at is None

    def test_is_audited(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(EMAIL, OLD)
        token = self.request_link(reset_service)

        reset_service.complete(token, NEW, ip="10.0.0.3", trace_id="t-3")

        [event] = store.events_of(AuthEventType.PASSWORD_RESET.value)
        assert event.user_id == user.id
        assert event.detail == {"via": "email"}


class TestMailer:
    def test_sends_the_link_in_a_plain_email(
        self, reset_service: PasswordResetService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(EMAIL)
        sender = RecordingEmailSender()
        message = reset_service.request(EMAIL)
        assert message is not None

        PasswordResetMailer(sender).deliver(message)

        [email] = sender.sent
        assert isinstance(email, OutgoingEmail)
        assert email.to == EMAIL
        assert message.link in email.body
        assert "30 minutes" in email.body

    def test_a_delivery_failure_is_logged_without_the_link_and_not_raised(
        self,
        reset_service: PasswordResetService,
        store: InMemoryAuthStore,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        store.add_user(EMAIL)
        message = reset_service.request(EMAIL)
        assert message is not None

        PasswordResetMailer(RecordingEmailSender(fail=True)).deliver(message)

        assert "could not be delivered" in caplog.text
        assert token_of(message.link) not in caplog.text
