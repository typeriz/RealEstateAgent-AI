from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


WalkthroughStatus = Literal[
    "draft",
    "uploaded",
    "queued",
    "processing",
    "frames_extracted",
    "colmap_running",
    "colmap_complete",
    "splat_training",
    "splat_generated",
    "ready",
    "failed",
    "ffmpeg_missing",
    "colmap_missing",
    "opensplat_missing",
    "processor_not_configured",
]


class WalkthroughCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    property_address: str | None = Field(default=None, max_length=500)
    lead_id: int | None = None
    listing_id: int | None = None


class WalkthroughAttachRequest(BaseModel):
    lead_id: int | None = None
    listing_id: int | None = None


class WalkthroughMarketingCopyRequest(BaseModel):
    channel: Literal["listing", "email", "social"] = "listing"


class WalkthroughShareRequest(BaseModel):
    expires_in_hours: int | None = Field(default=None, ge=1, le=24 * 30)


class WalkthroughProcessingJobResponse(BaseModel):
    id: str
    walkthrough_id: str
    status: WalkthroughStatus
    processor_type: str
    viewer_asset_file_id: str | None = None
    viewer_asset_url: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    progress_percent: int = 0
    frame_count: int = 0
    metrics: dict[str, Any] = Field(default_factory=dict)
    quality_estimate: Literal["good", "fair", "poor", "unknown"] = "unknown"
    quality_warnings: list[str] = Field(default_factory=list)
    next_recommended_step: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


class WalkthroughAssetResponse(BaseModel):
    id: str
    walkthrough_id: str
    managed_download_id: str
    asset_type: Literal["video", "frame_set", "gaussian_splat", "thumbnail", "viewer_config"]
    filename: str
    mime_type: str
    file_url: str
    public_or_signed_url: str | None = None
    size_bytes: int
    asset_format: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None


class PropertyWalkthroughResponse(BaseModel):
    id: str
    lead_id: int | None = None
    listing_id: int | None = None
    title: str
    property_address: str | None = None
    source_video_file_id: str | None = None
    status: WalkthroughStatus
    processing_job: WalkthroughProcessingJobResponse | None = None
    assets: list[WalkthroughAssetResponse] = Field(default_factory=list)
    share_enabled: bool = False
    share_expires_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PropertyWalkthroughListResponse(BaseModel):
    items: list[PropertyWalkthroughResponse]


class WalkthroughAssetListResponse(BaseModel):
    items: list[WalkthroughAssetResponse]


class WalkthroughViewerAssetResponse(BaseModel):
    asset_id: str
    managed_download_id: str
    asset_format: str
    mime_type: str
    url: str
    filename: str


class WalkthroughViewerResponse(BaseModel):
    status: WalkthroughStatus
    walkthrough: dict[str, Any]
    viewer_asset: WalkthroughViewerAssetResponse | None = None
    fallback_video_url: str | None = None
    quality: dict[str, Any] = Field(default_factory=dict)
    message: str | None = None


class WalkthroughConfigResponse(BaseModel):
    enabled: bool
    processing_enabled: bool
    manual_splat_upload_enabled: bool
    max_video_size_mb: int
    frame_interval_seconds: float
    max_frames: int
    processor: str
    local_processor: str | None = None
    local_processor_output_format: str | None = None
    processor_health: dict[str, Any] | None = None


class WalkthroughProcessorHealthResponse(BaseModel):
    status: str
    processing_enabled: bool
    processor: str
    local_processor: str
    ffmpeg_available: bool
    colmap_available: bool
    opensplat_available: bool
    storage_writable: bool
    cuda_available: bool
    cuda_required: bool
    message: str


class WalkthroughShareResponse(BaseModel):
    token: str
    public_url: str
    expires_at: datetime


class WalkthroughMarketingCopyResponse(BaseModel):
    channel: str
    subject: str
    body: str
    walkthrough_id: str
    listing_id: int | None = None
