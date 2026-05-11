from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class PropertyWalkthrough(Base):
    __tablename__ = "property_walkthroughs"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    lead_id = Column(Integer, nullable=True, index=True)
    listing_id = Column(Integer, ForeignKey("listings.id"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    property_address = Column(String(500), nullable=True)
    source_video_file_id = Column(String(64), ForeignKey("managed_downloads.id"), nullable=True, index=True)
    status = Column(String(48), nullable=False, default="draft", index=True)
    processing_job_id = Column(String(64), nullable=True, index=True)
    share_token_hash = Column(String(128), nullable=True, unique=True, index=True)
    share_enabled = Column(Boolean, nullable=False, default=False)
    share_expires_at = Column(DateTime(timezone=True), nullable=True)
    last_shared_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class WalkthroughProcessingJob(Base):
    __tablename__ = "walkthrough_processing_jobs"

    id = Column(String(64), primary_key=True, index=True)
    walkthrough_id = Column(String(64), ForeignKey("property_walkthroughs.id"), nullable=False, index=True)
    status = Column(String(48), nullable=False, default="queued", index=True)
    processor_type = Column(String(64), nullable=False, default="not_configured")
    input_video_file_id = Column(String(64), ForeignKey("managed_downloads.id"), nullable=True, index=True)
    input_video_path = Column(String(500), nullable=True)
    extracted_frames_path = Column(String(500), nullable=True)
    splat_asset_path = Column(String(500), nullable=True)
    viewer_asset_file_id = Column(String(64), ForeignKey("managed_downloads.id"), nullable=True, index=True)
    viewer_asset_url = Column(String(500), nullable=True)
    error_code = Column(String(96), nullable=True)
    error_message = Column(Text, nullable=True)
    progress_percent = Column(Integer, nullable=False, default=0)
    frame_count = Column(Integer, nullable=False, default=0)
    processing_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class WalkthroughAsset(Base):
    __tablename__ = "walkthrough_assets"

    id = Column(String(64), primary_key=True, index=True)
    walkthrough_id = Column(String(64), ForeignKey("property_walkthroughs.id"), nullable=False, index=True)
    managed_download_id = Column(String(64), ForeignKey("managed_downloads.id"), nullable=False, index=True)
    asset_type = Column(String(48), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    mime_type = Column(String(255), nullable=False)
    storage_path = Column(String(500), nullable=True)
    size_bytes = Column(Integer, nullable=False, default=0)
    asset_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
