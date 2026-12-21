"""Projects and their per-project settings.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamp(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("default_strategy", sa.String(length=16), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "default_strategy IN ('simple', 'agentic', 'graph')",
            name=op.f("ck_projects_strategy_valid"),
        ),
        sa.CheckConstraint("char_length(name) > 0", name=op.f("ck_projects_name_not_empty")),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_projects_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
    )
    op.create_index(
        "uq_projects_owner_id_live_name",
        "projects",
        ["owner_id", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_projects_owner_id_created_at", "projects", ["owner_id", "created_at", "id"])
    op.create_table(
        "project_settings",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_size", sa.Integer(), nullable=False),
        sa.Column("chunk_overlap", sa.Integer(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("temperature", sa.Float(), nullable=False),
        sa.Column("settings_version", sa.Integer(), server_default="1", nullable=False),
        _timestamp("updated_at"),
        sa.CheckConstraint(
            "chunk_size BETWEEN 200 AND 2000",
            name=op.f("ck_project_settings_chunk_size_in_range"),
        ),
        sa.CheckConstraint(
            "chunk_overlap >= 0 AND chunk_overlap * 2 <= chunk_size",
            name=op.f("ck_project_settings_chunk_overlap_in_range"),
        ),
        sa.CheckConstraint(
            "top_k BETWEEN 1 AND 10", name=op.f("ck_project_settings_top_k_in_range")
        ),
        sa.CheckConstraint(
            "temperature BETWEEN 0.0 AND 1.0",
            name=op.f("ck_project_settings_temperature_in_range"),
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_project_settings_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("project_id", name=op.f("pk_project_settings")),
    )


def downgrade() -> None:
    op.drop_table("project_settings")
    op.drop_table("projects")
