import json
from datetime import timedelta

import pytest

from app.constants.auth import AuthEventType
from app.core.config import Settings
from app.core.errors import DatabaseUnavailableError, InvalidCredentialsError
from app.core.security import AccessTokenCodec, PasswordHasher, hash_refresh_token
from app.services.auth import AuthService
from tests.fakes.auth import NOW, PASSWORD, FakeClock, InMemoryAuthStore, SpyPasswordHasher

EMAIL = "priya.shah@vnsgu.ac.in"
WRONG = "Copper-Window-82-Slowly!"
IP = "203.0.113.24"
TRACE = "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"


def fail_login(service: AuthService, times: int, email: str = EMAIL) -> None:
    for _ in range(times):
        with pytest.raises(InvalidCredentialsError):
            service.login(email, WRONG)


class TestSuccessfulLogin:
    def test_returns_a_session_whose_access_token_identifies_the_user(
        self,
        auth_service: AuthService,
        store: InMemoryAuthStore,
        codec: AccessTokenCodec,
        clock: FakeClock,
    ) -> None:
        user = store.add_user()

        result = auth_service.login(EMAIL, PASSWORD)

        assert result.user.id == user.id
        assert codec.decode(result.access_token, now=clock()).user_id == user.id
        assert result.expires_in == 15 * 60
        assert result.refresh_max_age == 7 * 24 * 3600

    def test_stores_only_the_hash_of_the_refresh_token(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        result = auth_service.login(EMAIL, PASSWORD)

        (token,) = store.tokens_of(user)
        assert token.token_hash == hash_refresh_token(result.refresh_token)
        assert token.expires_at == NOW + timedelta(days=7)
        assert token.revoked_at is None
        assert result.refresh_token not in {token.token_hash, str(token.family_id)}

    def test_records_the_login_time_and_clears_old_failures(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(failed_login_count=3)

        auth_service.login(EMAIL, PASSWORD)

        assert user.last_login_at == NOW
        assert user.failed_login_count == 0

    def test_writes_an_audit_event_with_the_caller_context(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        auth_service.login(EMAIL, PASSWORD, ip=IP, trace_id=TRACE)

        (event,) = store.events_of(AuthEventType.LOGIN_SUCCEEDED)
        assert (event.user_id, event.ip_address, event.trace_id) == (user.id, IP, TRACE)

    def test_the_email_is_matched_ignoring_case(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.add_user()

        assert auth_service.login("Priya.Shah@VNSGU.ac.in", PASSWORD).user.email == EMAIL

    def test_a_user_who_must_change_the_password_can_still_log_in(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(must_change_password=True)

        assert auth_service.login(EMAIL, PASSWORD).user.must_change_password is True

    def test_each_login_starts_its_own_token_family(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        auth_service.login(EMAIL, PASSWORD)
        auth_service.login(EMAIL, PASSWORD)

        first, second = store.tokens_of(user)
        assert first.family_id != second.family_id

    def test_composed_and_decomposed_unicode_passwords_are_the_same_password(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.add_user(password="café-lantern-2026")

        assert auth_service.login(EMAIL, "café-lantern-2026").user.email == EMAIL


class TestFailedLogin:
    def test_a_wrong_password_is_refused_and_counted(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, WRONG, ip=IP, trace_id=TRACE)

        assert user.failed_login_count == 1
        (event,) = store.events_of(AuthEventType.LOGIN_FAILED)
        assert event.user_id == user.id
        assert event.detail == {"reason": "wrong_password"}
        assert store.active_tokens_of(user, NOW) == []

    def test_an_unknown_email_is_refused_but_still_costs_a_password_check(
        self, auth_service: AuthService, store: InMemoryAuthStore, hasher: SpyPasswordHasher
    ) -> None:
        with pytest.raises(InvalidCredentialsError):
            auth_service.login("nobody@vnsgu.ac.in", WRONG)

        assert hasher.missing_account_calls == 1
        assert hasher.verify_calls == 0
        (event,) = store.events_of(AuthEventType.LOGIN_FAILED)
        assert event.user_id is None
        assert event.detail == {"reason": "unknown_user"}

    def test_unknown_email_and_wrong_password_give_the_same_error(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.add_user()
        with pytest.raises(InvalidCredentialsError) as wrong_password:
            auth_service.login(EMAIL, WRONG)
        with pytest.raises(InvalidCredentialsError) as unknown_email:
            auth_service.login("nobody@vnsgu.ac.in", WRONG)

        assert str(wrong_password.value) == str(unknown_email.value)

    def test_a_disabled_account_is_refused_even_with_the_right_password(
        self, auth_service: AuthService, store: InMemoryAuthStore, hasher: SpyPasswordHasher
    ) -> None:
        user = store.add_user(is_active=False)

        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, PASSWORD)

        assert hasher.verify_calls == 1
        assert store.tokens_of(user) == []
        assert store.events_of(AuthEventType.LOGIN_FAILED)[0].detail == {"reason": "disabled"}

    def test_a_locked_account_is_refused_and_its_counter_is_left_alone(
        self, auth_service: AuthService, store: InMemoryAuthStore, hasher: SpyPasswordHasher
    ) -> None:
        locked_until = NOW + timedelta(minutes=10)
        user = store.add_user(failed_login_count=5, locked_until=locked_until)

        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, PASSWORD)

        assert (user.failed_login_count, user.locked_until) == (5, locked_until)
        assert hasher.verify_calls == 1
        assert store.tokens_of(user) == []
        assert store.events_of(AuthEventType.LOGIN_FAILED)[0].detail == {"reason": "locked"}

    def test_a_corrupted_stored_hash_is_a_normal_failure_not_a_crash(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user(password_hash="not-a-hash")

        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, PASSWORD)

        assert user.failed_login_count == 1

    def test_a_failed_attempt_is_saved_even_though_the_call_raises(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.add_user()

        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, WRONG)

        assert store.commit_count == 1


class TestLockout:
    def test_four_failures_do_not_lock_the_account(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        fail_login(auth_service, 4)

        assert user.failed_login_count == 4
        assert user.locked_until is None

    def test_the_fifth_failure_locks_it_for_fifteen_minutes(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        fail_login(auth_service, 5)

        assert user.failed_login_count == 5
        assert user.locked_until == NOW + timedelta(minutes=15)
        (event,) = store.events_of(AuthEventType.ACCOUNT_LOCKED)
        assert event.user_id == user.id
        assert event.detail == {"failed_login_count": 5}

    def test_the_threshold_comes_from_settings(
        self,
        settings: Settings,
        store: InMemoryAuthStore,
        hasher: SpyPasswordHasher,
        codec: AccessTokenCodec,
        clock: FakeClock,
    ) -> None:
        strict = AuthService(
            settings=settings.model_copy(update={"login_max_failures": 3}),
            unit_of_work=store.unit_of_work,
            hasher=hasher,
            codec=codec,
            clock=clock,
        )
        user = store.add_user()

        fail_login(strict, 3)

        assert user.locked_until == NOW + timedelta(minutes=15)

    def test_attempts_while_locked_neither_count_nor_extend_the_lock(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user()
        fail_login(auth_service, 5)
        locked_until = user.locked_until

        clock.advance(300)
        fail_login(auth_service, 2)

        assert (user.failed_login_count, user.locked_until) == (5, locked_until)
        assert len(store.events_of(AuthEventType.ACCOUNT_LOCKED)) == 1

    def test_a_successful_login_resets_the_counter(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()
        fail_login(auth_service, 3)

        auth_service.login(EMAIL, PASSWORD)

        assert user.failed_login_count == 0

    def test_the_lock_holds_until_the_last_second_and_then_lets_go(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        store.add_user()
        fail_login(auth_service, 5)

        clock.advance(15 * 60 - 1)
        with pytest.raises(InvalidCredentialsError):
            auth_service.login(EMAIL, PASSWORD)

        clock.advance(2)
        assert auth_service.login(EMAIL, PASSWORD).user.email == EMAIL

    def test_an_expired_lock_is_cleared_so_counting_starts_again(
        self, auth_service: AuthService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        user = store.add_user()
        fail_login(auth_service, 5)
        clock.advance(16 * 60)

        fail_login(auth_service, 1)

        assert user.failed_login_count == 1
        assert user.locked_until is None


class TestPasswordUpgrade:
    def test_a_hash_made_with_weaker_parameters_is_replaced_at_login(
        self,
        settings: Settings,
        store: InMemoryAuthStore,
        codec: AccessTokenCodec,
        clock: FakeClock,
    ) -> None:
        weak = PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)
        stronger = PasswordHasher(time_cost=2, memory_cost_kib=16, parallelism=1)
        service = AuthService(
            settings=settings,
            unit_of_work=store.unit_of_work,
            hasher=stronger,
            codec=codec,
            clock=clock,
        )
        user = store.add_user(hasher=weak)
        old_hash = user.password_hash

        service.login(EMAIL, PASSWORD)

        assert user.password_hash != old_hash
        assert stronger.verify(PASSWORD, user.password_hash) is True
        assert stronger.needs_rehash(user.password_hash) is False


class TestFailureHandling:
    def test_a_database_failure_on_success_leaves_no_session_behind(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.login(EMAIL, PASSWORD)

        assert store.tokens_of(user) == []
        assert user.last_login_at is None

    def test_a_database_failure_on_a_failed_attempt_is_reported_as_unavailable(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.add_user()
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.login(EMAIL, WRONG)

    def test_an_unreachable_database_is_reported_as_unavailable(
        self, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        store.unavailable = True

        with pytest.raises(DatabaseUnavailableError):
            auth_service.login(EMAIL, PASSWORD)


def test_audit_events_never_contain_passwords_tokens_or_email_addresses(
    auth_service: AuthService, store: InMemoryAuthStore
) -> None:
    store.add_user()
    fail_login(auth_service, 2)
    fail_login(auth_service, 1, email="nobody@vnsgu.ac.in")
    result = auth_service.login(EMAIL, PASSWORD, ip=IP, trace_id=TRACE)

    recorded = json.dumps(
        [[e.event_type, e.ip_address, e.trace_id, e.detail, str(e.user_id)] for e in store.events]
    )

    for secret in (PASSWORD, WRONG, result.refresh_token, result.access_token, EMAIL, "nobody@"):
        assert secret not in recorded
