"""Record shot generation inputs.

Revision ID: ee08f842b4ee
Revises: 755c4ac74520
"""
import sqlalchemy as sa

from alembic import op

revision = "ee08f842b4ee"
down_revision = "755c4ac74520"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("shots", "alternate_shot_plans"):
        op.add_column(table, sa.Column("generation_inputs", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    tables = ("alternate_shot_plans", "shots")
    for name in tables:
        table = sa.table(name, sa.column("generation_inputs"))
        saved = op.get_bind().scalar(sa.select(sa.literal(1)).select_from(table).where(
            table.c.generation_inputs.is_not(None),
        ).limit(1))
        if saved:
            raise RuntimeError("Saved shot generation history prevents downgrade.")
    for table in tables:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("generation_inputs")
