"""Add walkthrough processing metadata.

Revision ID: 8
Revises: 7
Create Date: 2026-05-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8"
down_revision: Union[str, None] = "7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            ALTER TABLE walkthrough_processing_jobs
            ADD COLUMN IF NOT EXISTS processing_metadata JSON NULL
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE walkthrough_processing_jobs DROP COLUMN IF EXISTS processing_metadata"))
