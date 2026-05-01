"""Add team scope to pipeline and MLS opportunities.

Revision ID: 6
Revises: 5
Create Date: 2026-05-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "6"
down_revision: Union[str, None] = "5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE pipeline_items ADD COLUMN IF NOT EXISTS team_id INTEGER"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_pipeline_items_team_id ON pipeline_items (team_id)"))
    bind.execute(
        sa.text(
            """
            UPDATE pipeline_items AS item
            SET team_id = COALESCE(
                (SELECT lead.team_id FROM leads AS lead WHERE lead.id = item.lead_id),
                (SELECT listing.team_id FROM listings AS listing WHERE listing.id = item.listing_id),
                (SELECT team.id FROM teams AS team ORDER BY team.id ASC LIMIT 1)
            )
            WHERE item.team_id IS NULL
            """
        )
    )

    bind.execute(sa.text("ALTER TABLE mls_opportunities ADD COLUMN IF NOT EXISTS team_id INTEGER"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_mls_opportunities_team_id ON mls_opportunities (team_id)"))
    bind.execute(sa.text("DROP INDEX IF EXISTS ix_mls_opportunities_mls_id"))
    bind.execute(sa.text("ALTER TABLE mls_opportunities DROP CONSTRAINT IF EXISTS mls_opportunities_mls_id_key"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_mls_opportunities_mls_id ON mls_opportunities (mls_id)"))
    bind.execute(
        sa.text(
            """
            UPDATE mls_opportunities AS opportunity
            SET team_id = COALESCE(
                (
                    SELECT lead.team_id
                    FROM leads AS lead
                    WHERE opportunity.attached_lead_ids::jsonb ? lead.id::text
                    AND lead.team_id IS NOT NULL
                    ORDER BY lead.id ASC
                    LIMIT 1
                ),
                (SELECT team.id FROM teams AS team ORDER BY team.id ASC LIMIT 1)
            )
            WHERE opportunity.team_id IS NULL
            """
        )
    )
    bind.execute(
        sa.text(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_mls_opportunities_team_mls_id
            ON mls_opportunities (team_id, mls_id)
            WHERE team_id IS NOT NULL
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DROP INDEX IF EXISTS uq_mls_opportunities_team_mls_id"))
    bind.execute(sa.text("DROP INDEX IF EXISTS ix_mls_opportunities_team_id"))
    bind.execute(sa.text("ALTER TABLE mls_opportunities DROP COLUMN IF EXISTS team_id"))
    bind.execute(sa.text("CREATE UNIQUE INDEX IF NOT EXISTS ix_mls_opportunities_mls_id ON mls_opportunities (mls_id)"))
    bind.execute(sa.text("DROP INDEX IF EXISTS ix_pipeline_items_team_id"))
    bind.execute(sa.text("ALTER TABLE pipeline_items DROP COLUMN IF EXISTS team_id"))
