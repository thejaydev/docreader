import uuid

import pytest
from sqlalchemy import Engine

from app.repositories.unit_of_work import sql_unit_of_work_factory
from app.services.chats import ChatService
from app.services.projects import ProjectDefaults, ProjectService
from app.services.stats import StatsService
from tests.integration.support import real_clock, seed_user

pytestmark = pytest.mark.integration

DEFAULTS = ProjectDefaults(chunk_size=800, chunk_overlap=120, top_k=4, temperature=0.1)


def test_the_database_counts_only_what_is_still_there(migrated_engine: Engine) -> None:
    unit_of_work = sql_unit_of_work_factory(migrated_engine)
    projects = ProjectService(unit_of_work, DEFAULTS, real_clock)
    chats = ChatService(unit_of_work, real_clock)
    owner: uuid.UUID = seed_user(migrated_engine)
    kept, dropped = (
        projects.create_project(owner_id=owner, name=name, settings=DEFAULTS).id
        for name in ("Monsoon", "Erosion")
    )
    chats.create_chat(owner_id=owner, project_id=kept)
    chats.create_chat(owner_id=owner, project_id=dropped)
    projects.delete_project(owner_id=owner, project_id=dropped)

    counted = StatsService(unit_of_work).count_for(owner)

    assert (counted.projects, counted.documents, counted.chat_sessions) == (1, 0, 1)
