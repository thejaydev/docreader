import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.errors import EmailTakenError
from app.db.models import AuthEvent, RefreshToken, User
from app.repositories.unit_of_work import sql_unit_of_work_factory
from tests.fakes.auth import FAST_HASHER, PASSWORD
from tests.integration.support import load_user, seed_user

pytestmark = pytest.mark.integration

THEN = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def new_user(email: str, role: str = "user", created_at: datetime = THEN, **fields: object) -> User:
    return User(
        id=uuid.uuid4(),
        email=email,
        password_hash=FAST_HASHER.hash(PASSWORD),
        role=role,
        is_active=True,
        must_change_password=False,
        failed_login_count=0,
        password_changed_at=created_at,
        created_at=created_at,
        **fields,
    )


def new_token(
    user_id: uuid.UUID, family_id: uuid.UUID, created_at: datetime = THEN
) -> RefreshToken:
    return RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        family_id=family_id,
        expires_at=created_at + timedelta(days=7),
        created_at=created_at,
    )


class TestUnitOfWork:
    def test_nothing_is_saved_unless_commit_is_called(self, migrated_engine: Engine) -> None:
        unit_of_work = sql_unit_of_work_factory(migrated_engine)
        user = new_user("priya.shah@vnsgu.ac.in")

        with unit_of_work() as uow:
            uow.users.add(user)

        with unit_of_work() as uow:
            assert uow.users.get_by_email("priya.shah@vnsgu.ac.in") is None

    def test_an_exception_inside_the_block_rolls_everything_back(
        self, migrated_engine: Engine
    ) -> None:
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        def fail_after_commit() -> None:
            with unit_of_work() as uow:
                uow.users.add(new_user("priya.shah@vnsgu.ac.in"))
                uow.commit()
                raise RuntimeError("after commit is fine")

        def fail_before_commit() -> None:
            with unit_of_work() as uow:
                uow.users.add(new_user("arjun.mehta@vnsgu.ac.in"))
                raise RuntimeError("before commit rolls back")

        with pytest.raises(RuntimeError):
            fail_after_commit()
        with pytest.raises(RuntimeError):
            fail_before_commit()

        with unit_of_work() as uow:
            assert uow.users.get_by_email("priya.shah@vnsgu.ac.in") is not None
            assert uow.users.get_by_email("arjun.mehta@vnsgu.ac.in") is None


class TestUsers:
    def test_a_user_can_be_saved_and_found_by_id_and_by_email(
        self, migrated_engine: Engine
    ) -> None:
        unit_of_work = sql_unit_of_work_factory(migrated_engine)
        user = new_user("priya.shah@vnsgu.ac.in")

        with unit_of_work() as uow:
            uow.users.add(user)
            uow.commit()

        with unit_of_work() as uow:
            assert uow.users.get(user.id).email == "priya.shah@vnsgu.ac.in"  # type: ignore[union-attr]
            assert uow.users.get_by_email("priya.shah@vnsgu.ac.in").id == user.id  # type: ignore[union-attr]
            assert uow.users.get(uuid.uuid4()) is None
            assert uow.users.get_by_email("nobody@vnsgu.ac.in") is None

    def test_a_duplicate_email_is_reported_as_email_taken_not_a_raw_database_error(
        self, migrated_engine: Engine
    ) -> None:
        seed_user(migrated_engine, "priya.shah@vnsgu.ac.in")
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        def register_again() -> None:
            with unit_of_work() as uow:
                uow.users.add(new_user("priya.shah@vnsgu.ac.in"))
                uow.commit()

        with pytest.raises(EmailTakenError):
            register_again()

    def test_changing_an_email_to_a_taken_one_is_reported_when_flushed(
        self, migrated_engine: Engine
    ) -> None:
        seed_user(migrated_engine, "priya.shah@vnsgu.ac.in")
        other = seed_user(migrated_engine, "arjun.mehta@vnsgu.ac.in")
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        def take_the_other_email() -> None:
            with unit_of_work() as uow:
                target = uow.users.get_for_update(other)
                assert target is not None
                target.email = "priya.shah@vnsgu.ac.in"
                uow.users.flush()

        with pytest.raises(EmailTakenError):
            take_the_other_email()

        assert load_user(migrated_engine, other).email == "arjun.mehta@vnsgu.ac.in"

    def test_pages_are_stable_even_when_everyone_was_created_at_the_same_instant(
        self, migrated_engine: Engine
    ) -> None:
        for number in range(11):
            seed_user(migrated_engine, f"student{number:02d}@vnsgu.ac.in", created_at=THEN)
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        with unit_of_work() as uow:
            pages = [uow.users.list_page(limit=4, offset=offset) for offset in (0, 4, 8)]
            total = uow.users.count()

        ids = [u.id for page in pages for u in page]
        assert total == 11
        assert len(ids) == len(set(ids)) == 11
        assert [len(p) for p in pages] == [4, 4, 3]

    def test_the_oldest_user_comes_first(self, migrated_engine: Engine) -> None:
        seed_user(migrated_engine, "late@vnsgu.ac.in", created_at=THEN + timedelta(days=1))
        seed_user(migrated_engine, "early@vnsgu.ac.in", created_at=THEN)
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        with unit_of_work() as uow:
            first = uow.users.list_page(limit=1, offset=0)[0]

        assert first.email == "early@vnsgu.ac.in"

    def test_only_active_admins_are_counted_as_admins(self, migrated_engine: Engine) -> None:
        seed_user(migrated_engine, "a@vnsgu.ac.in", role="admin")
        seed_user(migrated_engine, "b@vnsgu.ac.in", role="admin", is_active=False)
        seed_user(migrated_engine, "c@vnsgu.ac.in", role="user")
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        with unit_of_work() as uow:
            assert uow.users.count_active_admins_for_update() == 1

    def test_a_row_lock_makes_a_second_writer_wait_for_the_first_to_finish(
        self, migrated_engine: Engine
    ) -> None:
        user_id = seed_user(migrated_engine)
        unit_of_work = sql_unit_of_work_factory(migrated_engine)
        first_has_lock = threading.Event()
        waited: list[float] = []

        def holder() -> None:
            with unit_of_work() as uow:
                uow.users.get_for_update(user_id)
                first_has_lock.set()
                time.sleep(0.7)
                uow.commit()

        def waiter() -> None:
            first_has_lock.wait(5)
            started = time.perf_counter()
            with unit_of_work() as uow:
                uow.users.get_for_update(user_id)
                waited.append(time.perf_counter() - started)
                uow.commit()

        threads = [threading.Thread(target=holder), threading.Thread(target=waiter)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)

        assert waited
        assert waited[0] >= 0.5


class TestRefreshTokens:
    def test_a_token_is_found_by_its_hash(self, migrated_engine: Engine) -> None:
        user_id = seed_user(migrated_engine)
        token = new_token(user_id, uuid.uuid4())
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        with unit_of_work() as uow:
            uow.refresh_tokens.add(token)
            uow.commit()

        with unit_of_work() as uow:
            found = uow.refresh_tokens.get_by_hash_for_update(token.token_hash)
            assert found is not None
            assert found.id == token.id
            assert uow.refresh_tokens.get_by_hash_for_update("0" * 64) is None

    def test_revoking_a_family_only_touches_that_family_and_keeps_earlier_revocations(
        self, migrated_engine: Engine
    ) -> None:
        user_id = seed_user(migrated_engine)
        family, other_family = uuid.uuid4(), uuid.uuid4()
        earlier = THEN + timedelta(minutes=5)
        unit_of_work = sql_unit_of_work_factory(migrated_engine)
        already_revoked = new_token(user_id, family)
        already_revoked.revoked_at = earlier
        live, elsewhere = new_token(user_id, family), new_token(user_id, other_family)

        with unit_of_work() as uow:
            for token in (already_revoked, live, elsewhere):
                uow.refresh_tokens.add(token)
            uow.commit()
        with unit_of_work() as uow:
            uow.refresh_tokens.revoke_family(family, THEN + timedelta(hours=1))
            uow.commit()

        with Session(migrated_engine) as session:
            rows = {t.id: t for t in session.scalars(select(RefreshToken))}
        assert rows[already_revoked.id].revoked_at == earlier
        assert rows[live.id].revoked_at == THEN + timedelta(hours=1)
        assert rows[elsewhere.id].revoked_at is None

    def test_revoking_everything_for_a_user_returns_the_count_and_spares_others(
        self, migrated_engine: Engine
    ) -> None:
        mine = seed_user(migrated_engine, "priya.shah@vnsgu.ac.in")
        theirs = seed_user(migrated_engine, "arjun.mehta@vnsgu.ac.in")
        unit_of_work = sql_unit_of_work_factory(migrated_engine)
        with unit_of_work() as uow:
            for _ in range(3):
                uow.refresh_tokens.add(new_token(mine, uuid.uuid4()))
            uow.refresh_tokens.add(new_token(theirs, uuid.uuid4()))
            uow.commit()

        with unit_of_work() as uow:
            assert uow.refresh_tokens.revoke_all_for_user(mine, THEN) == 3
            uow.commit()

        with Session(migrated_engine) as session:
            revoked = {t.user_id for t in session.scalars(select(RefreshToken)) if t.revoked_at}
        assert revoked == {mine}

    def test_the_start_of_a_family_is_its_earliest_token(self, migrated_engine: Engine) -> None:
        user_id = seed_user(migrated_engine)
        family = uuid.uuid4()
        unit_of_work = sql_unit_of_work_factory(migrated_engine)
        with unit_of_work() as uow:
            uow.refresh_tokens.add(new_token(user_id, family, THEN + timedelta(days=3)))
            uow.refresh_tokens.add(new_token(user_id, family, THEN))
            uow.commit()

        with unit_of_work() as uow:
            assert uow.refresh_tokens.family_started_at(family) == THEN
            assert uow.refresh_tokens.family_started_at(uuid.uuid4()) is None


class TestEvents:
    def test_an_event_is_saved_with_its_detail(self, migrated_engine: Engine) -> None:
        user_id = seed_user(migrated_engine)
        unit_of_work = sql_unit_of_work_factory(migrated_engine)

        with unit_of_work() as uow:
            uow.events.add(
                AuthEvent(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    event_type="login_failed",
                    ip_address="203.0.113.24",
                    trace_id="0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f",
                    detail={"reason": "wrong_password"},
                    created_at=THEN,
                )
            )
            uow.commit()

        with Session(migrated_engine) as session:
            event = session.scalars(select(AuthEvent)).one()
        assert (event.user_id, event.detail, event.created_at) == (
            user_id,
            {"reason": "wrong_password"},
            THEN,
        )
