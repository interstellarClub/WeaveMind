"""add user scoped events

Revision ID: 377c240efe2b
Revises: c38a3e9c9c73
Create Date: 2026-12-03 02:15:13.672368
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "377c240efe2b"
down_revision: str | None = "c38a3e9c9c73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("task_events", recreate="always") as batch:
        batch.add_column(sa.Column("user_id", sa.String(length=40), nullable=True))
        batch.alter_column(
            "task_id",
            existing_type=sa.VARCHAR(length=40),
            nullable=True,
        )
        batch.create_foreign_key(
            "fk_task_events_user_id_users",
            "users",
            ["user_id"],
            ["id"],
        )
        batch.create_index(
            op.f("ix_task_events_user_id"),
            ["user_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("task_events", recreate="always") as batch:
        batch.drop_index(op.f("ix_task_events_user_id"))
        batch.drop_constraint("fk_task_events_user_id_users", type_="foreignkey")
        batch.alter_column(
            "task_id",
            existing_type=sa.VARCHAR(length=40),
            nullable=False,
        )
        batch.drop_column("user_id")
