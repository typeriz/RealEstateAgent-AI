from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


AssistantRole = Literal["user", "assistant", "system"]
AssistantActionStatus = Literal["completed", "pending_confirmation", "failed"]
AssistantAttachmentKind = Literal["pdf", "image"]

class AssistantActionConfirmRequest(BaseModel):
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
    created_at: str
    updated_at: str | None = None


class AssistantContext(BaseModel):
    route: str | None = None
    entity_type: str | None = None
    entity_id: int | None = None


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
    created_at: str


class AssistantSessionResponse(BaseModel):
    id: str
    title: str | None = None
    route: str | None = None
    entity_context: dict[str, Any] = Field(default_factory=dict)
    summary: str | None = None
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


class AssistantPreferenceUpdateRequest(BaseModel):
    preferred_provider: str | None = None
    preferred_model: str | None = None
    preferred_ollama_model: str | None = None
    assistant_name: str | None = Field(default=None, min_length=2, max_length=128)
    tone_style: str | None = Field(default=None, min_length=2, max_length=128)
    confirm_high_risk_actions: bool | None = None
    assistant_auto_mode: Literal["manual", "assist", "auto"] | None = None


class AssistantProviderStatusResponse(BaseModel):
    selected_provider: str
    selected_model: str
    fallback_provider: str
    providers: list[dict[str, Any]] = Field(default_factory=list)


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
