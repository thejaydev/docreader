"""Race conditions. Every test releases the competing calls together and checks an invariant
that must hold whichever one wins; fakes cannot test this, so it all runs on real Postgres."""

import uuid
from functools import partial
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.constants.auth import AuthEventType, UserRole
from app.core.config import Settings
from app.core.errors import (
    EmailTakenError,
    InvalidCredentialsError,
    InvalidCurrentPasswordError,
    InvalidRefreshTokenError,
    LastAdminError,
    NotAuthenticatedError,
    RefreshInProgressError,
)
from app.db.models import AuthEvent, User
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.auth import AuthResult
from scripts.create_admin import main as create_admin_main
from tests.fakes.auth import PASSWORD, SpyPasswordHasher
from tests.integration.support import (
    Services,
    active_tokens,
    build_services,
    clear_users,
    count_active_admins,
    errors_of,
    load_user,
    real_clock,
    run_concurrently,
    seed_user,
    successes_of,
)

pytestmark = pytest.mark.integration

WRONG = "Copper-Window-82-Slowly!"
NEW_ONE = "River-Stone-19-Morning-A!"
NEW_TWO = "River-Stone-19-Morning-B!"
ROUNDS = 8
FAR_FUTURE = real_clock().replace(year=2099)


@pytest.fixture
def services(real_settings: Settings, migrated_engine: Engine) -> Services:
    return build_services(real_settings, migrated_engine)


def event_count(engine: Engine, user_id: uuid.UUID, event_type: AuthEventType) -> int:
    with Session(engine) as session:
        return (
            session.scalar(
                select(func.count())
                .select_from(AuthEvent)
                .where(AuthEvent.user_id == user_id, AuthEvent.event_type == event_type)
            )
            or 0
        )


def sign_in(services: Services, email: str) -> AuthResult:
    return services.auth.login(email, PASSWORD)


def assert_session_is_dead(services: Services, result: AuthResult) -> None:
    with pytest.raises(InvalidRefreshTokenError):
        services.auth.refresh(result.refresh_token)


def sessions_in(results: list[object]) -> list[AuthResult]:
    return [r for r in successes_of(results) if isinstance(r, AuthResult)]


class TestLoginRaces:
    def test_twenty_parallel_wrong_passwords_never_lose_an_update(self, services: Services) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)

            results = run_concurrently(*[partial(services.auth.login, email, WRONG)] * 20)

            assert all(isinstance(r, InvalidCredentialsError) for r in results)
            user = load_user(services.engine, user_id)
            assert user.failed_login_count == 5
            assert user.locked_until is not None
            assert event_count(services.engine, user_id, AuthEventType.ACCOUNT_LOCKED) == 1
            assert event_count(services.engine, user_id, AuthEventType.LOGIN_FAILED) == 20

    def test_a_correct_login_racing_failures_at_the_threshold_leaves_a_consistent_account(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email, failed_login_count=4)

            run_concurrently(
                partial(services.auth.login, email, PASSWORD),
                *[partial(services.auth.login, email, WRONG)] * 3,
            )

            user = load_user(services.engine, user_id)
            assert user.failed_login_count >= 0
            assert user.locked_until is None or user.failed_login_count >= 5

    def test_unlocking_while_failures_arrive_leaves_a_consistent_account(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(
                services.engine, email, failed_login_count=5, locked_until=FAR_FUTURE
            )

            run_concurrently(
                partial(services.users.unlock_user, actor_id=None, user_id=user_id),
                *[partial(services.auth.login, email, WRONG)] * 3,
            )

            user = load_user(services.engine, user_id)
            assert user.failed_login_count >= 0
            assert user.locked_until is None or user.failed_login_count >= 5


class TestRefreshRaces:
    def test_two_simultaneous_refreshes_of_one_token_yield_exactly_one_new_session(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            first = sign_in(services, email)

            results = run_concurrently(*[partial(services.auth.refresh, first.refresh_token)] * 2)

            assert len(successes_of(results)) == 1
            assert all(isinstance(e, RefreshInProgressError) for e in errors_of(results))
            assert len(active_tokens(services.engine, user_id)) == 1

    def test_ten_simultaneous_refreshes_still_yield_exactly_one(self, services: Services) -> None:
        user_id = seed_user(services.engine)
        first = sign_in(services, "priya.shah@vnsgu.ac.in")

        results = run_concurrently(*[partial(services.auth.refresh, first.refresh_token)] * 10)

        assert len(successes_of(results)) == 1
        assert len(errors_of(results)) == 9
        assert len(active_tokens(services.engine, user_id)) == 1

    def test_a_refresh_racing_a_logout_leaves_no_live_token_behind(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            first = sign_in(services, email)

            run_concurrently(
                partial(services.auth.refresh, first.refresh_token),
                partial(services.auth.logout, first.refresh_token),
            )

            assert active_tokens(services.engine, user_id) == []

    def test_a_refresh_racing_a_password_change_leaves_no_token_in_the_old_session(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            first = sign_in(services, email)
            old_family = {t.family_id for t in active_tokens(services.engine, user_id)}

            run_concurrently(
                partial(services.auth.refresh, first.refresh_token),
                partial(services.auth.change_password, user_id, PASSWORD, NEW_ONE),
            )

            survivors = {t.family_id for t in active_tokens(services.engine, user_id)}
            assert not survivors & old_family

    def test_a_refresh_racing_a_deactivation_never_leaves_a_working_session(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            first = sign_in(services, email)

            results = run_concurrently(
                partial(services.auth.refresh, first.refresh_token),
                partial(
                    services.users.update_user, actor_id=None, user_id=user_id, is_active=False
                ),
            )

            assert active_tokens(services.engine, user_id) == []
            for result in sessions_in(results):
                with pytest.raises(NotAuthenticatedError):
                    services.auth.authenticate(result.access_token)

    def test_a_reset_racing_a_refresh_leaves_no_live_token(self, services: Services) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            first = sign_in(services, email)

            results = run_concurrently(
                partial(services.auth.refresh, first.refresh_token),
                partial(
                    services.users.reset_password,
                    actor_id=None,
                    user_id=user_id,
                    new_password=NEW_ONE,
                ),
            )

            assert active_tokens(services.engine, user_id) == []
            for result in sessions_in(results):
                assert_session_is_dead(services, result)


class TestLogoutAndAuthenticateRaces:
    def test_two_simultaneous_logouts_both_succeed_and_audit_once(self, services: Services) -> None:
        user_id = seed_user(services.engine)
        first = sign_in(services, "priya.shah@vnsgu.ac.in")

        results = run_concurrently(*[partial(services.auth.logout, first.refresh_token)] * 2)

        assert errors_of(results) == []
        assert event_count(services.engine, user_id, AuthEventType.LOGOUT) == 1
        assert active_tokens(services.engine, user_id) == []

    def test_a_user_deactivated_during_a_burst_of_requests_never_causes_a_server_error(
        self, services: Services
    ) -> None:
        user_id = seed_user(services.engine)
        session = sign_in(services, "priya.shah@vnsgu.ac.in")

        results = run_concurrently(
            *[partial(services.auth.authenticate, session.access_token)] * 20,
            partial(services.users.update_user, actor_id=None, user_id=user_id, is_active=False),
        )

        for outcome in results[:20]:
            assert isinstance(outcome, User | NotAuthenticatedError)
        with pytest.raises(NotAuthenticatedError):
            services.auth.authenticate(session.access_token)


class TestPasswordRaces:
    def test_two_simultaneous_password_changes_let_exactly_one_win(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            sign_in(services, email)

            results = run_concurrently(
                partial(services.auth.change_password, user_id, PASSWORD, NEW_ONE),
                partial(services.auth.change_password, user_id, PASSWORD, NEW_TWO),
            )

            assert len(successes_of(results)) == 1
            (loser,) = errors_of(results)
            assert isinstance(loser, InvalidCurrentPasswordError)
            winner_password = NEW_ONE if results[0] is not loser else NEW_TWO
            stored = load_user(services.engine, user_id).password_hash
            assert services.hasher.verify(winner_password, stored)

    def test_a_password_change_racing_a_login_with_the_old_password_leaves_no_old_session(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)
            sign_in(services, email)
            old_family = {t.family_id for t in active_tokens(services.engine, user_id)}

            results = run_concurrently(
                partial(services.auth.login, email, PASSWORD),
                partial(services.auth.change_password, user_id, PASSWORD, NEW_ONE),
            )

            survivors = {t.family_id for t in active_tokens(services.engine, user_id)}
            assert len(survivors) <= 1
            assert not survivors & old_family
            assert any(r.user.id == user_id for r in sessions_in(results))

    def test_a_reset_racing_a_login_with_the_old_password_leaves_no_session(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)

            results = run_concurrently(
                partial(services.auth.login, email, PASSWORD),
                partial(
                    services.users.reset_password,
                    actor_id=None,
                    user_id=user_id,
                    new_password=NEW_ONE,
                ),
            )

            assert active_tokens(services.engine, user_id) == []
            for result in sessions_in(results):
                assert_session_is_dead(services, result)

    def test_a_deactivation_racing_a_login_leaves_no_session(self, services: Services) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(services.engine, email)

            results = run_concurrently(
                partial(services.auth.login, email, PASSWORD),
                partial(
                    services.users.update_user, actor_id=None, user_id=user_id, is_active=False
                ),
            )

            assert active_tokens(services.engine, user_id) == []
            for result in sessions_in(results):
                assert_session_is_dead(services, result)
                with pytest.raises(NotAuthenticatedError):
                    services.auth.authenticate(result.access_token)


class TestUserManagementRaces:
    def test_two_admins_creating_the_same_email_produce_one_user_and_one_conflict(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            email = f"new{number}@vnsgu.ac.in"
            create = partial(
                services.users.create_user, actor_id=None, email=email, password=PASSWORD
            )

            results = run_concurrently(create, create)

            assert len(successes_of(results)) == 1
            assert all(isinstance(e, EmailTakenError) for e in errors_of(results))
            with Session(services.engine) as session:
                assert (
                    session.scalar(
                        select(func.count()).select_from(User).where(User.email == email)
                    )
                    == 1
                )

    def test_ten_parallel_creates_of_one_email_give_nine_conflicts_and_never_a_server_error(
        self, services: Services
    ) -> None:
        create = partial(
            services.users.create_user,
            actor_id=None,
            email="shared@vnsgu.ac.in",
            password=PASSWORD,
        )

        results = run_concurrently(*[create] * 10)

        assert len(successes_of(results)) == 1
        assert all(isinstance(e, EmailTakenError) for e in errors_of(results))

    def test_fifty_parallel_creates_of_different_emails_all_succeed(
        self, services: Services
    ) -> None:
        results = run_concurrently(
            *[
                partial(
                    services.users.create_user,
                    actor_id=None,
                    email=f"student{n}@vnsgu.ac.in",
                    password=PASSWORD,
                )
                for n in range(50)
            ]
        )

        assert errors_of(results) == []
        with Session(services.engine) as session:
            assert session.scalar(select(func.count()).select_from(User)) == 50

    @pytest.mark.parametrize("change", [{"is_active": False}, {"role": UserRole.USER}])
    def test_two_admins_removing_each_other_at_once_always_leave_one_active_admin(
        self, services: Services, change: dict[str, Any]
    ) -> None:
        for number in range(ROUNDS):
            clear_users(services.engine)
            first = seed_user(services.engine, f"first{number}@vnsgu.ac.in", role="admin")
            second = seed_user(services.engine, f"second{number}@vnsgu.ac.in", role="admin")

            results = run_concurrently(
                partial(services.users.update_user, actor_id=first, user_id=second, **change),
                partial(services.users.update_user, actor_id=second, user_id=first, **change),
            )

            assert len(successes_of(results)) == 1
            (loser,) = errors_of(results)
            assert isinstance(loser, LastAdminError)
            assert count_active_admins(services.engine) == 1

    def test_two_users_being_given_the_same_new_email_at_once_one_wins(
        self, services: Services
    ) -> None:
        for number in range(ROUNDS):
            one = seed_user(services.engine, f"one{number}@vnsgu.ac.in")
            two = seed_user(services.engine, f"two{number}@vnsgu.ac.in")
            target = f"shared{number}@vnsgu.ac.in"

            results = run_concurrently(
                partial(services.users.update_user, actor_id=None, user_id=one, email=target),
                partial(services.users.update_user, actor_id=None, user_id=two, email=target),
            )

            assert len(successes_of(results)) == 1
            assert all(isinstance(e, EmailTakenError) for e in errors_of(results))


class TestBootstrapRace:
    def test_two_simultaneous_runs_create_one_admin_and_one_clean_failure(
        self, services: Services, migrated_engine: Engine
    ) -> None:
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        def run_script() -> int:
            return create_admin_main(
                ["--email", "meera.iyer@vnsgu.ac.in"],
                read_password=lambda prompt: PASSWORD,
                is_interactive=lambda: True,
                write=lambda text: None,
                environ={},
                unit_of_work=unit_of_work,
                hasher=SpyPasswordHasher(),
                clock=real_clock,
            )

        results = run_concurrently(run_script, run_script)

        assert sorted(r for r in results if isinstance(r, int)) == [0, 1]
        with Session(migrated_engine) as session:
            assert session.scalar(select(func.count()).select_from(User)) == 1
