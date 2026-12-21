import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import AccessTokenCodec
from app.db.database import alembic_config
from app.db.models import RefreshToken, User
from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.auth import AuthService
from app.services.users import UserService
from tests.fakes.auth import FAST_HASHER, PASSWORD, SpyPasswordHasher


def migrate_config(database_url: str) -> Config:
    """Alembic settings that point at one specific database instead of the .env value."""
    config = alembic_config()
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def real_clock() -> datetime:
    return datetime.now(UTC)


@dataclass
class Services:
    auth: AuthService
    users: UserService
    hasher: SpyPasswordHasher
    engine: Engine


def build_services(settings: Settings, engine: Engine) -> Services:
    """The real services on real Postgres, with cheap hashing so many threads stay fast."""
    hasher = SpyPasswordHasher()
    unit_of_work = sql_unit_of_work_factory(engine)
    codec = AccessTokenCodec(
        secret=settings.jwt_secret.get_secret_value(),
        ttl_seconds=settings.access_token_minutes * 60,
    )
    return Services(
        auth=AuthService(
            settings=settings,
            unit_of_work=unit_of_work,
            hasher=hasher,
            codec=codec,
            clock=real_clock,
        ),
        users=UserService(unit_of_work=unit_of_work, hasher=hasher, clock=real_clock),
        hasher=hasher,
        engine=engine,
    )


def seed_user(
    engine: Engine,
    email: str = "priya.shah@vnsgu.ac.in",
    password: str = PASSWORD,
    *,
    role: str = "user",
    **fields: Any,
) -> uuid.UUID:
    now = real_clock()
    user_id = uuid.uuid4()
    values: dict[str, Any] = {
        "id": user_id,
        "email": email,
        "password_hash": FAST_HASHER.hash(password),
        "role": role,
        "is_active": True,
        "must_change_password": False,
        "failed_login_count": 0,
        "password_changed_at": now,
        "created_at": now,
    }
    values.update(fields)
    with Session(engine) as session:
        session.add(User(**values))
        session.commit()
    return user_id


def load_user(engine: Engine, user_id: uuid.UUID) -> User:
    with Session(engine) as session:
        user = session.get(User, user_id)
        assert user is not None
        session.expunge(user)
        return user


def active_tokens(engine: Engine, user_id: uuid.UUID) -> list[RefreshToken]:
    with Session(engine) as session:
        rows = session.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > real_clock(),
            )
        ).all()
        session.expunge_all()
        return list(rows)


def clear_users(engine: Engine) -> None:
    """Remove every account, so a round of a race test starts from a known population."""
    with Session(engine) as session:
        session.execute(delete(User))
        session.commit()


def count_active_admins(engine: Engine) -> int:
    with Session(engine) as session:
        return len(
            session.scalars(
                select(User).where(User.role == "admin", User.is_active.is_(True))
            ).all()
        )


def run_concurrently(*tasks: Callable[[], object]) -> list[object]:
    """Release every task at the same instant and collect each result or exception."""
    barrier = threading.Barrier(len(tasks))
    results: list[object] = [None] * len(tasks)

    def runner(index: int, task: Callable[[], object]) -> None:
        barrier.wait()
        try:
            results[index] = task()
        except BaseException as error:
            results[index] = error

    threads = [threading.Thread(target=runner, args=(i, t)) for i, t in enumerate(tasks)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


def errors_of(results: list[object]) -> list[BaseException]:
    return [r for r in results if isinstance(r, BaseException)]


def successes_of(results: list[object]) -> list[object]:
    return [r for r in results if not isinstance(r, BaseException)]


def api_login_headers(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    """Log in through the real endpoint and return the Authorization header it earns."""
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
