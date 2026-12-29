"""Add optional lighting notes to main-plan shots.

Revision ID: ba23760e7069
Revises: 2e51828659cc
"""
import sqlalchemy as sa

from alembic import op

revision = "ba23760e7069"
down_revision = "2e51828659cc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("shots", sa.Column("lighting_notes", sa.String(), nullable=True))


def downgrade() -> None:
    saved_notes = op.get_bind().execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM shots WHERE lighting_notes IS NOT NULL
            UNION ALL
            SELECT 1 FROM alternate_shot_plans AS plan, json_each(plan.drafts) AS draft
            WHERE json_extract(draft.value, '$.lighting_notes') IS NOT NULL
        )
    """)).scalar_one()
    if saved_notes:
        raise RuntimeError("Back up the database and clear saved lighting notes before downgrading.")
    with op.batch_alter_table("shots") as batch:
        batch.drop_column("lighting_notes")
