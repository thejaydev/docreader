from datetime import timedelta
from typing import Any

import pytest

from app.constants.auth import AuthEventType, UserRole
from app.core.config import Settings
from app.core.errors import (
    DatabaseUnavailableError,
    InvalidRefreshTokenError,
    NotAuthenticatedError,
    RefreshInProgressError,
)
from app.core.security import AccessTokenCodec
from app.db.models import User
from app.services.auth import AuthResult, AuthService
from tests.fakes.auth import NOW, PASSWORD, FakeClock, InMemoryAuthStore, SpyPasswordHasher

EMAIL = "priya.shah@vnsgu.ac.in"
IP = "203.0.113.24"
TRACE = "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"
SEVEN_DAYS = 7 * 24 * 3600


def start_session(
    service: AuthService, store: InMemoryAuthStore, **user_fields: Any
) -> tuple[User, AuthResult]:
    user = store.add_user(**user_fields)
    return user, service.login(EMAIL, PASSWORD)


class TestRotation:
    def test_a_valid_token_is_exchanged_for_a_new_pair_in_the_same_family(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, first = start_session(auth_service, store)
        clock.advance(60)

        second = auth_service.refresh(first.refresh_token, ip=IP, trace_id=TRACE)

        old, new = store.tokens_of(user)
        assert second.refresh_token != first.refresh_token
        assert old.revoked_at == clock()
        assert new.revoked_at is None
        assert new.family_id == old.family_id
        assert new.expires_at == clock() + timedelta(days=7)

    def test_the_new_access_token_works_and_the_rotation_is_audited(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, first = start_session(auth_service, store)

        second = auth_service.refresh(first.refresh_token, ip=IP, trace_id=TRACE)

        assert auth_service.authenticate(second.access_token).id == user.id
        (event,) = store.events_of(AuthEventType.TOKEN_REFRESHED)
        assert (event.user_id, event.ip_address, event.trace_id) == (user.id, IP, TRACE)

    def test_a_long_chain_of_refreshes_keeps_exactly_one_active_token(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)

        for _ in range(5):
            clock.advance(60)
            session = auth_service.refresh(session.refresh_token)

        assert len(store.tokens_of(user)) == 6
        assert len(store.active_tokens_of(user, clock())) == 1
        assert len({t.family_id for t in store.tokens_of(user)}) == 1

    def test_the_raw_token_is_never_stored(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, first = start_session(auth_service, store)
        second = auth_service.refresh(first.refresh_token)

        stored = repr([(t.token_hash, str(t.family_id)) for t in store.tokens_of(user)])

        assert first.refresh_token not in stored
        assert second.refresh_token not in stored

    def test_the_role_in_the_new_access_token_comes_from_the_database(
        self,
        auth_service: AuthService,
        store: InMemoryAuthStore,
        codec: AccessTokenCodec,
        clock: FakeClock,
    ) -> None:
        user, first = start_session(auth_service, store)
        user.role = "admin"

        second = auth_service.refresh(first.refresh_token)

        assert codec.decode(second.access_token, now=clock()).role is UserRole.ADMIN


class TestRejectedTokens:
    @pytest.mark.parametrize("missing", [None, ""])
    def test_a_missing_token_is_not_authenticated(
        self, auth_service: AuthService, missing: str | None
    ) -> None:
        with pytest.raises(NotAuthenticatedError):
            auth_service.refresh(missing)

    @pytest.mark.parametrize("junk", ["x", " ", "x" * 100_000, "\x00", "日本語", "a.b.c"], ids=repr)
    def test_junk_is_an_invalid_token_and_never_another_error(
        self, auth_service: AuthService, store: InMemoryAuthStore, junk: str
    ) -> None:
        start_session(auth_service, store)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(junk)

    def test_an_access_token_cannot_be_used_as_a_refresh_token(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        _, session = start_session(auth_service, store)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.access_token)

    def test_a_token_works_one_second_before_it_expires(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        _, session = start_session(auth_service, store)
        clock.advance(SEVEN_DAYS - 1)

        assert auth_service.refresh(session.refresh_token).refresh_token

    def test_a_token_is_dead_from_the_moment_it_expires(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        _, session = start_session(auth_service, store)
        clock.advance(SEVEN_DAYS)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.refresh_token)

    def test_a_logged_out_token_is_rejected(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        _, session = start_session(auth_service, store)
        auth_service.logout(session.refresh_token)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.refresh_token)

    def test_a_disabled_user_loses_the_session_and_the_family_is_revoked(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)
        user.is_active = False

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.refresh_token)

        assert store.active_tokens_of(user, clock()) == []

    def test_a_deleted_user_cannot_refresh(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, session = start_session(auth_service, store)
        store.delete_user(user)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.refresh_token)

    def test_a_token_issued_before_a_password_change_is_rejected_and_revoked(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, session = start_session(auth_service, store)
        user.password_changed_at = NOW + timedelta(hours=1)
        clock.advance(2 * 3600)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.refresh_token)

        assert store.active_tokens_of(user, clock()) == []


class TestReuseDetection:
    def test_replaying_a_rotated_token_after_the_grace_window_revokes_the_family(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, first = start_session(auth_service, store)
        second = auth_service.refresh(first.refresh_token)
        clock.advance(11)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(first.refresh_token, trace_id=TRACE)

        assert store.active_tokens_of(user, clock()) == []
        (event,) = store.events_of(AuthEventType.TOKEN_REUSE_DETECTED)
        assert (event.user_id, event.trace_id) == (user.id, TRACE)
        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(second.refresh_token)

    def test_a_replay_nine_seconds_after_rotation_is_treated_as_a_second_browser_tab(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, first = start_session(auth_service, store)
        second = auth_service.refresh(first.refresh_token)
        clock.advance(9)

        with pytest.raises(RefreshInProgressError):
            auth_service.refresh(first.refresh_token)

        assert store.events_of(AuthEventType.TOKEN_REUSE_DETECTED) == []
        assert len(store.active_tokens_of(user, clock())) == 1
        assert auth_service.refresh(second.refresh_token).refresh_token

    def test_ten_seconds_after_rotation_a_replay_is_no_longer_forgiven(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user, first = start_session(auth_service, store)
        auth_service.refresh(first.refresh_token)
        clock.advance(10)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(first.refresh_token)

        assert store.active_tokens_of(user, clock()) == []

    def test_a_grace_window_of_zero_makes_every_replay_a_theft_signal(
        self,
        settings: Settings,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
        codec: AccessTokenCodec,
        clock: FakeClock,
    ) -> None:
        strict = AuthService(
            settings=settings.model_copy(update={"refresh_reuse_grace_seconds": 0}),
            unit_of_work=store.unit_of_work,
            hasher=hasher,
            codec=codec,
            clock=clock,
        )
        user, first = start_session(strict, store)
        strict.refresh(first.refresh_token)

        with pytest.raises(InvalidRefreshTokenError):
            strict.refresh(first.refresh_token)

        assert store.active_tokens_of(user, clock()) == []

    def test_replaying_a_logged_out_token_does_not_cry_theft(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        _, session = start_session(auth_service, store)
        auth_service.logout(session.refresh_token)
        clock.advance(60)

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(session.refresh_token)

        assert store.events_of(AuthEventType.TOKEN_REUSE_DETECTED) == []


class TestSessionLifetime:
    def test_a_session_older_than_the_absolute_limit_cannot_be_refreshed(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(password_changed_at=NOW - timedelta(days=40))
        family = store.add_refresh_token(
            user, created_at=NOW - timedelta(days=31), revoked_at=NOW - timedelta(days=24)
        )[0].family_id
        _, recent_raw = store.add_refresh_token(
            user, family_id=family, created_at=NOW - timedelta(days=1)
        )

        with pytest.raises(InvalidRefreshTokenError):
            auth_service.refresh(recent_raw)

        assert store.active_tokens_of(user, NOW) == []

    def test_a_new_token_never_outlives_the_session_limit(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(password_changed_at=NOW - timedelta(days=40))
        started = NOW - timedelta(days=29)
        family = store.add_refresh_token(
            user, created_at=started, revoked_at=NOW - timedelta(days=23)
        )[0].family_id
        _, raw = store.add_refresh_token(
            user,
            family_id=family,
            created_at=NOW - timedelta(days=1),
            expires_at=NOW + timedelta(days=6),
        )

        result = auth_service.refresh(raw)

        assert result.refresh_max_age == 24 * 3600
        newest = max(store.tokens_of(user), key=lambda t: t.created_at)
        assert newest.expires_at == started + timedelta(days=30)


class TestFailureHandling:
    def test_a_database_failure_leaves_the_old_token_usable(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user, session = start_session(auth_service, store)
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.refresh(session.refresh_token)

        assert len(store.tokens_of(user)) == 1
        assert store.tokens_of(user)[0].revoked_at is None
        store.fail_commit = False
        assert auth_service.refresh(session.refresh_token).refresh_token
