"""Add locally managed project assets and their references.

Revision ID: 8418ab2792b2
Revises: c3ed0eea9a1b
"""
import sqlalchemy as sa

from alembic import op

revision = "8418ab2792b2"
down_revision = "c3ed0eea9a1b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("media_type", sa.String(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("storage_name", sa.String(), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_project_assets_project_id", "project_assets", ["project_id"])
    op.create_table(
        "asset_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("project_assets.id"), nullable=False),
        sa.Column("target_kind", sa.String(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "uq_asset_links_asset_target", "asset_links", ["asset_id", "target_kind", "target_id"],
        unique=True,
    )
    op.create_index("ix_asset_links_target", "asset_links", ["target_kind", "target_id"])


def downgrade() -> None:
    saved_assets = op.get_bind().execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM project_assets UNION ALL SELECT 1 FROM asset_links
        )
    """)).scalar_one()
    if saved_assets:
        raise RuntimeError("Restore a pre-asset backup before downgrading a database with assets.")
    op.drop_table("asset_links")
    op.drop_table("project_assets")
