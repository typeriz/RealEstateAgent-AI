"""Retain revision 10 history for existing databases.

Revision ID: 10
Revises: 9
Create Date: 2026-07-17 00:00:00.000000

"""

from typing import Union


revision: str = "10"
down_revision: Union[str, None] = "9"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    """Compatibility no-op for databases that were already stamped at 10."""


def downgrade() -> None:
    """No-op because the preserved revision history is not recreated."""
