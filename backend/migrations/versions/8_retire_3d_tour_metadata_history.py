"""Retain revision 8 history after retiring the 3D tour metadata.

Revision ID: 8
Revises: 7
Create Date: 2026-06-08 00:00:00.000000

"""

from typing import Union


revision: str = "8"
down_revision: Union[str, None] = "7"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    """Compatibility no-op for databases that were already stamped at 8."""


def downgrade() -> None:
    """No-op because the retired 3D tour metadata is not recreated."""
