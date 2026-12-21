import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.core.config import Settings, load_settings
from app.core.errors import ConfigurationError
from tests.integration.support import migrate_config
from tests.support import VALID_ENV

AUTH_ENV_NAMES = (
    "JWT_SECRET",
    "ACCESS_TOKEN_MINUTES",
    "REFRESH_TOKEN_DAYS",
    "SESSION_MAX_DAYS",
    "REFRESH_REUSE_GRACE_SECONDS",
    "LOGIN_MAX_FAILURES",
    "LOCKOUT_MINUTES",
    "COOKIE_SECURE",
    "CORS_ALLOWED_ORIGINS",
    "LOGIN_RATE_LIMIT_PER_MINUTE",
    "REFRESH_RATE_LIMIT_PER_MINUTE",
    "TRUST_PROXY_HEADERS",
)


@pytest.fixture
def real_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Real environment or .env settings, with test defaults for the auth values if unset."""
    for name in AUTH_ENV_NAMES:
        if not os.environ.get(name):
            monkeypatch.setenv(name, VALID_ENV[name])
    try:
        return load_settings()
    except ConfigurationError as error:
        pytest.skip(f"No usable settings (copy .env.example to .env): {error}")


@pytest.fixture
def temporary_database_url(real_settings: Settings) -> Iterator[str]:
    """A throwaway database on the real server, so migration tests never touch dev data."""
    server_url = real_settings.database_url.get_secret_value()
    name = f"docreader_test_{uuid.uuid4().hex[:8]}"
    admin = create_engine(server_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError as error:
        admin.dispose()
        pytest.skip(
            f"Postgres is not reachable (run `docker compose up -d`): {type(error).__name__}"
        )
    url = make_url(server_url).set(database=name).render_as_string(hide_password=False)
    yield url
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def migrated_engine(temporary_database_url: str) -> Iterator[Engine]:
    """A fresh database at the latest migration, with a pool big enough for many threads."""
    command.upgrade(migrate_config(temporary_database_url), "head")
    engine = create_engine(temporary_database_url, pool_size=20, max_overflow=60)
    yield engine
    engine.dispose()
