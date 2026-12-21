"""Unanswerable questions, refusals and the relevance cut-off in evaluation.

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCORES: dict[str, type[sa.types.TypeEngine[Any]]] = {
    "precision": sa.Float,
    "recall": sa.Float,
    "f1": sa.Float,
    "hit": sa.Boolean,
    "reciprocal_rank": sa.Float,
}


def upgrade() -> None:
    op.add_column("eval_runs", sa.Column("max_distance", sa.Float(), nullable=True))
    op.add_column(
        "eval_results",
        sa.Column("unanswerable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("eval_results", "unanswerable", server_default=None)
    op.add_column("eval_results", sa.Column("refused", sa.Boolean(), nullable=True))
    for name, kind in SCORES.items():
        op.alter_column("eval_results", name, existing_type=kind, nullable=True)


def downgrade() -> None:
    # The older schema cannot hold a result without page scores.
    op.execute("DELETE FROM eval_results WHERE unanswerable")
    for name, kind in SCORES.items():
        op.alter_column("eval_results", name, existing_type=kind, nullable=False)
    op.drop_column("eval_results", "refused")
    op.drop_column("eval_results", "unanswerable")
    op.drop_column("eval_runs", "max_distance")
