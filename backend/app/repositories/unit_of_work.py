from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy import Engine
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from app.core.errors import DatabaseUnavailableError
from app.repositories.sql_auth import (
    SqlAuthEventRepository,
    SqlPasswordResetTokenRepository,
    SqlPendingRegistrationRepository,
    SqlRefreshTokenRepository,
    SqlUserRepository,
)
from app.repositories.sql_chats import SqlChatRepository
from app.repositories.sql_documents import SqlDocumentRepository, SqlJobRepository
from app.repositories.sql_graph import SqlGraphRepository
from app.repositories.sql_messages import SqlMessageRepository
from app.repositories.sql_projects import SqlProjectRepository


class SqlUnitOfWork:
    """One PostgreSQL transaction shared by the user, token and audit repositories."""

    users: SqlUserRepository
    refresh_tokens: SqlRefreshTokenRepository
    password_resets: SqlPasswordResetTokenRepository
    pending_registrations: SqlPendingRegistrationRepository
    events: SqlAuthEventRepository
    projects: SqlProjectRepository
    chats: SqlChatRepository
    messages: SqlMessageRepository
    documents: SqlDocumentRepository
    jobs: SqlJobRepository
    graphs: SqlGraphRepository

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._session: Session | None = None
        self._committed = False

    def __enter__(self) -> Self:
        # expire_on_commit stays off so rows returned to callers remain readable afterwards.
        self._session = Session(self._engine, expire_on_commit=False)
        self.users = SqlUserRepository(self._session)
        self.refresh_tokens = SqlRefreshTokenRepository(self._session)
        self.password_resets = SqlPasswordResetTokenRepository(self._session)
        self.pending_registrations = SqlPendingRegistrationRepository(self._session)
        self.events = SqlAuthEventRepository(self._session)
        self.projects = SqlProjectRepository(self._session)
        self.chats = SqlChatRepository(self._session)
        self.messages = SqlMessageRepository(self._session)
        self.documents = SqlDocumentRepository(self._session)
        self.jobs = SqlJobRepository(self._session)
        self.graphs = SqlGraphRepository(self._session)
        return self

    def commit(self) -> None:
        assert self._session is not None  # noqa: S101  (commit is only called inside the block)
        self._session.commit()
        self._committed = True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        assert self._session is not None  # noqa: S101
        try:
            if exc_type is not None:
                self._session.rollback()
        finally:
            # close() also rolls back anything uncommitted, without expiring loaded rows.
            self._session.close()
        if isinstance(exc, OperationalError | InterfaceError):
            raise DatabaseUnavailableError("The database could not be reached.") from exc


def sql_unit_of_work_factory(engine: Engine) -> Callable[[], SqlUnitOfWork]:
    def new_unit_of_work() -> SqlUnitOfWork:
        return SqlUnitOfWork(engine)

    return new_unit_of_work
