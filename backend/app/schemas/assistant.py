from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


AssistantRole = Literal["user", "assistant", "system"]
AssistantActionStatus = Literal["completed", "pending_confirmation", "failed"]
AssistantAttachmentKind = Literal["pdf", "image"]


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


class AssistantPreferenceUpdateRequest(BaseModel):
    preferred_provider: str | None = None
    preferred_model: str | None = None
    preferred_ollama_model: str | None = None
    assistant_name: str | None = Field(default=None, min_length=2, max_length=128)
    tone_style: str | None = Field(default=None, min_length=2, max_length=128)
    confirm_high_risk_actions: bool | None = None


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
