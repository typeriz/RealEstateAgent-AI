from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.automation import AutomationMode


TeamRole = Literal["admin", "team_lead", "agent"]


class AgentAutomationSettingsResponse(BaseModel):
    inherited: bool = True
    effective_mode: AutomationMode = "review_before_send"
    policy_override: dict[str, object] = Field(default_factory=dict)


class AgentUserResponse(BaseModel):
    id: int
    team_id: int
    name: str
    email: str
    role: TeamRole
    is_active: bool = True
    leads_assigned: int = 0
    response_time_hours: float = 0.0
    reply_rate: float = 0.0
    conversion_rate: float = 0.0
    appointments_booked: int = 0
    pipeline_value: float = 0.0
    automation_settings: AgentAutomationSettingsResponse = Field(default_factory=AgentAutomationSettingsResponse)


class AgentUserCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=5, max_length=255)
    role: TeamRole = "agent"


class AgentUserUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str | None = Field(default=None, min_length=5, max_length=255)
    role: TeamRole | None = None
    is_active: bool | None = None
    inherited_automation: bool | None = None
    policy_override: dict[str, object] | None = None


class TeamPolicyResponse(BaseModel):
    team_id: int
    name: str
    allowed_automation_mode: AutomationMode
    max_unanswered_messages: int
    allowed_auto_send_message_types: list[str] = Field(default_factory=list)
    require_approval_for_all_auto_send: bool = False
    require_approval_for_risky_messages: bool = True
    allowed_send_window_start: str
    allowed_send_window_end: str
    frequency_limit_per_day: int
    sequence_limit_per_lead: int
    enforce_opt_out_handling: bool = True
    restricted_keywords: list[str] = Field(default_factory=list)
    allow_agent_override: bool = True
    safe_auto_send_enabled: bool = False
    updated_at: str | None = None


class TeamPolicyUpdateRequest(BaseModel):
    allowed_automation_mode: AutomationMode | None = None
    max_unanswered_messages: int | None = Field(default=None, ge=0, le=10)
    allowed_auto_send_message_types: list[str] | None = None
    require_approval_for_all_auto_send: bool | None = None
    require_approval_for_risky_messages: bool | None = None
    allowed_send_window_start: str | None = None
    allowed_send_window_end: str | None = None
    frequency_limit_per_day: int | None = Field(default=None, ge=1, le=50)
    sequence_limit_per_lead: int | None = Field(default=None, ge=1, le=25)
    enforce_opt_out_handling: bool | None = None
    restricted_keywords: list[str] | None = None
    allow_agent_override: bool | None = None
    safe_auto_send_enabled: bool | None = None


class TeamSequenceResponse(BaseModel):
    id: str
    template_id: str
    name: str
    description: str | None = None
    enforced: bool = False
    assignment_rule: str | None = None
    default_channel: str = "email"
    default_tone: str = "professional"
    pause_on_reply: bool = True
    stages: list[dict[str, object]] = Field(default_factory=list)


class TeamSequenceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    enforced: bool | None = None
    assignment_rule: str | None = None
    default_channel: Literal["email", "text"] | None = None
    default_tone: Literal["professional", "friendly", "urgent", "luxury"] | None = None
    pause_on_reply: bool | None = None
    stages: list[dict[str, object]] | None = None


class ApprovalQueueItemResponse(BaseModel):
    id: str
    lead_id: int
    lead_name: str
    assigned_agent_name: str | None = None
    assigned_agent_id: int | None = None
    draft_id: str
    status: str
    priority: str
    review_reason: str
    message_preview: str
    created_at: str | None = None
    action_path: str


class ApprovalQueueDecisionRequest(BaseModel):
    action: Literal["approve", "reject", "edit", "pause"]
    resolver_name: str | None = None
    edited_body: str | None = None


class LeadOwnershipResponse(BaseModel):
    lead_id: int
    lead_name: str
    stage: str
    heat_score: str
    assigned_agent_id: int | None = None
    assigned_agent_name: str | None = None
    assigned_agent_email: str | None = None
    broker_visibility: str = "full"
    action_path: str


class LeadAssignRequest(BaseModel):
    agent_id: int


class AuditLogEntryResponse(BaseModel):
    id: str
    team_id: int
    lead_id: int | None = None
    assigned_agent_id: int | None = None
    event_type: str
    decision: str | None = None
    summary: str
    payload: dict[str, object] = Field(default_factory=dict)
    created_at: str


class TeamPerformanceSummaryResponse(BaseModel):
    total_leads: int
    hot_leads: int
    pending_review: int
    avg_response_time_hours: float
    team_reply_rate: float
    team_conversion_rate: float
    appointments_booked: int
    pipeline_value: float
    automation_sent: int
    automation_reviewed: int


class TeamTrendPointResponse(BaseModel):
    label: str
    value: float


class TeamControlCenterResponse(BaseModel):
    team_id: int
    team_name: str
    acting_as: AgentUserResponse
    can_manage_team: bool = False
    performance: TeamPerformanceSummaryResponse
    leaderboard: list[AgentUserResponse] = Field(default_factory=list)
    policy: TeamPolicyResponse
    approval_queue: list[ApprovalQueueItemResponse] = Field(default_factory=list)
    lead_ownership: list[LeadOwnershipResponse] = Field(default_factory=list)
    sequences: list[TeamSequenceResponse] = Field(default_factory=list)
    audit_log: list[AuditLogEntryResponse] = Field(default_factory=list)
    team_trends: list[TeamTrendPointResponse] = Field(default_factory=list)
