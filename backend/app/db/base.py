from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Fixed constraint names so migrations and models always agree on them.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Parent of every ORM model; Alembic reads its metadata to compare against the database."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
