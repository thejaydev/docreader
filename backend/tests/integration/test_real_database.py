import pytest
from alembic import command
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.core.errors import DatabaseUnavailableError
from app.db.database import Database
from app.main import create_app
from tests.integration.support import api_login_headers, migrate_config, seed_user

pytestmark = pytest.mark.integration


def test_real_database_answers_a_ping(temporary_database_url: str) -> None:
    database = Database(temporary_database_url)

    database.ping()
    database.close()


def test_a_rejected_credential_is_reported_without_leaking_it(temporary_database_url: str) -> None:
    rejected_credential = "Xk9-not-the-password"
    broken_url = (
        make_url(temporary_database_url)
        .set(password=rejected_credential)
        .render_as_string(hide_password=False)
    )
    database = Database(broken_url)

    with pytest.raises(DatabaseUnavailableError) as raised:
        database.ping()

    assert rejected_credential not in str(raised.value)
    database.close()


def test_baseline_migration_applies_and_reverses(temporary_database_url: str) -> None:
    config = migrate_config(temporary_database_url)
    database = Database(temporary_database_url)

    assert database.current_revision() is None
    command.upgrade(config, "head")
    assert database.current_revision() == database.head_revision()
    command.downgrade(config, "base")
    assert database.current_revision() is None
    database.close()


def test_readiness_reports_the_real_database_after_migrating(
    real_settings: Settings, temporary_database_url: str
) -> None:
    command.upgrade(migrate_config(temporary_database_url), "head")
    settings = real_settings.model_copy(update={"database_url": SecretStr(temporary_database_url)})

    seed_user(create_engine(temporary_database_url), "meera.iyer@vnsgu.ac.in")
    with TestClient(create_app(settings)) as client:
        headers = api_login_headers(client, "meera.iyer@vnsgu.ac.in")
        report = client.get("/api/v1/health/ready", headers=headers).json()

    database_check = next(check for check in report["checks"] if check["name"] == "database")
    assert database_check["status"] == "pass"
