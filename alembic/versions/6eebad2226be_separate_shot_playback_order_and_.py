"""separate shot playback order and establishing intent

Revision ID: 6eebad2226be
Revises: c078abe8296b
Create Date: 2026-12-22 10:20:42.451901

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "6eebad2226be"
down_revision: Union[str, Sequence[str], None] = "c078abe8296b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("scenes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("main_location_override", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("setting_override", sa.String(), nullable=True))

    with op.batch_alter_table("shots", schema=None) as batch_op:
        batch_op.add_column(sa.Column("position", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("is_establishing", sa.Boolean(), nullable=True))

    # Retain shot numbers as stable references even when a sequence has gaps.
    op.execute("""
        WITH ranked AS (
            SELECT id, ROW_NUMBER() OVER (
                PARTITION BY scene_id ORDER BY shot_number, id
            ) AS playback_position FROM shots
        )
        UPDATE shots SET position = (
            SELECT playback_position FROM ranked WHERE ranked.id = shots.id
        )
    """)
    with op.batch_alter_table("shots", schema=None) as batch_op:
        batch_op.alter_column("position", existing_type=sa.Integer(), nullable=False)
        batch_op.create_index(
            "ix_shots_scene_position", ["scene_id", "position", "id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("shots", schema=None) as batch_op:
        batch_op.drop_index("ix_shots_scene_position")
        batch_op.drop_column("is_establishing")
        batch_op.drop_column("position")

    with op.batch_alter_table("scenes", schema=None) as batch_op:
        batch_op.drop_column("setting_override")
        batch_op.drop_column("main_location_override")
