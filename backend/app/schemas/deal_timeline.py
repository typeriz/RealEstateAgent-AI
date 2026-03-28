from __future__ import annotations

from pydantic import BaseModel, Field


class DealTimelineItemResponse(BaseModel):
    id: str
    type: str
    title: str
    date: str | None = None
    status: str
    source: str
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None
    importance: str
    description: str
    metadata: dict[str, object] = Field(default_factory=dict)


class DealMilestoneResponse(BaseModel):
    id: str
    label: str
    status: str
    date: str | None = None
    source: str
    details: str


class DealRiskResponse(BaseModel):
    id: str
    severity: str
    title: str
    description: str
    reason: str
    suggested_action: str
    suggested_prompt: str | None = None
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class MissingActionResponse(BaseModel):
    id: str
    title: str
    description: str
    reason: str
    severity: str
    preferred_action_kind: str
    suggested_prompt: str
    due_date: str | None = None
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class NextBestActionResponse(BaseModel):
    id: str
    title: str
    rationale: str
    priority: str
    kind: str
    suggested_prompt: str
    due_date: str | None = None
    source: str
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class DealDocumentSnapshotResponse(BaseModel):
    document_id: str
    filename: str
    uploaded_at: str | None = None
    document_type: str
    document_type_label: str
    summary: str
    deadlines: list[dict[str, str | None]] = Field(default_factory=list)
    action_items: list[dict[str, str]] = Field(default_factory=list)
    ocr_required: bool = False


class DealTimelineSummaryResponse(BaseModel):
    lead_id: int
    lead_name: str
    stage: str
    headline: str
    next_up_title: str | None = None
    next_up_date: str | None = None
    upcoming_count: int = 0
    overdue_count: int = 0
    risk_count: int = 0
    missing_action_count: int = 0
    last_activity_at: str | None = None
    document_count: int = 0


class DealTimelineResponse(BaseModel):
    type: str = "deal_timeline"
    lead_id: int
    summary: DealTimelineSummaryResponse
    timeline: list[DealTimelineItemResponse] = Field(default_factory=list)
    milestones: list[DealMilestoneResponse] = Field(default_factory=list)
    risks: list[DealRiskResponse] = Field(default_factory=list)
    missing_actions: list[MissingActionResponse] = Field(default_factory=list)
    next_best_actions: list[NextBestActionResponse] = Field(default_factory=list)
    documents: list[DealDocumentSnapshotResponse] = Field(default_factory=list)
    generated_at: str
