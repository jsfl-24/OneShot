"""enforce unique constraint scopes

Revision ID: beee78405837
Revises: 2c15da0d7f80
Create Date: 2026-12-22 10:14:38.599520

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "beee78405837"
down_revision: Union[str, Sequence[str], None] = "2c15da0d7f80"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Reject invalid legacy records before creating either index."""
    connection = op.get_bind()
    checks = {
        "orphan row (table, row ID, parent, foreign key)": "PRAGMA foreign_key_check",
        "scene and screenplay ownership conflict (scene ID)": """
            SELECT s.id FROM scenes s JOIN screenplays p ON s.screenplay_id = p.id
            WHERE s.project_id != p.project_id
        """,
        "constraint and scene ownership conflict (constraint ID)": """
            SELECT c.id FROM production_constraints c JOIN scenes s ON c.scene_id = s.id
            WHERE c.project_id != s.project_id
        """,
        "duplicate constraints (project ID, scene ID)": """
            SELECT project_id, scene_id FROM production_constraints
            GROUP BY project_id, scene_id HAVING COUNT(*) > 1
        """,
    }
    for problem, query in checks.items():
        conflict = connection.exec_driver_sql(query).first()
        if conflict is not None:
            raise RuntimeError(f"Reconcile {problem} {tuple(conflict)} before upgrading.")

    op.create_index("ix_scenes_screenplay_order", "scenes", ["screenplay_id", "scene_number", "id"])
    with op.batch_alter_table("production_constraints", schema=None) as batch_op:
        batch_op.create_index(
            "uq_constraints_default",
            ["project_id"],
            unique=True,
            sqlite_where=sa.text("scene_id IS NULL"),
        )
        batch_op.create_index(
            "uq_constraints_override",
            ["project_id", "scene_id"],
            unique=True,
            sqlite_where=sa.text("scene_id IS NOT NULL"),
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_scenes_screenplay_order", table_name="scenes")
    with op.batch_alter_table("production_constraints", schema=None) as batch_op:
        batch_op.drop_index("uq_constraints_override", sqlite_where=sa.text("scene_id IS NOT NULL"))
        batch_op.drop_index("uq_constraints_default", sqlite_where=sa.text("scene_id IS NULL"))
