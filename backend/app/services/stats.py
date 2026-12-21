import uuid
from dataclasses import dataclass

from app.repositories.protocols import UnitOfWorkFactory


@dataclass(frozen=True)
class WorkspaceStats:
    projects: int
    documents: int
    chat_sessions: int


@dataclass(frozen=True)
class AdminTotals:
    users: int
    active_users: int
    admins: int
    documents: int


class StatsService:
    def __init__(self, unit_of_work: UnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    def count_for(self, owner_id: uuid.UUID) -> WorkspaceStats:
        """What the user can still see: nothing from deleted projects."""
        with self._unit_of_work() as uow:
            return WorkspaceStats(
                projects=uow.projects.count_live(owner_id),
                documents=uow.documents.count_in_live_projects(owner_id),
                chat_sessions=uow.chats.count_live(owner_id),
            )

    def totals(self) -> AdminTotals:
        """Numbers across every account, for administrators."""
        with self._unit_of_work() as uow:
            return AdminTotals(
                users=uow.users.count(),
                active_users=uow.users.count_active(),
                admins=uow.users.count_admins(),
                documents=uow.documents.count_all(),
            )
