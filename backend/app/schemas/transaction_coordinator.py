from __future__ import annotations

from pydantic import BaseModel, Field


class TCDocumentConceptStatusResponse(BaseModel):
    concept: str
    label: str
    status: str
    source_document_ids: list[str] = Field(default_factory=list)
    source_document_names: list[str] = Field(default_factory=list)
    evidence_snippets: list[str] = Field(default_factory=list)
    should_verify: bool = False
    recommendation: str | None = None


class TCDocumentCoverageResponse(BaseModel):
    summary: str
    counts: dict[str, int] = Field(default_factory=dict)
    concepts: list[TCDocumentConceptStatusResponse] = Field(default_factory=list)
    follow_up_recommendations: list[str] = Field(default_factory=list)


class TCObligationResponse(BaseModel):
    id: str
    title: str
    due_date: str | None = None
    status: str
    source: str
    description: str
    has_task_coverage: bool = False
    days_until_due: int | None = None
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class TCMissingItemResponse(BaseModel):
    id: str
    category: str
    title: str
    description: str
    reason: str
    severity: str
    status: str
    preferred_action_kind: str
    suggested_prompt: str
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class TCRiskResponse(BaseModel):
    id: str
    severity: str
    title: str
    description: str
    reason: str
    suggested_action: str
    signal: str
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class TCRecommendationResponse(BaseModel):
    id: str
    title: str
    description: str
    priority: str
    action_kind: str
    suggested_prompt: str
    source: str
    auto_action_eligible: bool = False
    external_requires_approval: bool = False
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


class TCCommunicationDraftNeedResponse(BaseModel):
    id: str
    audience: str
    channel: str
    subject: str
    body: str
    reason: str
    requires_approval: bool = True


class TCQuickActionResponse(BaseModel):
    id: str
    label: str
    kind: str
    route: str | None = None
    prompt: str | None = None
    task_id: int | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


class DealHealthSnapshotResponse(BaseModel):
    status: str
    label: str
    summary: str
    reasons: list[str] = Field(default_factory=list)
    top_risks: list[str] = Field(default_factory=list)
    next_deadline: str | None = None
    missing_item_count: int = 0
    stale_activity: bool = False


class LeadTransactionCoordinatorResponse(BaseModel):
    type: str = "transaction_coordinator"
    lead_id: int
    active: bool
    activation_reasons: list[str] = Field(default_factory=list)
    health: DealHealthSnapshotResponse
    document_coverage: TCDocumentCoverageResponse
    obligations: list[TCObligationResponse] = Field(default_factory=list)
    risks: list[TCRiskResponse] = Field(default_factory=list)
    missing_items: list[TCMissingItemResponse] = Field(default_factory=list)
    next_actions: list[TCRecommendationResponse] = Field(default_factory=list)
    communication_draft_needs: list[TCCommunicationDraftNeedResponse] = Field(default_factory=list)
    quick_actions: list[TCQuickActionResponse] = Field(default_factory=list)
    timeline: list[dict[str, object]] = Field(default_factory=list)
    documents: list[dict[str, object]] = Field(default_factory=list)
    generated_at: str


class TCDashboardRowResponse(BaseModel):
    lead_id: int
    lead_name: str
    stage: str
    health_status: str
    health_label: str
    top_risk: str | None = None
    missing_item_count: int = 0
    next_deadline: str | None = None
    deadline_status: str | None = None
    coverage_status: str
    stale_activity: bool = False
    quick_actions: list[TCQuickActionResponse] = Field(default_factory=list)


class TCDashboardSummaryResponse(BaseModel):
    active_deals: int = 0
    at_risk_deals: int = 0
    missing_doc_alerts: int = 0
    overdue_coordination_tasks: int = 0
    deadlines_due_this_week: int = 0


class TCMissingCoverageGroupResponse(BaseModel):
    concept: str
    label: str
    count: int
    lead_ids: list[int] = Field(default_factory=list)
    lead_names: list[str] = Field(default_factory=list)


class TCRecentUpdateResponse(BaseModel):
    id: str
    lead_id: int
    lead_name: str
    title: str
    description: str
    update_type: str
    timestamp: str | None = None


class TCDashboardFilterResponse(BaseModel):
    id: str
    label: str
    count: int


class TransactionsSummaryResponse(BaseModel):
    type: str = "transactions_summary"
    summary: TCDashboardSummaryResponse
    rows: list[TCDashboardRowResponse] = Field(default_factory=list)
    missing_coverage_groups: list[TCMissingCoverageGroupResponse] = Field(default_factory=list)
    upcoming_obligations: list[dict[str, object]] = Field(default_factory=list)
    recent_updates: list[TCRecentUpdateResponse] = Field(default_factory=list)
    filters: list[TCDashboardFilterResponse] = Field(default_factory=list)
    generated_at: str
