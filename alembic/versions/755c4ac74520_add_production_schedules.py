"""Add schedules scoped to screenplay revisions.

Revision ID: 755c4ac74520
Revises: ba23760e7069
"""
import sqlalchemy as sa

from alembic import op

revision = "755c4ac74520"
down_revision = "ba23760e7069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "production_schedules",
        sa.Column("screenplay_id", sa.Integer(), sa.ForeignKey("screenplays.id"), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    saved = op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM production_schedules)")).scalar_one()
    if saved:
        raise RuntimeError("Back up the database before downgrading. Saved production schedules exist.")
    op.drop_table("production_schedules")
