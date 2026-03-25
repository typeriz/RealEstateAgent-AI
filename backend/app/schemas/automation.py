from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


AutomationAggressiveness = Literal["conservative", "balanced", "aggressive"]
AutomationMode = Literal["manual_only", "review_before_send", "safe_auto_send"]


class AutomationPreferencesBase(BaseModel):
    agent_key: str = "primary-agent"
    quiet_hours_enabled: bool = True
    quiet_hours_start: str = Field(default="21:00", pattern=r"^\d{2}:\d{2}$")
    quiet_hours_end: str = Field(default="07:00", pattern=r"^\d{2}:\d{2}$")
    escalation_delay_hours: int = Field(default=24, ge=1, le=168)
    sla_enabled: bool = True
    recurring_task_generation_enabled: bool = True
    allow_weekend_automation: bool = True
    automation_aggressiveness: AutomationAggressiveness = "balanced"
    automation_mode: AutomationMode = "review_before_send"
    safe_auto_send_enabled: bool = False
    max_unanswered_outbound: int = Field(default=2, ge=1, le=5)
    human_review_on_financing: bool = True
    human_review_on_negative_sentiment: bool = True
    stage_sla_hours: dict[str, int] = Field(
        default_factory=lambda: {
            "new": 4,
            "contacted": 24,
            "touring": 12,
            "offer": 8,
            "pending": 24,
        }
    )


class AutomationPreferencesResponse(AutomationPreferencesBase):
    updated_at: str | None = None


class AutomationPreferencesUpdateRequest(BaseModel):
    quiet_hours_enabled: bool | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    escalation_delay_hours: int | None = Field(default=None, ge=1, le=168)
    sla_enabled: bool | None = None
    recurring_task_generation_enabled: bool | None = None
    allow_weekend_automation: bool | None = None
    automation_aggressiveness: AutomationAggressiveness | None = None
    automation_mode: AutomationMode | None = None
    safe_auto_send_enabled: bool | None = None
    max_unanswered_outbound: int | None = Field(default=None, ge=1, le=5)
    human_review_on_financing: bool | None = None
    human_review_on_negative_sentiment: bool | None = None
    stage_sla_hours: dict[str, int] | None = None


class AutomationProviderSetupResponse(BaseModel):
    shared_webhook_secret_configured: bool
    facebook_signature_ready: bool
    twilio_signature_ready: bool
    twilio_send_ready: bool
    auto_send_enabled: bool
    docs_path: str
    endpoints: dict[str, str]
    cards: list[dict] = Field(default_factory=list)


class AutomationWorkerUpdateRequest(BaseModel):
    enabled: bool | None = None
    interval_seconds: int | None = Field(default=None, ge=60, le=86400)


class LeadAutomationPerformanceResponse(BaseModel):
    lead_id: int
    lead_name: str
    source: str
    current_sequence_stage: str
    sequence_template_id: str | None = None
    sequence_template_name: str | None = None
    automation_enabled: bool
    total_messages_attempted: int
    total_messages_sent: int
    total_delivery_failures: int
    reply_detected: bool
    sequence_completed: bool
    sequence_paused: bool
    last_automation_run_at: str | None = None
    next_scheduled_run_at: str | None = None
    last_outcome_summary: str
    appointment_booked: bool
    performance_status: str
    response_rate: float
    reply_latency_hours: float | None = None
    message_count_before_reply: int | None = None
    conversion_ready: bool
    high_engagement: bool
    action_path: str
    automation_mode: AutomationMode = "review_before_send"
    automation_mode_override: AutomationMode | None = None
    review_required_count: int = 0
    blocked_reason: str | None = None


class AutomationReviewQueueItemResponse(BaseModel):
    lead_id: int
    lead_name: str
    draft_id: str
    channel: str
    body_preview: str
    created_at: str | None = None
    sequence_step: str | None = None
    template: str | None = None
    review_reason: str
    safety_decision: str
    action_path: str


class LeadAutomationStateUpdateRequest(BaseModel):
    enabled: bool | None = None
    force_manual: bool | None = None
    require_review: bool | None = None
    pause_reason: str | None = None
    automation_mode: AutomationMode | Literal["default"] | None = None
    sequence_template_id: str | None = None


class ReviewQueueDecisionRequest(BaseModel):
    action: Literal["approve_send", "discard", "pause_automation", "mark_manual"]
    provider: str | None = None
