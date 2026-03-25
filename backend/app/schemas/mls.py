from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class MlsListingsResponse(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    total_count: int | None = None
    limit: int | None = None
    offset: int | None = None


class MlsTrackOpportunityRequest(BaseModel):
    mls_id: str
    address: str
    city: str | None = None
    state: str | None = None
    status: str | None = None
    property_type: str | None = None
    list_price: int | None = Field(default=None, ge=0)
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: int | None = Field(default=None, ge=0)
    sqft: int | None = Field(default=None, ge=0)
    photo: str | None = None
    source_url: str | None = None
    source_payload: dict[str, Any] = Field(default_factory=dict)
    lead_ids: list[int] = Field(default_factory=list)


class MlsAttachLeadRequest(BaseModel):
    lead_id: int


class MlsPromoteRequest(BaseModel):
    lead_id: int | None = None
    stage: Literal["lead", "showing", "offer", "pending", "closed"] = "lead"
    next_action: str | None = "Review fit and schedule outreach"


class MlsTrackedOpportunityResponse(BaseModel):
    id: int
    mls_id: str
    address: str
    city: str | None = None
    state: str | None = None
    status: str | None = None
    property_type: str | None = None
    list_price: int | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    sqft: int | None = None
    photo: str | None = None
    source_url: str | None = None
    score: int
    score_label: Literal["high-fit", "watch", "low-fit"]
    priority: Literal["low", "medium", "high"]
    summary: str
    attached_lead_ids: list[int] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None


class MlsBuyerMatchResponse(BaseModel):
    mls_id: str
    address: str
    city: str | None = None
    state: str | None = None
    status: str | None = None
    list_price: int | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    sqft: int | None = None
    photo: str | None = None
    score: int
    priority: Literal["low", "medium", "high"]
    summary: str
    lead_id: int
    lead_name: str
    lead_heat_score: Literal["hot", "warm", "cold"] | None = None
    source_view_id: str | None = None
    source_view_name: str | None = None
    listing_payload: dict[str, Any] = Field(default_factory=dict)


class MlsWatchSummaryResponse(BaseModel):
    id: str
    name: str
    route: str = "mls"
    watch_status: Literal["active", "paused", "archived"] = "active"
    last_refreshed_at: str | None = None
    last_error: str | None = None
    cache_status: Literal["fresh", "stale", "empty"] = "empty"
    next_refresh_at: str | None = None
    refresh_recommended: bool = True
    event_count: int = 0
    result_count: int = 0
    high_fit_count: int = 0
    top_matches: list[MlsBuyerMatchResponse] = Field(default_factory=list)
    filters: dict[str, str] = Field(default_factory=dict)


class MlsOutreachDraftRequest(BaseModel):
    lead_id: int
    mls_id: str
    address: str
    city: str | None = None
    state: str | None = None
    list_price: int | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    sqft: int | None = None
    tone: str = "warm"


class MlsWatchEventResponse(BaseModel):
    id: str
    watch_id: str
    watch_name: str
    event_type: Literal["new-match", "price-drop", "status-change", "score-upgrade"]
    title: str
    summary: str
    priority: Literal["low", "medium", "high"]
    created_at: str
    lead_id: int | None = None
    lead_name: str | None = None
    mls_id: str | None = None
    address: str | None = None
    action_path: str | None = None
