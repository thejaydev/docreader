"""Create the workshop database (if missing) and its tables. Run once:  python -m db.setup

The database is a SEPARATE one inside your existing PostgreSQL, so it never touches the DocReader tables.
"""

from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from db.connection import connect, database_url

SCHEMA_FILE = Path(__file__).parent / "schema.sql"


def create_database_if_missing() -> str:
    """Connect to the server's maintenance database and create the workshop database if it is not there."""
    settings = conninfo_to_dict(database_url())
    name = settings["dbname"]
    # CREATE DATABASE cannot run inside a transaction, hence autocommit.
    with psycopg.connect(make_conninfo(database_url(), dbname="postgres"), autocommit=True) as server:
        exists = server.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if not exists:
            server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return name


def create_tables() -> None:
    """Run schema.sql. Every statement uses IF NOT EXISTS, so running it twice changes nothing."""
    with connect() as connection:
        connection.execute(SCHEMA_FILE.read_text())


if __name__ == "__main__":
    name = create_database_if_missing()
    create_tables()
    print(f"database '{name}' is ready")
