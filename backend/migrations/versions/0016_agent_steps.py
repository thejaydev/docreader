"""The steps an agentic answer took.

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("chat_messages", "eval_results")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column("steps", postgresql.JSONB(), nullable=False, server_default="[]"),
        )
        op.alter_column(table, "steps", server_default=None)


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "steps")
