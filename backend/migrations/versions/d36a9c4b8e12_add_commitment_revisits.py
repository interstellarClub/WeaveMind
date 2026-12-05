"""add commitment revisits

Revision ID: d36a9c4b8e12
Revises: c902e4f1a6b8
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d36a9c4b8e12"
down_revision: str | None = "c902e4f1a6b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("commitments") as batch:
        batch.add_column(sa.Column("reminder_sent_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("last_revisit_at", sa.DateTime(timezone=True)))
        batch.add_column(
            sa.Column(
                "revisit_count",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch.add_column(sa.Column("last_revisit_note", sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table("commitments") as batch:
        batch.drop_column("last_revisit_note")
        batch.drop_column("revisit_count")
        batch.drop_column("last_revisit_at")
        batch.drop_column("reminder_sent_at")
