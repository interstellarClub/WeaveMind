"""add material library

Revision ID: 9a2c48d56b7e
Revises: 6e58d3cc5ab1
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9a2c48d56b7e"
down_revision: str | None = "911ff9a7589f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "material_assets",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.String(length=40), nullable=False),
        sa.Column("object_id", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=160), nullable=False),
        sa.Column("media_type", sa.String(length=32), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["source_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_id",
            "object_id",
            name="uq_material_assets_source_object",
        ),
    )
    op.create_index("ix_material_assets_user_id", "material_assets", ["user_id"])
    op.create_index("ix_material_assets_source_id", "material_assets", ["source_id"])
    op.create_index("ix_material_assets_object_id", "material_assets", ["object_id"])
    op.create_index("ix_material_assets_media_type", "material_assets", ["media_type"])

    op.create_table(
        "node_materials",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("node_id", sa.String(length=40), nullable=False),
        sa.Column("material_id", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["material_id"], ["material_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "node_id",
            "material_id",
            name="uq_node_materials_node_material",
        ),
    )
    op.create_index("ix_node_materials_user_id", "node_materials", ["user_id"])
    op.create_index("ix_node_materials_node_id", "node_materials", ["node_id"])
    op.create_index("ix_node_materials_material_id", "node_materials", ["material_id"])


def downgrade() -> None:
    op.drop_table("node_materials")
    op.drop_table("material_assets")
