"""RAGAS scores in evaluation runs.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "eval_runs",
        sa.Column("with_ragas", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("eval_runs", "with_ragas", server_default=None)
    op.add_column("eval_runs", sa.Column("judge_model", sa.String(length=255), nullable=True))
    op.add_column(
        "eval_runs",
        sa.Column("judged_cases", sa.Integer(), nullable=False, server_default="0"),
    )
    op.alter_column("eval_runs", "judged_cases", server_default=None)
    op.add_column("eval_results", sa.Column("ragas", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("eval_results", "ragas")
    for column in ("judged_cases", "judge_model", "with_ragas"):
        op.drop_column("eval_runs", column)
