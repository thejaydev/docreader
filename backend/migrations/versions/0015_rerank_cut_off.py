"""The rerank cut-off an evaluation run used.

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("eval_runs", sa.Column("min_rerank_score", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("eval_runs", "min_rerank_score")
