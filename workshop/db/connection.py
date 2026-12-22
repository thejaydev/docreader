"""Connect to the workshop database. The address comes from the environment, never from the code."""

import os

import psycopg
from psycopg.rows import dict_row

from rag.config import load_environment


def database_url() -> str:
    """Read WORKSHOP_DATABASE_URL (set it in workshop/.env). It holds the password, so it is never printed."""
    load_environment()
    url = os.getenv("WORKSHOP_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "WORKSHOP_DATABASE_URL is not set. Copy .env.example to .env and fill it in "
            "(postgresql://USER:PASSWORD@localhost:PORT/workshop)."
        )
    # The DocReader backend writes the address as "postgresql+psycopg://..." (the SQLAlchemy style).
    # The psycopg driver wants plain "postgresql://", so accept both.
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def connect() -> psycopg.Connection:
    """Open a connection. Rows come back as dictionaries. Use it as:  with connect() as connection: ..."""
    return psycopg.connect(database_url(), row_factory=dict_row)
