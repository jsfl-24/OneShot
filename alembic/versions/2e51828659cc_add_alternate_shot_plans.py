"""Add separately stored alternate scene shot plans.

Revision ID: 2e51828659cc
Revises: 8418ab2792b2
"""
import sqlalchemy as sa

from alembic import op

revision = "2e51828659cc"
down_revision = "8418ab2792b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alternate_shot_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scene_id", sa.Integer(), sa.ForeignKey("scenes.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("drafts", sa.JSON(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_alternate_shot_plans_scene_id", "alternate_shot_plans", ["scene_id"])


def downgrade() -> None:
    saved_plans = op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM alternate_shot_plans)")).scalar_one()
    if saved_plans:
        raise RuntimeError("Save the database before downgrading and remove the alternate plans first.")
    op.drop_table("alternate_shot_plans")
