"""Add lead studio events column

Revision ID: 2
Revises: 1
Create Date: 2026-04-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2'
down_revision: Union[str, None] = '1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'leads',
        sa.Column('studio_events', sa.JSON(), nullable=True, server_default='[]'),
    )


def downgrade() -> None:
    op.drop_column('leads', 'studio_events')
