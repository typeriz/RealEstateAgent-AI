from pydantic import BaseModel, Field
from typing import Any, Literal
from datetime import datetime

class OperationalPriority(BaseModel):
    id: str
    type: Literal["reply", "task", "appointment", "doc", "workflow", "crm", "pipeline", "deal"]
    title: str
    description: str
    urgency: Literal["low", "medium", "high", "critical"]
    related_entity_type: str | None = None
    related_entity_id: int | str | None = None
    recommended_action: str | None = None
    action_prompt: str | None = None
    tool_name: str | None = None
    tool_arguments: dict[str, Any] | None = None
    confidence_score: float = 0.0
    supporting_signals: list[str] = Field(default_factory=list)
    priority_score: float = 0.0
    learning_applied: bool = False
    learning_explanation: str | None = None
    learning_confidence: float | None = None

class PriorityGroup(BaseModel):
    type: str # e.g. "Leads needing replies", "Hot leads"
    items: list[OperationalPriority]

class DailyIntelligenceBrief(BaseModel):
    summary: str
    hot_leads_count: int = 0
    overdue_tasks_count: int = 0
    upcoming_events_count: int = 0
    deals_at_risk_count: int = 0
    unread_messages_count: int = 0
    pending_documents_count: int = 0
    priority_items: list[OperationalPriority] = Field(default_factory=list)
    priority_groups: list[PriorityGroup] = Field(default_factory=list)
    generated_at: str

class AutopilotSettings(BaseModel):
    mode: Literal["manual", "assist", "auto"] = "assist"
    enabled: bool = True
    notifications_enabled: bool = True

class SnoozedPriority(BaseModel):
    priority_id: str
    snoozed_until: datetime

class AutopilotSignal(BaseModel):
    id: str
    type: str # e.g. "message.inbound", "lead.stale"
    source_entity_type: str
    source_entity_id: int | str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = Field(default_factory=dict)

class ActionPlan(BaseModel):
    id: str
    title: str
    description: str
    steps: list[dict[str, Any]] # sequence of tool calls
    status: Literal["pending", "in_progress", "completed", "failed"] = "pending"

class AssistantOperationalContext(BaseModel):
    """
    The structured context provided directly to the LLM system prompt.
    """
    timestamp_utc: str
    local_time_str: str
    active_user_name: str | None = None
    active_user_role: str | None = None
    
    # Aggregates
    total_leads_waiting: int = 0
    total_tasks_overdue: int = 0
    total_messages_unread: int = 0
    events_today: int = 0
    
    # Specific items (top N)
    urgent_tasks: list[dict[str, Any]] = Field(default_factory=list)
    attention_leads: list[dict[str, Any]] = Field(default_factory=list)
    calendar_today: list[dict[str, Any]] = Field(default_factory=list)
    active_deals: list[dict[str, Any]] = Field(default_factory=list)
    
    # Global state insights
    system_insight: str | None = None

class IntelligenceEntityContext(BaseModel):
    """
    Backward compatibility wrapper if needed.
    """
    id: str
    type: Literal["lead", "task", "calendar", "document", "pipeline", "mail", "deal"]
    label: str
    urgency: Literal["low", "medium", "high", "critical"]
    reason: str
    action_route: str | None = None
    action_prompt: str | None = None
    tool_name: str | None = None
    tool_arguments: dict[str, Any] | None = None
    priority_score: float = 0.0
