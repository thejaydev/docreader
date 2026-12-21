import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, create_engine, delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import AuthEvent, RefreshToken, User
from app.evaluation import models as evaluation_models  # noqa: F401
from tests.integration.support import migrate_config

pytestmark = pytest.mark.integration

ARGON2_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHRzb21l$RdescudvJCsgt3ub+b+dWRWJTmaaJObG"
TOKEN_HASH = "9f2b6c1d4e8a73b05c9d1e2f4a6b8c0d3e5f7a9b1c3d5e7f9a1b3c5d7e9f1a3b"
AUTH_TABLES = {"users", "refresh_tokens", "auth_events"}


@pytest.fixture
def engine(temporary_database_url: str) -> Iterator[Engine]:
    command.upgrade(migrate_config(temporary_database_url), "head")
    database = create_engine(temporary_database_url)
    yield database
    database.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as open_session:
        yield open_session


def make_user(email: str = "priya.shah@vnsgu.ac.in", role: str = "user") -> User:
    return User(email=email, password_hash=ARGON2_HASH, role=role)


def make_token(user_id: uuid.UUID, token_hash: str = TOKEN_HASH) -> RefreshToken:
    return RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        family_id=uuid.uuid4(),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )


def test_migration_creates_the_auth_tables_and_downgrade_removes_them(
    temporary_database_url: str,
) -> None:
    config = migrate_config(temporary_database_url)
    database = create_engine(temporary_database_url)

    command.upgrade(config, "head")
    assert AUTH_TABLES.issubset(inspect(database).get_table_names())

    command.downgrade(config, "0001")
    assert not AUTH_TABLES & set(inspect(database).get_table_names())
    database.dispose()


def test_the_models_and_the_migration_describe_the_same_schema(engine: Engine) -> None:
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == []


def test_a_new_user_gets_safe_defaults(session: Session) -> None:
    user = make_user()
    session.add(user)
    session.commit()

    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.must_change_password is False
    assert user.failed_login_count == 0
    assert user.locked_until is None
    assert user.created_at <= datetime.now(UTC)
    assert user.password_changed_at is not None


def test_the_same_email_cannot_be_registered_twice(session: Session) -> None:
    session.add(make_user())
    session.commit()

    session.add(make_user())
    with pytest.raises(IntegrityError, match="uq_users_email"):
        session.commit()


def test_an_email_with_capital_letters_is_refused_by_the_database(session: Session) -> None:
    session.add(make_user(email="Priya.Shah@vnsgu.ac.in"))

    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        session.commit()


def test_an_unknown_role_is_refused_by_the_database(session: Session) -> None:
    session.add(make_user(role="superuser"))

    with pytest.raises(IntegrityError, match="ck_users_role_valid"):
        session.commit()


def test_a_negative_failed_login_count_is_refused_by_the_database(session: Session) -> None:
    user = make_user()
    user.failed_login_count = -1
    session.add(user)

    with pytest.raises(IntegrityError, match="ck_users_failed_login_count_non_negative"):
        session.commit()


def test_deleting_a_user_removes_their_refresh_tokens(session: Session) -> None:
    user = make_user()
    session.add(user)
    session.commit()
    session.add(make_token(user.id))
    session.commit()

    session.execute(delete(User).where(User.id == user.id))
    session.commit()

    assert session.scalar(select(func.count()).select_from(RefreshToken)) == 0


def test_a_refresh_token_hash_is_unique(session: Session) -> None:
    user = make_user()
    session.add(user)
    session.commit()
    session.add(make_token(user.id))
    session.commit()

    session.add(make_token(user.id))
    with pytest.raises(IntegrityError, match="uq_refresh_tokens_token_hash"):
        session.commit()


def test_a_refresh_token_must_belong_to_an_existing_user(session: Session) -> None:
    session.add(make_token(uuid.uuid4()))

    with pytest.raises(IntegrityError, match="fk_refresh_tokens_user_id_users"):
        session.commit()


def test_audit_events_survive_the_deletion_of_their_user(session: Session) -> None:
    user = make_user()
    session.add(user)
    session.commit()
    session.add(
        AuthEvent(
            user_id=user.id,
            event_type="login_failed",
            ip_address="10.4.2.17",
            trace_id="0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f",
            detail={"failed_login_count": 3},
        )
    )
    session.commit()

    session.execute(delete(User).where(User.id == user.id))
    session.commit()

    event = session.scalars(select(AuthEvent)).one()
    assert event.user_id is None
    assert event.detail == {"failed_login_count": 3}
    assert event.created_at is not None
