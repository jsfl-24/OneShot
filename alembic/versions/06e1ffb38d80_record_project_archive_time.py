"""record project archive time

Revision ID: 06e1ffb38d80
Revises: 6eebad2226be
Create Date: 2026-12-23 23:01:11.493830

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '06e1ffb38d80'
down_revision: Union[str, Sequence[str], None] = '6eebad2226be'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Existing projects remain active until explicitly archived."""
    op.add_column("projects", sa.Column("archived_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Remove archive history while keeping the projects."""
    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_column("archived_at")
