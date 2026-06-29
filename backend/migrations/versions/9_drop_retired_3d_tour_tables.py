"""Drop retired 3D tour tables if they exist.

Revision ID: 9
Revises: 8
Create Date: 2026-06-08 00:00:00.000000

"""

from typing import Union

from alembic import op
from sqlalchemy import inspect


revision: str = "9"
down_revision: Union[str, None] = "8"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def _drop_table_if_exists(table_name: str) -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if table_name in inspector.get_table_names():
        op.drop_table(table_name)


def upgrade() -> None:
    _drop_table_if_exists("walkthrough_assets")
    _drop_table_if_exists("walkthrough_processing_jobs")
    _drop_table_if_exists("property_walkthroughs")


def downgrade() -> None:
    """No-op because the retired 3D tour schema is not recreated."""
