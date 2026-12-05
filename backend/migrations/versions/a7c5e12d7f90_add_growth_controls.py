"""add growth controls

Revision ID: a7c5e12d7f90
Revises: 9a2c48d56b7e
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c5e12d7f90"
down_revision: str | None = "9a2c48d56b7e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "growth_suppressions",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("task_id", sa.String(length=40), nullable=True),
        sa.Column("center_node_id", sa.String(length=40), nullable=False),
        sa.Column("topic_id", sa.String(length=40), nullable=True),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.String(length=120), nullable=False),
        sa.Column("association_score", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("value_score", sa.Float(), nullable=False),
        sa.Column("contradiction_penalty", sa.Float(), nullable=False),
        sa.Column("score_version", sa.String(length=64), nullable=False),
        sa.Column("calibration_version", sa.String(length=64), nullable=False),
        sa.Column("model_versions", sa.JSON(), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["jobs.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_growth_suppressions_user_id"),
        "growth_suppressions",
        ["user_id"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_task_id"),
        "growth_suppressions",
        ["task_id"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_center_node_id"),
        "growth_suppressions",
        ["center_node_id"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_topic_id"),
        "growth_suppressions",
        ["topic_id"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_content_hash"),
        "growth_suppressions",
        ["content_hash"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_reason"),
        "growth_suppressions",
        ["reason"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_status"),
        "growth_suppressions",
        ["status"],
    )
    op.create_index(
        op.f("ix_growth_suppressions_created_at"),
        "growth_suppressions",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_table("growth_suppressions")
