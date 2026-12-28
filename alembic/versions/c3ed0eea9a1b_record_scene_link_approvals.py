"""Record the approved entry version on a scene link.

Revision ID: c3ed0eea9a1b
Revises: 8efa4d2d7420
"""
import sqlalchemy as sa

from alembic import op

revision = "c3ed0eea9a1b"
down_revision = "8efa4d2d7420"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("scene_elements", sa.Column("approved_entry_version", sa.Integer()))


def downgrade() -> None:
    saved_approvals = op.get_bind().execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM film_bible_entries WHERE status = 'approved'
            UNION ALL
            SELECT 1 FROM scene_elements
            WHERE status = 'approved' OR approved_entry_version IS NOT NULL
        )
    """)).scalar_one()
    if saved_approvals:
        raise RuntimeError("Restore a B2 backup before downgrading a database with Bible approvals.")
    op.drop_column("scene_elements", "approved_entry_version")
