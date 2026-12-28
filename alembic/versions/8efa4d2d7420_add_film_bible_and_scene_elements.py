"""Add Film Bible entries and scene elements.

Revision ID: 8efa4d2d7420
Revises: 6309163b05f6
"""
import sqlalchemy as sa

from alembic import op

revision = "8efa4d2d7420"
down_revision = "6309163b05f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "film_bible_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=False),
        sa.Column("description", sa.String()),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("creation_key", sa.String()),
        sa.Column("creation_payload", sa.String()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "ix_film_bible_entries_project_category", "film_bible_entries", ["project_id", "category"]
    )
    op.create_index(
        "uq_film_bible_entries_project_creation_key",
        "film_bible_entries",
        ["project_id", "creation_key"],
        unique=True,
    )
    op.create_table(
        "scene_elements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scene_id", sa.Integer(), sa.ForeignKey("scenes.id"), nullable=False),
        sa.Column("entry_id", sa.Integer(), sa.ForeignKey("film_bible_entries.id"), nullable=False),
        sa.Column("quantity", sa.Integer()),
        sa.Column("notes", sa.String()),
        sa.Column("source_kind", sa.String(), nullable=False),
        sa.Column("evidence", sa.String()),
        sa.Column("source_snapshot", sa.String()),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_scene_elements_entry_id", "scene_elements", ["entry_id"])
    op.create_index(
        "uq_scene_elements_scene_entry", "scene_elements", ["scene_id", "entry_id"], unique=True
    )


def downgrade() -> None:
    op.drop_table("scene_elements")
    op.drop_table("film_bible_entries")
