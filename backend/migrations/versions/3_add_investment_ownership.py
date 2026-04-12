"""Add tenant ownership columns to investments

Revision ID: 3
Revises: 2
Create Date: 2026-04-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3"
down_revision: Union[str, None] = "2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("investments", sa.Column("team_id", sa.Integer(), nullable=True))
    op.add_column("investments", sa.Column("owner_user_id", sa.Integer(), nullable=True))
    op.create_index("ix_investments_team_id", "investments", ["team_id"], unique=False)
    op.create_index("ix_investments_owner_user_id", "investments", ["owner_user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_investments_owner_user_id", table_name="investments")
    op.drop_index("ix_investments_team_id", table_name="investments")
    op.drop_column("investments", "owner_user_id")
    op.drop_column("investments", "team_id")
