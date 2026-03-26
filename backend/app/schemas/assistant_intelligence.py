from pydantic import BaseModel, Field
from typing import Any, Literal
from datetime import datetime

class IntelligenceEntityContext(BaseModel):
    id: str
    type: Literal["lead", "task", "calendar", "document", "pipeline", "mail"]
    label: str
    urgency: Literal["low", "medium", "high", "critical"]
    reason: str
    action_route: str | None = None
    action_prompt: str | None = None

class DailyIntelligenceBrief(BaseModel):
    summary: str
    hot_leads_count: int = 0
    overdue_tasks_count: int = 0
    upcoming_events_count: int = 0
    deals_at_risk_count: int = 0
    unread_messages_count: int = 0
    pending_documents_count: int = 0
    priority_items: list[IntelligenceEntityContext] = Field(default_factory=list)
    generated_at: str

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
