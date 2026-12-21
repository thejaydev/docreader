"""Generated answers in evaluation runs.

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "eval_runs",
        sa.Column("with_answers", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("eval_runs", "with_answers", server_default=None)
    op.add_column("eval_runs", sa.Column("answer_model", sa.String(length=255), nullable=True))
    op.add_column("eval_results", sa.Column("answer", sa.Text(), nullable=True))
    op.add_column("eval_results", sa.Column("cited_pages", postgresql.JSONB(), nullable=True))
    op.add_column("eval_results", sa.Column("citations_valid", sa.Boolean(), nullable=True))
    op.add_column("eval_results", sa.Column("seconds", sa.Float(), nullable=True))


def downgrade() -> None:
    for column in ("seconds", "citations_valid", "cited_pages", "answer"):
        op.drop_column("eval_results", column)
    op.drop_column("eval_runs", "answer_model")
    op.drop_column("eval_runs", "with_answers")
