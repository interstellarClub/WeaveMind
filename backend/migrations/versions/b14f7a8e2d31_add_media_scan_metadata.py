"""add media scan metadata

Revision ID: b14f7a8e2d31
Revises: a7c5e12d7f90
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b14f7a8e2d31"
down_revision: str | None = "a7c5e12d7f90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("material_assets") as batch:
        batch.add_column(
            sa.Column(
                "detected_mime",
                sa.String(length=160),
                nullable=False,
                server_default="application/octet-stream",
            )
        )
        batch.add_column(
            sa.Column(
                "scan_status",
                sa.String(length=24),
                nullable=False,
                server_default="clean",
            )
        )
        batch.add_column(
            sa.Column("scan_reason", sa.String(length=160), nullable=True)
        )
        batch.add_column(
            sa.Column(
                "quarantined",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.create_index(
            op.f("ix_material_assets_scan_status"),
            ["scan_status"],
        )
        batch.create_index(
            op.f("ix_material_assets_quarantined"),
            ["quarantined"],
        )


def downgrade() -> None:
    with op.batch_alter_table("material_assets") as batch:
        batch.drop_index(op.f("ix_material_assets_quarantined"))
        batch.drop_index(op.f("ix_material_assets_scan_status"))
        batch.drop_column("quarantined")
        batch.drop_column("scan_reason")
        batch.drop_column("scan_status")
        batch.drop_column("detected_mime")
