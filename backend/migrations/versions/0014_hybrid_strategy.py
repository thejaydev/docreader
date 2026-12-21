"""Hybrid retrieval: more strategy values, and the strategy of an evaluation run.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "ck_projects_strategy_valid"
BEFORE = "default_strategy IN ('simple', 'agentic', 'graph')"
AFTER = "default_strategy IN ('simple', 'hybrid', 'hybrid_rerank', 'agentic', 'graph')"


def upgrade() -> None:
    op.drop_constraint(op.f(CONSTRAINT), "projects", type_="check")
    op.create_check_constraint(op.f(CONSTRAINT), "projects", AFTER)
    op.add_column(
        "eval_runs",
        sa.Column("strategy", sa.String(length=16), nullable=False, server_default="simple"),
    )
    op.alter_column("eval_runs", "strategy", server_default=None)


def downgrade() -> None:
    op.execute(
        "UPDATE projects SET default_strategy = 'simple' "
        "WHERE default_strategy IN ('hybrid', 'hybrid_rerank')"
    )
    op.execute(
        "UPDATE chat_sessions SET strategy = 'simple' WHERE strategy IN ('hybrid', 'hybrid_rerank')"
    )
    op.drop_constraint(op.f(CONSTRAINT), "projects", type_="check")
    op.create_check_constraint(op.f(CONSTRAINT), "projects", BEFORE)
    op.drop_column("eval_runs", "strategy")
