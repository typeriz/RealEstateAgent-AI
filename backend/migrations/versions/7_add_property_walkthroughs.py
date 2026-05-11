"""Add property walkthrough processing tables.

Revision ID: 7
Revises: 6
Create Date: 2026-05-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7"
down_revision: Union[str, None] = "6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            CREATE TABLE IF NOT EXISTS property_walkthroughs (
                id VARCHAR(64) PRIMARY KEY,
                team_id INTEGER NULL,
                user_id INTEGER NULL,
                lead_id INTEGER NULL,
                listing_id INTEGER NULL REFERENCES listings(id),
                title VARCHAR(255) NOT NULL,
                property_address VARCHAR(500) NULL,
                source_video_file_id VARCHAR(64) NULL REFERENCES managed_downloads(id),
                status VARCHAR(48) NOT NULL DEFAULT 'draft',
                processing_job_id VARCHAR(64) NULL,
                share_token_hash VARCHAR(128) NULL UNIQUE,
                share_enabled BOOLEAN NOT NULL DEFAULT FALSE,
                share_expires_at TIMESTAMPTZ NULL,
                last_shared_at TIMESTAMPTZ NULL,
                created_at TIMESTAMPTZ DEFAULT now(),
                updated_at TIMESTAMPTZ DEFAULT now()
            )
            """
        )
    )
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_id ON property_walkthroughs (id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_team_id ON property_walkthroughs (team_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_user_id ON property_walkthroughs (user_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_lead_id ON property_walkthroughs (lead_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_listing_id ON property_walkthroughs (listing_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_source_video_file_id ON property_walkthroughs (source_video_file_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_status ON property_walkthroughs (status)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_processing_job_id ON property_walkthroughs (processing_job_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_property_walkthroughs_share_token_hash ON property_walkthroughs (share_token_hash)"))

    bind.execute(
        sa.text(
            """
            CREATE TABLE IF NOT EXISTS walkthrough_processing_jobs (
                id VARCHAR(64) PRIMARY KEY,
                walkthrough_id VARCHAR(64) NOT NULL REFERENCES property_walkthroughs(id) ON DELETE CASCADE,
                status VARCHAR(48) NOT NULL DEFAULT 'queued',
                processor_type VARCHAR(64) NOT NULL DEFAULT 'not_configured',
                input_video_file_id VARCHAR(64) NULL REFERENCES managed_downloads(id),
                input_video_path VARCHAR(500) NULL,
                extracted_frames_path VARCHAR(500) NULL,
                splat_asset_path VARCHAR(500) NULL,
                viewer_asset_file_id VARCHAR(64) NULL REFERENCES managed_downloads(id),
                viewer_asset_url VARCHAR(500) NULL,
                error_code VARCHAR(96) NULL,
                error_message TEXT NULL,
                progress_percent INTEGER NOT NULL DEFAULT 0,
                frame_count INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ DEFAULT now(),
                started_at TIMESTAMPTZ NULL,
                completed_at TIMESTAMPTZ NULL
            )
            """
        )
    )
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_processing_jobs_id ON walkthrough_processing_jobs (id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_processing_jobs_walkthrough_id ON walkthrough_processing_jobs (walkthrough_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_processing_jobs_status ON walkthrough_processing_jobs (status)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_processing_jobs_input_video_file_id ON walkthrough_processing_jobs (input_video_file_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_processing_jobs_viewer_asset_file_id ON walkthrough_processing_jobs (viewer_asset_file_id)"))

    bind.execute(
        sa.text(
            """
            CREATE TABLE IF NOT EXISTS walkthrough_assets (
                id VARCHAR(64) PRIMARY KEY,
                walkthrough_id VARCHAR(64) NOT NULL REFERENCES property_walkthroughs(id) ON DELETE CASCADE,
                managed_download_id VARCHAR(64) NOT NULL REFERENCES managed_downloads(id),
                asset_type VARCHAR(48) NOT NULL,
                filename VARCHAR(255) NOT NULL,
                mime_type VARCHAR(255) NOT NULL,
                storage_path VARCHAR(500) NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                asset_metadata JSON NULL,
                created_at TIMESTAMPTZ DEFAULT now()
            )
            """
        )
    )
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_assets_id ON walkthrough_assets (id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_assets_walkthrough_id ON walkthrough_assets (walkthrough_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_assets_managed_download_id ON walkthrough_assets (managed_download_id)"))
    bind.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_walkthrough_assets_asset_type ON walkthrough_assets (asset_type)"))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DROP TABLE IF EXISTS walkthrough_assets"))
    bind.execute(sa.text("DROP TABLE IF EXISTS walkthrough_processing_jobs"))
    bind.execute(sa.text("DROP TABLE IF EXISTS property_walkthroughs"))
