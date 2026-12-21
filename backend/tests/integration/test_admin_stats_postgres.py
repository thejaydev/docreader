import pytest
from sqlalchemy import Engine

from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.stats import StatsService
from tests.integration.support import seed_user

pytestmark = pytest.mark.integration


def test_the_database_counts_accounts_by_state_and_role(migrated_engine: Engine) -> None:
    stats = StatsService(sql_unit_of_work_factory(migrated_engine))
    before = stats.totals()
    seed_user(migrated_engine, "meera.iyer@vnsgu.ac.in")

    after = stats.totals()

    assert (after.users, after.active_users) == (before.users + 1, before.active_users + 1)
    assert (after.admins, after.documents) == (before.admins, before.documents)
