from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.leads import LeadSummaryResponse
from app.schemas.listings import ListingCardResponse
from app.schemas.mls import MlsBuyerMatchResponse, MlsWatchSummaryResponse
from app.schemas.notifications import NotificationResponse
from app.schemas.pipeline import PipelineItemResponse
from app.schemas.recommendations import RecommendationResponse
from app.schemas.tasks import TaskResponse


class RecentActivityItem(BaseModel):
    id: str
    type: str
    title: str
    description: str
    created_at: str
    related_entity_type: str | None = None
    related_entity_id: int | None = None


class DashboardMetrics(BaseModel):
    active_listings: int
    new_leads: int
    pending_deals: int
    pipeline_value: int
    tasks_due_today: int


class DashboardStats(BaseModel):
    metrics: DashboardMetrics
    featured_listings: list[ListingCardResponse] = Field(default_factory=list)
    recent_leads: list[LeadSummaryResponse] = Field(default_factory=list)
    hot_leads: list[LeadSummaryResponse] = Field(default_factory=list)
    due_today_tasks: list[TaskResponse] = Field(default_factory=list)
    pipeline_items: list[PipelineItemResponse] = Field(default_factory=list)
    at_risk_deals: list[PipelineItemResponse] = Field(default_factory=list)
    recent_activity: list[RecentActivityItem] = Field(default_factory=list)
    recommendations: list[RecommendationResponse] = Field(default_factory=list)
    notifications: list[NotificationResponse] = Field(default_factory=list)
    mls_watch_summaries: list[MlsWatchSummaryResponse] = Field(default_factory=list)
    mls_buyer_matches: list[MlsBuyerMatchResponse] = Field(default_factory=list)

    # Compatibility fields for the existing app while the frontend migrates.
    total_listings: int = 0
    total_leads: int = 0
    total_investments: int = 0
    active_listings: int = 0
    pending_listings: int = 0
    sold_listings: int = 0
    total_views: int = 0
    estimated_revenue: int = 0
    recent_entries: list[dict[str, object]] = Field(default_factory=list)
    activity_by_day: list[dict[str, object]] = Field(default_factory=list)
    investment_summary: dict[str, object] = Field(default_factory=dict)
