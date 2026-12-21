"""Knowledge graph builds, entities and relations.

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ZERO = sa.text("0")


def upgrade() -> None:
    op.create_table(
        "graph_builds",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("version_ids", postgresql.JSONB(), nullable=False),
        *[
            sa.Column(name, sa.Integer(), nullable=False, server_default=ZERO)
            for name in (
                "chunk_total",
                "chunk_done",
                "entity_count",
                "relation_count",
                "dropped_type",
                "dropped_ends",
                "dropped_quote",
                "unreadable",
            )
        ],
        sa.Column("error_code", sa.String(32)),
        sa.Column("error_message", sa.String(200)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_graph_builds_project_id", "graph_builds", ["project_id"])
    op.create_index("ix_graph_builds_state_created_at", "graph_builds", ["state", "created_at"])
    op.create_index(
        "uq_graph_builds_project_id_active",
        "graph_builds",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("state IN ('queued', 'running')"),
    )
    op.create_table(
        "graph_entities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "build_id",
            sa.Uuid(),
            sa.ForeignKey("graph_builds.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(200), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.UniqueConstraint("build_id", "key"),
    )
    op.create_table(
        "graph_relations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "build_id",
            sa.Uuid(),
            sa.ForeignKey("graph_builds.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "from_entity_id",
            sa.Uuid(),
            sa.ForeignKey("graph_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "to_entity_id",
            sa.Uuid(),
            sa.ForeignKey("graph_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relation", sa.String(16), nullable=False),
        sa.Column(
            "version_id",
            sa.Uuid(),
            sa.ForeignKey("index_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "build_id", "from_entity_id", "relation", "to_entity_id", "version_id", "page"
        ),
    )
    op.create_index("ix_graph_relations_version_id", "graph_relations", ["version_id"])
    op.create_index(
        "ix_graph_relations_build_id_created_at",
        "graph_relations",
        ["build_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_table("graph_relations")
    op.drop_table("graph_entities")
    op.drop_table("graph_builds")
