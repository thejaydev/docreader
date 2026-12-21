"""Password reset and registration on real Postgres: the table, and the races between callers."""

import uuid
from functools import partial

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import InvalidResetTokenError, InvalidVerificationCodeError
from app.db.models import PasswordResetToken, PendingRegistration, User
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.password_reset import PasswordResetService
from app.services.registration import RegistrationService
from tests.fakes.auth import FAST_HASHER, PASSWORD, SpyPasswordHasher
from tests.integration.support import (
    build_services,
    clear_users,
    errors_of,
    load_user,
    real_clock,
    run_concurrently,
    seed_user,
    successes_of,
)

pytestmark = pytest.mark.integration

EMAIL = "priya.shah@vnsgu.ac.in"
NEW_ONE = "River-Stone-19-Morning-A!"
NEW_TWO = "River-Stone-19-Morning-B!"
TOKEN_HASH = "7c1d9e2f4a6b8c0d3e5f7a9b1c3d5e7f9a1b3c5d7e9f1a3b5c7d9e1f3a5b7c9d"
ROUNDS = 8


@pytest.fixture
def registration(real_settings: Settings, migrated_engine: Engine) -> RegistrationService:
    settings = real_settings.model_copy(
        update={
            "allow_registration": True,
            "smtp_host": "smtp.vnsgu.example",
            "smtp_from_address": "no-reply@vnsgu.example",
            "public_app_url": "http://localhost:5173",
        }
    )
    services = build_services(settings, migrated_engine)
    return RegistrationService(
        settings=settings,
        unit_of_work=sql_unit_of_work_factory(migrated_engine),
        hasher=SpyPasswordHasher(),
        auth=services.auth,
        clock=real_clock,
    )


@pytest.fixture
def reset(real_settings: Settings, migrated_engine: Engine) -> PasswordResetService:
    settings = real_settings.model_copy(
        update={
            "smtp_host": "smtp.vnsgu.example",
            "smtp_from_address": "no-reply@vnsgu.example",
            "public_app_url": "http://localhost:5173",
        }
    )
    return PasswordResetService(
        settings=settings,
        unit_of_work=sql_unit_of_work_factory(migrated_engine),
        hasher=SpyPasswordHasher(),
        clock=real_clock,
    )


def token_of(service: PasswordResetService, email: str) -> str:
    message = service.request(email)
    assert message is not None
    return message.link.split("#token=", 1)[1]


def clear_pending(engine: Engine) -> None:
    with Session(engine) as session:
        session.execute(delete(PendingRegistration))
        session.commit()


def unused_tokens(engine: Engine, user_id: uuid.UUID) -> int:
    with Session(engine) as session:
        return (
            session.scalar(
                select(func.count())
                .select_from(PasswordResetToken)
                .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
            )
            or 0
        )


class TestTable:
    def test_a_token_hash_can_only_exist_once(self, migrated_engine: Engine) -> None:
        user_id = seed_user(migrated_engine)
        with Session(migrated_engine) as session:
            session.add(
                PasswordResetToken(user_id=user_id, token_hash=TOKEN_HASH, expires_at=real_clock())
            )
            session.commit()
            session.add(
                PasswordResetToken(user_id=user_id, token_hash=TOKEN_HASH, expires_at=real_clock())
            )
            with pytest.raises(IntegrityError):
                session.commit()

    def test_tokens_disappear_with_their_user(self, migrated_engine: Engine) -> None:
        user_id = seed_user(migrated_engine)
        with Session(migrated_engine) as session:
            session.add(
                PasswordResetToken(user_id=user_id, token_hash=TOKEN_HASH, expires_at=real_clock())
            )
            session.commit()
            session.delete(session.get(User, user_id))
            session.commit()
            count = session.scalar(select(func.count()).select_from(PasswordResetToken))

        assert count == 0


class TestPendingRegistrationTable:
    def test_an_address_can_only_be_pending_once(self, migrated_engine: Engine) -> None:
        with Session(migrated_engine) as session:
            for _ in range(2):
                session.add(
                    PendingRegistration(
                        email="kavita.joshi@vnsgu.ac.in",
                        password_hash="x" * 20,
                        code_hash=TOKEN_HASH,
                        expires_at=real_clock(),
                        last_sent_at=real_clock(),
                    )
                )
            with pytest.raises(IntegrityError):
                session.commit()

    def test_the_address_must_be_lowercase(self, migrated_engine: Engine) -> None:
        with Session(migrated_engine) as session:
            session.add(
                PendingRegistration(
                    email="Kavita.Joshi@vnsgu.ac.in",
                    password_hash="x" * 20,
                    code_hash=TOKEN_HASH,
                    expires_at=real_clock(),
                    last_sent_at=real_clock(),
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()


class TestRequestAndComplete:
    def test_a_reset_changes_the_password_and_the_link_dies(
        self, reset: PasswordResetService, migrated_engine: Engine
    ) -> None:
        user_id = seed_user(migrated_engine, EMAIL, PASSWORD)
        token = token_of(reset, EMAIL)

        reset.complete(token, NEW_ONE)

        user = load_user(migrated_engine, user_id)
        assert FAST_HASHER.verify(NEW_ONE, user.password_hash)
        with pytest.raises(InvalidResetTokenError):
            reset.complete(token, NEW_TWO)


class TestRaces:
    def test_two_callers_using_one_link_never_both_succeed(
        self, reset: PasswordResetService, migrated_engine: Engine
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(migrated_engine, email, PASSWORD)
            token = token_of(reset, email)

            results = run_concurrently(
                partial(reset.complete, token, NEW_ONE),
                partial(reset.complete, token, NEW_TWO),
            )

            assert len(successes_of(results)) == 1
            [error] = errors_of(results)
            assert isinstance(error, InvalidResetTokenError)
            user = load_user(migrated_engine, user_id)
            winner = NEW_ONE if FAST_HASHER.verify(NEW_ONE, user.password_hash) else NEW_TWO
            assert FAST_HASHER.verify(winner, user.password_hash)
            assert unused_tokens(migrated_engine, user_id) == 0

    def test_simultaneous_requests_leave_exactly_one_live_link(
        self, reset: PasswordResetService, migrated_engine: Engine
    ) -> None:
        for number in range(ROUNDS):
            email = f"student{number}@vnsgu.ac.in"
            user_id = seed_user(migrated_engine, email, PASSWORD)

            results = run_concurrently(*[partial(reset.request, email)] * 6)

            assert errors_of(results) == []
            assert unused_tokens(migrated_engine, user_id) == 1

    def test_two_callers_entering_the_right_code_never_both_create_the_account(
        self, registration: RegistrationService, migrated_engine: Engine
    ) -> None:
        for number in range(ROUNDS):
            clear_users(migrated_engine)
            email = f"new{number}@vnsgu.ac.in"
            started = registration.start(email, NEW_ONE)
            assert started.message is not None
            code = started.message.code

            results = run_concurrently(*[partial(registration.verify, email, code)] * 4)

            assert len(successes_of(results)) == 1
            assert all(isinstance(e, InvalidVerificationCodeError) for e in errors_of(results))
            with Session(migrated_engine) as session:
                assert session.scalar(select(func.count()).select_from(User)) == 1
                assert session.scalar(select(func.count()).select_from(PendingRegistration)) == 0

    def test_parallel_wrong_guesses_cancel_the_sign_up_and_none_succeeds(
        self, registration: RegistrationService, migrated_engine: Engine
    ) -> None:
        for number in range(ROUNDS):
            clear_users(migrated_engine)
            email = f"guess{number}@vnsgu.ac.in"
            started = registration.start(email, NEW_ONE)
            assert started.message is not None
            right = started.message.code
            wrong = "000000" if right != "000000" else "111111"

            results = run_concurrently(*[partial(registration.verify, email, wrong)] * 12)

            assert successes_of(results) == []
            with Session(migrated_engine) as session:
                assert session.scalar(select(func.count()).select_from(PendingRegistration)) == 0
            with pytest.raises(InvalidVerificationCodeError):
                registration.verify(email, right)

    def test_simultaneous_sign_ups_for_one_address_leave_one_pending_row_and_one_code(
        self, registration: RegistrationService, migrated_engine: Engine
    ) -> None:
        for number in range(ROUNDS):
            clear_users(migrated_engine)
            clear_pending(migrated_engine)
            email = f"same{number}@vnsgu.ac.in"

            results = run_concurrently(*[partial(registration.start, email, NEW_ONE)] * 5)

            assert errors_of(results) == []
            with Session(migrated_engine) as session:
                assert session.scalar(select(func.count()).select_from(PendingRegistration)) == 1
            sent = [r for r in successes_of(results) if getattr(r, "message", None) is not None]
            assert len(sent) == 1
