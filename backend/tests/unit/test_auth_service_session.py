from datetime import timedelta

import pytest

from app.constants.auth import AuthEventType, UserRole
from app.core.errors import (
    DatabaseUnavailableError,
    InvalidCredentialsError,
    InvalidCurrentPasswordError,
    InvalidRefreshTokenError,
    NotAuthenticatedError,
    TokenExpiredError,
    TokenInvalidError,
)
from app.core.security import AccessTokenCodec
from app.db.models import User
from app.services.auth import AuthResult, AuthService
from tests.fakes.auth import NOW, PASSWORD, FakeClock, InMemoryAuthStore

EMAIL = "priya.shah@vnsgu.ac.in"
NEW_PASSWORD = "Copper-Window-82-Slowly!"
TRACE = "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"


def start_session(service: AuthService, store: InMemoryAuthStore) -> tuple[User, AuthResult]:
    user = store.add_user()
    return user, service.login(EMAIL, PASSWORD)


class TestLogout:
    def test_revokes_the_whole_family_and_audits_it(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)
        rotated = auth_service.refresh(session.refresh_token)

        auth_service.logout(rotated.refresh_token, trace_id=TRACE)

        assert store.active_tokens_of(user, clock()) == []
        (event,) = store.events_of(AuthEventType.LOGOUT)
        assert (event.user_id, event.trace_id) == (user.id, TRACE)

    @pytest.mark.parametrize("nothing", [None, "", "not-a-real-token", "\x00", "x" * 50_000])
    def test_nothing_to_revoke_is_not_an_error_and_not_audited(
        self, auth_service: AuthService, store: InMemoryAuthStore, nothing: str | None
    ) -> None:
        start_session(auth_service, store)

        auth_service.logout(nothing)

        assert store.events_of(AuthEventType.LOGOUT) == []

    def test_logging_out_twice_is_harmless_and_audited_once(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        _, session = start_session(auth_service, store)

        auth_service.logout(session.refresh_token)
        auth_service.logout(session.refresh_token)

        assert len(store.events_of(AuthEventType.LOGOUT)) == 1

    def test_other_devices_stay_signed_in(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        _, laptop = start_session(auth_service, store)
        phone = auth_service.login(EMAIL, PASSWORD)

        auth_service.logout(laptop.refresh_token)

        assert auth_service.refresh(phone.refresh_token).refresh_token

    def test_a_database_failure_keeps_the_session_alive(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.logout(session.refresh_token)

        assert len(store.active_tokens_of(user, clock())) == 1


class TestAuthenticate:
    def test_a_valid_access_token_returns_the_user(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, session = start_session(auth_service, store)

        assert auth_service.authenticate(session.access_token).id == user.id

    def test_a_token_works_until_its_last_second(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        _, session = start_session(auth_service, store)
        clock.advance(15 * 60 - 1)

        assert auth_service.authenticate(session.access_token)

    def test_an_expired_token_says_expired_so_the_client_knows_to_refresh(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        _, session = start_session(auth_service, store)
        clock.advance(15 * 60)

        with pytest.raises(TokenExpiredError):
            auth_service.authenticate(session.access_token)

    @pytest.mark.parametrize("junk", ["", "abc", "a.b.c", "x" * 20_000, "\x00"])
    def test_garbage_is_an_invalid_token(self, auth_service: AuthService, junk: str) -> None:
        with pytest.raises(TokenInvalidError):
            auth_service.authenticate(junk)

    def test_a_deleted_user_is_no_longer_authenticated(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, session = start_session(auth_service, store)
        store.delete_user(user)

        with pytest.raises(NotAuthenticatedError):
            auth_service.authenticate(session.access_token)

    def test_a_disabled_user_is_rejected_on_the_very_next_request(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, session = start_session(auth_service, store)
        user.is_active = False

        with pytest.raises(NotAuthenticatedError):
            auth_service.authenticate(session.access_token)

    def test_the_role_comes_from_the_database_not_from_the_token(
        self,
        auth_service: AuthService,
        store: InMemoryAuthStore,
        codec: AccessTokenCodec,
        clock: FakeClock,
    ) -> None:
        user = store.add_user()
        claims_admin = codec.encode(user.id, UserRole.ADMIN, now=clock())

        assert auth_service.authenticate(claims_admin).role == "user"

    def test_a_database_failure_is_reported_as_unavailable(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        _, session = start_session(auth_service, store)
        store.unavailable = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.authenticate(session.access_token)


class TestTokensAcrossAPasswordChange:
    def test_a_token_from_before_the_change_is_rejected(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)
        clock.advance(60)
        auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)

        with pytest.raises(NotAuthenticatedError):
            auth_service.authenticate(session.access_token)

    def test_a_token_issued_in_the_same_second_as_the_change_is_accepted(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, _ = start_session(auth_service, store)
        clock.advance(60.7)

        result = auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)

        assert auth_service.authenticate(result.access_token).id == user.id

    def test_a_token_from_the_previous_second_is_rejected(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)
        user.password_changed_at = NOW + timedelta(seconds=1.5)
        clock.advance(2)

        with pytest.raises(NotAuthenticatedError):
            auth_service.authenticate(session.access_token)


class TestChangePassword:
    def test_replaces_the_hash_and_stamps_the_change(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, _ = start_session(auth_service, store)
        user.must_change_password = True
        clock.advance(120)

        auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD, trace_id=TRACE)

        assert user.password_changed_at == clock()
        assert user.must_change_password is False
        assert auth_service.login(EMAIL, NEW_PASSWORD).user.id == user.id
        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, PASSWORD)
        (event,) = store.events_of(AuthEventType.PASSWORD_CHANGED)
        assert (event.user_id, event.trace_id) == (user.id, TRACE)

    def test_other_devices_are_signed_out_and_this_one_gets_a_fresh_session(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, laptop = start_session(auth_service, store)
        clock.advance(60)

        result = auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(laptop.refresh_token)
        assert len(store.active_tokens_of(user, clock())) == 1
        assert auth_service.refresh(result.refresh_token).refresh_token

    def test_another_users_sessions_are_untouched(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, _ = start_session(auth_service, store)
        other = store.add_user(email="arjun.mehta@vnsgu.ac.in")
        auth_service.login("arjun.mehta@vnsgu.ac.in", PASSWORD)

        auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)

        assert len(store.active_tokens_of(other, clock())) == 1

    def test_a_wrong_current_password_is_refused_without_changing_anything(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, _ = start_session(auth_service, store)
        old_hash = user.password_hash

        with pytest.raises(InvalidCurrentPasswordError):
            auth_service.change_password(user.id, "not-the-password-1", NEW_PASSWORD)

        assert user.password_hash == old_hash
        assert len(store.active_tokens_of(user, clock())) == 1

    def test_wrong_current_passwords_count_toward_lockout(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, _ = start_session(auth_service, store)

        for _ in range(5):
            with pytest.raises(InvalidCurrentPasswordError):
                auth_service.change_password(user.id, "not-the-password-1", NEW_PASSWORD)

        assert user.locked_until == NOW + timedelta(minutes=15)
        with pytest.raises(InvalidCurrentPasswordError):
            auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)
        assert len(store.events_of(AuthEventType.ACCOUNT_LOCKED)) == 1

    def test_a_deleted_user_cannot_change_a_password(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, _ = start_session(auth_service, store)
        store.delete_user(user)

        with pytest.raises(NotAuthenticatedError):
            auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)

    def test_a_database_failure_keeps_the_old_password(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, _ = start_session(auth_service, store)
        old_hash = user.password_hash
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.change_password(user.id, PASSWORD, NEW_PASSWORD)

        assert user.password_hash == old_hash
        store.fail_commit = False
        assert auth_service.login(EMAIL, PASSWORD).user.id == user.id
