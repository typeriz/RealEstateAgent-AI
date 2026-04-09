from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.generated_messages import GeneratedMessageResponse, GeneratedMessageStatus
from app.schemas.recommendations import RecommendationResponse


LeadStage = Literal["new", "contacted", "qualified", "nurturing", "appointment_set", "active_buyer", "active_seller", "touring", "offer", "closed", "lost"]
LeadHeatScore = Literal["hot", "warm", "cold"]
LeadInteractionDirection = Literal["inbound", "outbound", "internal"]
LeadInteractionChannel = Literal["email", "text", "call", "note"]
LeadDraftChannel = Literal["email", "text"]
LeadDraftTone = Literal["professional", "friendly", "urgent", "luxury"]
LeadDraftKind = Literal["first_response", "follow_up", "nurture", "appointment_booking", "offer_support", "listing_intro", "open_house_invite", "check_in", "reactivation"]
LeadStudioDraftKind = Literal["new_lead_intro", "right_to_represent", "simple_reply"]
ReplySuggestionTone = Literal["professional", "friendly", "urgent", "luxury"]
ReplySuggestionStrategy = Literal["auto", "qualify", "book_appointment", "finance", "re_engage", "follow_up"]


class LeadInteractionCreateRequest(BaseModel):
    interaction_type: Literal["note", "call", "email", "tour", "offer"] = "note"
    content: str = Field(..., min_length=2)
    direction: LeadInteractionDirection = "internal"
    channel: LeadInteractionChannel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

class LeadInteractionResponse(BaseModel):
    id: int
    lead_id: int
    interaction_type: str
    direction: LeadInteractionDirection | None = None
    channel: LeadInteractionChannel | None = None
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class LeadNoteResponse(BaseModel):
    id: int
    lead_id: int
    team_id: int | None = None
    author_id: int | None = None
    content: str
    source: str
    is_pinned: bool = False
    tags: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class LeadSendMessageRequest(BaseModel):
    channel: Literal["sms", "email"]
    body: str = Field(..., min_length=2, max_length=5000)
    subject: str | None = Field(default=None, min_length=2, max_length=255)
    provider: str | None = None


class LeadSendMessageResponse(BaseModel):
    lead_id: int
    channel: Literal["sms", "email"]
    provider: str
    status: str
    external_id: str | None = None
    draft_id: str | None = None
    subject: str | None = None
    body: str
    to: str
    route: str
    web_link: str | None = None


class LeadConversationMessageResponse(BaseModel):
    id: str
    direction: LeadInteractionDirection
    channel: LeadInteractionChannel
    content: str
    created_at: str
    author_label: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class LeadQualificationResponse(BaseModel):
    budget: int | None = None
    timeline: str | None = None
    motivation: str | None = None
    financing_status: str | None = None
    location_preference: list[str] = Field(default_factory=list)
    property_type_interest: str | None = None
    readiness: str | None = None


class LeadScoreDetailsResponse(BaseModel):
    category: LeadHeatScore = "cold"
    value: int = 0
    reason: str = ""


class LeadSequenceResponse(BaseModel):
    template: str = ""
    template_id: str | None = None
    enabled: bool = True
    mode: str | None = None
    mode_override: str | None = None
    force_manual: bool = False
    require_review: bool = False
    status: str = ""
    current_step: str = ""
    current_step_index: int = 0
    scheduled_for: str | None = None
    touchpoints: list[str] = Field(default_factory=list)
    pause_on_reply: bool = True
    default_channel: LeadDraftChannel = "email"
    default_tone: LeadDraftTone = "professional"
    execution_status: str = "pending"
    last_executed_at: str | None = None
    review_required: bool = False
    review_reason: str | None = None
    pause_reason: str | None = None
    blocked_reason: str | None = None
    unanswered_outbound_count: int = 0
    last_guardrail_decision: str | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)


class LeadAppointmentIntentResponse(BaseModel):
    ready: bool = False
    confidence: str = "low"
    recommended_type: str | None = None
    suggested_message: str | None = None


class NextBestActionResponse(BaseModel):
    title: str
    reason: str
    priority: str
    kind: str


class LeadCreateRequest(BaseModel):
    name: str = Field(..., min_length=2)
    phone: str | None = None
    email: str | None = None
    budget: int | None = Field(default=None, ge=0)
    preferences: str | list[str] | None = None
    stage: LeadStage = "new"
    notes: str | None = None
    property_address: str | None = None
    source: str = "website"
    last_contacted_at: datetime | None = None
    next_follow_up_at: datetime | None = None
    lead_message: str = ""
    agent_name: str = "Agent"
    reply: str | None = None


class LeadUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2)
    phone: str | None = None
    email: str | None = None
    budget: int | None = Field(default=None, ge=0)
    preferences: str | list[str] | None = None
    stage: LeadStage | None = None
    notes: str | None = None
    property_address: str | None = None
    source: str | None = None
    last_contacted_at: datetime | None = None
    next_follow_up_at: datetime | None = None
    lead_message: str | None = None
    agent_name: str | None = None
    reply: str | None = None


class LeadReplyRequest(BaseModel):
    lead_name: str
    lead_message: str = Field(..., min_length=4)
    property_address: str
    agent_name: str
    email: str | None = None
    source: str = "website"
    status: LeadStage = "new"
    budget: int | None = None
    phone: str | None = None
    preferences: str | list[str] | None = None
    notes: str | None = None
    next_follow_up_at: datetime | None = None


class LeadReplyResponse(BaseModel):
    id: int | None = None
    reply: str


class LeadFollowUpGenerateRequest(BaseModel):
    tone: str = "warm"


class LeadConversionDraftGenerateRequest(BaseModel):
    channel: LeadDraftChannel = "email"
    tone: LeadDraftTone = "professional"
    draft_kind: LeadDraftKind = "follow_up"


class LeadStudioDraftGenerateRequest(BaseModel):
    draft_kind: LeadStudioDraftKind = "new_lead_intro"
    tone: LeadDraftTone = "professional"
    goal: str | None = Field(default=None, max_length=240)
    extra_instructions: str | None = Field(default=None, max_length=2000)


class LeadStudioPresetSuggestionResponse(BaseModel):
    id: str
    draft_kind: LeadStudioDraftKind
    tone: LeadDraftTone
    goal: str
    label: str
    description: str
    badge: str
    preview_subject: str
    preview_body: str
    reason: str
    ai_informed: bool = False


class LeadStudioEventRequest(BaseModel):
    event_type: Literal["preset_selected", "mail_opened", "draft_generated", "draft_edited_saved", "draft_sent_ready", "draft_sent"]
    preset_id: str | None = None
    draft_kind: LeadStudioDraftKind | None = None
    tone: LeadDraftTone | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LeadStudioEventResponse(BaseModel):
    event_type: Literal["preset_selected", "mail_opened", "draft_generated", "draft_edited_saved", "draft_sent_ready", "draft_sent"]
    preset_id: str | None = None
    draft_kind: LeadStudioDraftKind | None = None
    tone: LeadDraftTone | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class LeadStudioMetricSummaryResponse(BaseModel):
    preset_id: str
    lead_count: int = 0
    selected_count: int = 0
    generated_count: int = 0
    edited_saved_count: int = 0
    mail_opened_count: int = 0
    sent_ready_count: int = 0
    sent_count: int = 0
    mail_open_rate: float = 0.0
    sent_rate: float = 0.0


class ReplySuggestionRequest(BaseModel):
    tone: ReplySuggestionTone = "friendly"
    strategy: ReplySuggestionStrategy = "auto"
    count: int = Field(default=3, ge=2, le=4)


class ReplySuggestionResponse(BaseModel):
    id: str
    text: str
    strategy: ReplySuggestionStrategy
    tone: ReplySuggestionTone
    confidence: float = 0.0
    source_context_summary: str | None = None
    learning_applied: bool = False
    learning_explanation: str | None = None
    learning_confidence: float | None = None
    generated_at: str


class LeadDraftUpdateRequest(BaseModel):
    subject: str | None = None
    body: str | None = None
    tone: str | None = None
    status: GeneratedMessageStatus | None = None
    log_interaction: bool = True


class LeadIntakeSourceResponse(BaseModel):
    id: str
    label: str
    description: str


class LeadInboundCreateRequest(BaseModel):
    source: str = "manual"
    sequence_template_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class LeadSequenceTemplateStageRequest(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    delay_hours: int = Field(ge=0, le=720)


class LeadSequenceTemplateResponse(BaseModel):
    id: str
    name: str
    description: str | None = None
    default_channel: LeadDraftChannel = "email"
    default_tone: LeadDraftTone = "professional"
    pause_on_reply: bool = True
    stages: list[LeadSequenceTemplateStageRequest] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None


class LeadSequenceTemplateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    default_channel: LeadDraftChannel | None = None
    default_tone: LeadDraftTone | None = None
    pause_on_reply: bool | None = None
    stages: list[LeadSequenceTemplateStageRequest] | None = None


class LeadAutomationRunResponse(BaseModel):
    processed_leads: int
    drafts_prepared: int
    messages_sent: int
    review_queued: int = 0
    blocked_sequences: int = 0
    paused_sequences: int
    completed_sequences: int
    auto_send_enabled: bool


class LeadResponse(BaseModel):
    id: int
    team_id: int | None = None
    assigned_agent_id: int | None = None
    assigned_agent_email: str | None = None
    name: str
    phone: str | None = None
    email: str | None = None
    budget: int | None = None
    preferences: list[str] = Field(default_factory=list)
    stage: LeadStage
    heat_score: LeadHeatScore = "cold"
    notes: str | None = None
    property_address: str | None = None
    source: str
    last_contacted_at: str | None = None
    next_follow_up_at: str | None = None
    next_best_action: str | None = None
    created_at: str
    updated_at: str | None = None
    latest_reply: str | None = None
    latest_message_preview: str | None = None
    unread_count: int = 0
    reply_needed: bool = False
    ai_summary: str | None = None
    tags: list[str] = Field(default_factory=list)
    qualification_summary: LeadQualificationResponse = Field(default_factory=LeadQualificationResponse)
    score_details: LeadScoreDetailsResponse = Field(default_factory=LeadScoreDetailsResponse)
    next_best_actions: list[NextBestActionResponse] = Field(default_factory=list)
    follow_up_sequence: LeadSequenceResponse = Field(default_factory=LeadSequenceResponse)
    appointment_intent: LeadAppointmentIntentResponse = Field(default_factory=LeadAppointmentIntentResponse)
    conversation_messages: list[LeadConversationMessageResponse] = Field(default_factory=list)
    interactions: list[LeadInteractionResponse] = Field(default_factory=list)
    crm_notes: list[LeadNoteResponse] = Field(default_factory=list)
    recommendations: list[RecommendationResponse] = Field(default_factory=list)
    followup_drafts: list[GeneratedMessageResponse] = Field(default_factory=list)


class LeadSummaryResponse(BaseModel):
    id: int
    team_id: int | None = None
    assigned_agent_id: int | None = None
    assigned_agent_email: str | None = None
    name: str
    phone: str | None = None
    email: str | None = None
    budget: int | None = None
    preferences: list[str] = Field(default_factory=list)
    stage: LeadStage
    heat_score: LeadHeatScore = "cold"
    notes: str | None = None
    property_address: str | None = None
    source: str
    last_contacted_at: str | None = None
    next_follow_up_at: str | None = None
    next_best_action: str | None = None
    created_at: str
    latest_message_preview: str | None = None
    unread_count: int = 0
    reply_needed: bool = False
    ai_summary: str | None = None
    tags: list[str] = Field(default_factory=list)
    score_details: LeadScoreDetailsResponse = Field(default_factory=LeadScoreDetailsResponse)

    @field_validator("preferences", mode="before")
    @classmethod
    def normalize_preferences(cls, value):
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return [item.strip() for item in str(value).split(",") if item.strip()]
