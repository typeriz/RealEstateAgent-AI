"""Retain revision 7 history after retiring the 3D tour feature.

Revision ID: 7
Revises: 6
Create Date: 2026-06-08 00:00:00.000000

"""

from typing import Union


revision: str = "7"
down_revision: Union[str, None] = "6"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    """Compatibility no-op for databases that were already stamped at 7."""


def downgrade() -> None:
    """No-op because the retired 3D tour schema is not recreated."""
