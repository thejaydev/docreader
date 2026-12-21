from pathlib import Path
from typing import Protocol

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import DatabaseUnavailableError, MigrationScriptsMissingError
from app.repositories.protocols import AuthUnitOfWork
from app.repositories.unit_of_work import SqlUnitOfWork

BACKEND_DIR = Path(__file__).resolve().parents[2]


def alembic_config() -> Config:
    """Alembic settings with absolute paths, so it works from any working directory."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


class DatabaseServer(Protocol):
    """What the rest of the app needs from the database; swap in a fake for tests."""

    def ping(self) -> None: ...

    def current_revision(self) -> str | None: ...

    def head_revision(self) -> str: ...

    def unit_of_work(self) -> AuthUnitOfWork: ...

    def close(self) -> None: ...


class Database:
    def __init__(self, database_url: str) -> None:
        self._engine = create_engine(database_url, pool_pre_ping=True)

    @property
    def engine(self) -> Engine:
        return self._engine

    def ping(self) -> None:
        """Run a trivial query to prove the database answers."""
        try:
            with self._engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as error:
            raise DatabaseUnavailableError("Could not reach the database.") from error

    def current_revision(self) -> str | None:
        """The migration the database is at, or None if none has been applied."""
        try:
            with self._engine.connect() as connection:
                return MigrationContext.configure(connection).get_current_revision()
        except SQLAlchemyError as error:
            raise DatabaseUnavailableError("Could not read the database schema version.") from error

    def head_revision(self) -> str:
        """The newest migration in the repository."""
        head = ScriptDirectory.from_config(alembic_config()).get_current_head()
        if head is None:
            raise MigrationScriptsMissingError("No migration revisions found in migrations/.")
        return head

    def unit_of_work(self) -> SqlUnitOfWork:
        """A new transaction for the auth repositories."""
        return SqlUnitOfWork(self._engine)

    def close(self) -> None:
        self._engine.dispose()
