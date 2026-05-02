from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


AssistantRole = Literal["user", "assistant", "system"]
AssistantActionStatus = Literal["completed", "pending_confirmation", "failed"]
AssistantAttachmentKind = Literal["pdf", "image"]
AgentGoalType = Literal[
    "handle_lead",
    "handle_deal",
    "handle_document",
    "prepare_showing",
    "handle_priorities",
    "review_missing_items",
    "create_follow_up_plan",
]
AgentRunStatus = Literal["idle", "active", "awaiting_approval", "completed", "failed", "stale", "canceled"]
AgentStepType = Literal["inspect", "analyze", "tool", "approval", "summary"]
AgentStepStatus = Literal["pending", "running", "completed", "waiting_approval", "skipped", "failed", "canceled"]
AgentStepRiskLevel = Literal["low", "medium", "high"]
AgentExecutionExpectation = Literal["auto", "approval", "manual"]
AgentDecisionType = Literal["confirm", "edit", "skip", "cancel", "safe_only"]

class AssistantActionConfirmRequest(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict)


class AssistantActionUpdateRequest(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict)


class AgentRunDecisionRequest(BaseModel):
    decision: AgentDecisionType
    target_step_id: str | None = None
    updates: dict[str, Any] = Field(default_factory=dict)


class BulkPriorityPrepareRequest(BaseModel):
    priority_ids: list[str] = Field(default_factory=list)


class ConfirmAppointmentSlotRequest(BaseModel):
    slot_index: int


AppointmentStatus = Literal["proposed", "confirmed", "rescheduled", "canceled", "completed", "no_show"]
AppointmentType = Literal["showing", "buyer_consultation", "seller_consultation", "listing_appointment", "follow_up_call"]


class AssistantAttachmentResponse(BaseModel):
    id: str
    kind: AssistantAttachmentKind
    source: str
    file_name: str
    session_id: str | None = None
    message_id: str | None = None
    original_filename: str | None = None
    stored_filename: str | None = None
    content_type: str
    size_bytes: int
    url: str
    caption: str | None = None
    created_at: str


class AssistantAttachmentUploadResponse(BaseModel):
    attachment: AssistantAttachmentResponse


class AssistantSessionSummaryResponse(BaseModel):
    id: str
    title: str | None = None
    route: str | None = None
    summary: str | None = None
    active_run_id: str | None = None
    active_run_status: AgentRunStatus | None = None
    created_at: str
    updated_at: str | None = None


class AssistantPageSelectedEntity(BaseModel):
    type: str
    id: str | int | None = None
    label: str
    route: str | None = None
    status: str | None = None
    meta: list[str] = Field(default_factory=list)


class AssistantPagePanel(BaseModel):
    id: str
    title: str
    summary: str | None = None
    items: list[str] = Field(default_factory=list)
    status: str | None = None


class AssistantPageContext(BaseModel):
    page_key: str
    page_title: str | None = None
    page_summary: str | None = None
    selected_entities: list[AssistantPageSelectedEntity] = Field(default_factory=list)
    panels: list[AssistantPagePanel] = Field(default_factory=list)
    visible_actions: list[str] = Field(default_factory=list)
    visible_text: list[str] = Field(default_factory=list)
    route_hints: list[str] = Field(default_factory=list)


class AssistantContext(BaseModel):
    route: str | None = None
    entity_type: str | None = None
    entity_id: int | None = None
    page_context: AssistantPageContext | None = None


class LeadDuplicateCheckResult(BaseModel):
    status: Literal["clear", "duplicate_email", "duplicate_phone"] = "clear"
    lead_id: int | None = None
    display_name: str | None = None
    route: str | None = None
    reason: str | None = None


class LeadCreateActionPayload(BaseModel):
    full_name: str = Field(min_length=2)
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    lead_type: str | None = None
    notes: str | None = None
    tags: list[str] = Field(default_factory=list)
    preferred_contact_method: str | None = None
    timeline: str | None = None
    budget: int | None = Field(default=None, ge=0)


class CreateLeadResult(BaseModel):
    status: Literal["created", "duplicate_found", "needs_more_info", "invalid"] = "created"
    lead_id: int | None = None
    display_name: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    lead_type: str | None = None
    route: str | None = None
    duplicate: LeadDuplicateCheckResult | None = None
    message: str
    workflow_summary: list[str] = Field(default_factory=list)


class LeadResolutionResult(BaseModel):
    status: Literal["resolved", "not_found", "ambiguous", "context_missing"] = "resolved"
    lead_id: int | None = None
    display_name: str | None = None
    route: str | None = None
    message: str
    matches: list[dict[str, Any]] = Field(default_factory=list)


class UpdateLeadRequest(BaseModel):
    lead_reference: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    lead_type: str | None = None
    budget: int | None = Field(default=None, ge=0)
    timeline: str | None = None


class AppendLeadNoteRequest(BaseModel):
    lead_reference: str | None = None
    note: str = Field(min_length=2)


class AssignLeadOwnerRequest(BaseModel):
    lead_reference: str | None = None
    owner_name: str = Field(min_length=2)


class TagLeadRequest(BaseModel):
    lead_reference: str | None = None
    tags: list[str] = Field(default_factory=list)


class UpdateLeadStageRequest(BaseModel):
    lead_reference: str | None = None
    stage: str = Field(min_length=2)


class AssistantCRMActionResult(BaseModel):
    status: Literal["completed", "blocked", "ambiguous", "not_found", "invalid"] = "completed"
    lead_id: int | None = None
    display_name: str | None = None
    route: str | None = None
    message: str
    changed_fields: list[str] = Field(default_factory=list)


class AssistantActionCardResponse(BaseModel):
    id: str
    tool_name: str
    title: str
    description: str
    status: AssistantActionStatus
    requires_confirmation: bool = False
    route: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    result_payload: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    created_at: str | None = None


class AgentGoal(BaseModel):
    type: AgentGoalType
    goal: str
    scope: str | None = None
    source_message: str | None = None


class AgentPlanStep(BaseModel):
    id: str
    step_type: AgentStepType
    title: str
    description: str
    status: AgentStepStatus = "pending"
    tool_name: str | None = None
    tool_arguments: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    risk_level: AgentStepRiskLevel | None = None
    step_group: str | None = None
    execution_expectation: AgentExecutionExpectation | None = None
    result_payload: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None


class AgentPlan(BaseModel):
    summary: str
    success_criteria: list[str] = Field(default_factory=list)
    steps: list[AgentPlanStep] = Field(default_factory=list)


class AgentRunState(BaseModel):
    status: AgentRunStatus
    current_step_index: int = 0
    waiting_on: str | None = None
    last_error: str | None = None


class AgentRunSummary(BaseModel):
    headline: str
    bullets: list[str] = Field(default_factory=list)
    waiting_for: str | None = None
    title: str | None = None
    completed: list[str] = Field(default_factory=list)
    auto_actions: list[str] = Field(default_factory=list)
    pending_approval: list[str] = Field(default_factory=list)
    insights: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)


class AgentRunStepResponse(BaseModel):
    id: str
    step_index: int
    step_type: AgentStepType
    title: str
    description: str | None = None
    status: AgentStepStatus
    tool_name: str | None = None
    tool_arguments: dict[str, Any] = Field(default_factory=dict)
    result_payload: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    risk_level: AgentStepRiskLevel | None = None
    step_group: str | None = None
    execution_expectation: AgentExecutionExpectation | None = None
    approval_action_id: str | None = None
    error_message: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    completed_at: str | None = None


class AgentRunResponse(BaseModel):
    id: str
    session_id: str
    status: AgentRunStatus
    mode: Literal["manual", "assist", "auto"] = "assist"
    goal: AgentGoal
    context: dict[str, Any] = Field(default_factory=dict)
    plan: AgentPlan
    state: AgentRunState
    steps: list[AgentRunStepResponse] = Field(default_factory=list)
    summary: AgentRunSummary | None = None
    pending_decision: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str | None = None
    completed_at: str | None = None


class AssistantMessageResponse(BaseModel):
    id: str
    session_id: str
    role: AssistantRole
    content: str
    provider: str | None = None
    model: str | None = None
    suggested_prompts: list[str] = Field(default_factory=list)
    actions: list[AssistantActionCardResponse] = Field(default_factory=list)
    attachments: list[AssistantAttachmentResponse] = Field(default_factory=list)
    agent_run: AgentRunResponse | None = None
    created_at: str


class AssistantSessionResponse(BaseModel):
    id: str
    title: str | None = None
    route: str | None = None
    entity_context: dict[str, Any] = Field(default_factory=dict)
    summary: str | None = None
    active_run_id: str | None = None
    active_run_status: AgentRunStatus | None = None
    created_at: str
    updated_at: str | None = None
    attachments: list[AssistantAttachmentResponse] = Field(default_factory=list)
    messages: list[AssistantMessageResponse] = Field(default_factory=list)


class AssistantSessionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    route: str | None = Field(default=None, max_length=255)
    entity_context: dict[str, Any] = Field(default_factory=dict)


class AssistantSessionUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)


class AssistantMessageCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    context: AssistantContext | None = None
    selected_provider: str | None = None
    selected_model: str | None = None
    attachment_ids: list[str] = Field(default_factory=list)


class AssistantPreferenceResponse(BaseModel):
    preferred_provider: str | None = None
    preferred_model: str | None = None
    preferred_ollama_model: str | None = None
    assistant_name: str
    tone_style: str
    confirm_high_risk_actions: bool
    assistant_auto_mode: Literal["manual", "assist", "auto"] = "assist"
    learning_enabled: bool = True


class AssistantPreferenceUpdateRequest(BaseModel):
    preferred_provider: str | None = None
    preferred_model: str | None = None
    preferred_ollama_model: str | None = None
    assistant_name: str | None = Field(default=None, min_length=2, max_length=128)
    tone_style: str | None = Field(default=None, min_length=2, max_length=128)
    confirm_high_risk_actions: bool | None = None
    assistant_auto_mode: Literal["manual", "assist", "auto"] | None = None
    learning_enabled: bool | None = None


class AssistantLearningInsightsResponse(BaseModel):
    learning_enabled: bool = True
    summary: str
    highlights: list[str] = Field(default_factory=list)
    message_insights: list[str] = Field(default_factory=list)
    priority_insights: list[str] = Field(default_factory=list)
    auto_mode_insights: list[str] = Field(default_factory=list)
    updated_at: str | None = None
    sample_count: int = 0


class AssistantProviderStatusResponse(BaseModel):
    selected_provider: str
    selected_model: str
    fallback_provider: str
    providers: list[dict[str, Any]] = Field(default_factory=list)


class AssistantProviderModelsResponse(BaseModel):
    provider: str
    models: list[str] = Field(default_factory=list)


class AssistantCompatibilityMessage(BaseModel):
    role: AssistantRole
    content: str = Field(min_length=1, max_length=6000)


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None
    history: list[AssistantCompatibilityMessage] = Field(default_factory=list)
    context: AssistantContext | None = None
    selected_provider: str | None = None
    selected_model: str | None = None
    attachment_ids: list[str] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    session_id: str
    reply: str
    provider: str
    model: str
    context_summary: str | None = None
    actions: list[AssistantActionCardResponse] = Field(default_factory=list)
    suggested_prompts: list[str] = Field(default_factory=list)
    attachments: list[AssistantAttachmentResponse] = Field(default_factory=list)
    agent_run: AgentRunResponse | None = None
