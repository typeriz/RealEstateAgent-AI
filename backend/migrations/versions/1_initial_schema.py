"""Initial schema: listings, leads, investments

Revision ID: 1
Revises:
Create Date: 2026-03-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create listings table
    op.create_table(
        'listings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('address', sa.String(length=255), nullable=False),
        sa.Column('price', sa.Integer(), nullable=False),
        sa.Column('property_type', sa.String(length=100), nullable=False),
        sa.Column('bedrooms', sa.Integer(), nullable=False),
        sa.Column('bathrooms', sa.Float(), nullable=False),
        sa.Column('square_feet', sa.Integer(), nullable=False),
        sa.Column('city', sa.String(length=100), nullable=False),
        sa.Column('neighborhood', sa.String(length=200), nullable=False),
        sa.Column('features', sa.JSON(), nullable=True, server_default='[]'),
        sa.Column('upgrades', sa.JSON(), nullable=True, server_default='[]'),
        sa.Column('neighborhood_highlights', sa.JSON(), nullable=True, server_default='[]'),
        sa.Column('hoa_information', sa.Text(), nullable=False),
        sa.Column('tone', sa.String(length=200), nullable=True, server_default='modern, confident, warm'),
        sa.Column('mls_description', sa.Text(), nullable=True),
        sa.Column('social_version', sa.Text(), nullable=True),
        sa.Column('luxury_version', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('idx_listings_address', 'address'),
    )

    # Create leads table
    op.create_table(
        'leads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('lead_name', sa.String(length=200), nullable=False),
        sa.Column('lead_message', sa.Text(), nullable=False),
        sa.Column('property_address', sa.String(length=255), nullable=False),
        sa.Column('agent_name', sa.String(length=200), nullable=False),
        sa.Column('reply', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('idx_leads_property_address', 'property_address'),
    )

    # Create investments table
    op.create_table(
        'investments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('property_price', sa.Integer(), nullable=False),
        sa.Column('rent_estimate', sa.Integer(), nullable=False),
        sa.Column('expenses', sa.Integer(), nullable=False),
        sa.Column('down_payment', sa.Integer(), nullable=False),
        sa.Column('loan_term', sa.Integer(), nullable=False),
        sa.Column('interest_rate', sa.Float(), nullable=False),
        sa.Column('cap_rate', sa.Float(), nullable=True),
        sa.Column('cash_flow', sa.Float(), nullable=True),
        sa.Column('cash_on_cash_return', sa.Float(), nullable=True),
        sa.Column('roi', sa.Float(), nullable=True),
        sa.Column('monthly_mortgage_payment', sa.Float(), nullable=True),
        sa.Column('net_operating_income', sa.Float(), nullable=True),
        sa.Column('investment_summary', sa.Text(), nullable=True),
        sa.Column('recommendations', sa.JSON(), nullable=True, server_default='[]'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('investments')
    op.drop_table('leads')
    op.drop_table('listings')
