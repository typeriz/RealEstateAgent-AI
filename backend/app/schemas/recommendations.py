from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


RecommendationPriority = Literal["critical", "high", "medium", "low"]
RecommendationEntityType = Literal["property", "lead", "deal", "task", "document", "conversation", "dashboard"]
RecommendationStatus = Literal["open", "done", "snoozed", "not_relevant"]


class RecommendationResponse(BaseModel):
    id: str
    recommendation_type: str | None = None
    title: str
    reason: str
    priority: RecommendationPriority
    related_entity_type: RecommendationEntityType | None = None
    related_entity_id: int | None = None
    entity_label: str | None = None
    cta_label: str | None = None
    action_path: str | None = None
    suggested_prompt: str | None = None
    source_signals: list[str] = Field(default_factory=list)
    surface_targets: list[str] = Field(default_factory=list)
    confidence: float | None = None
    score: float = 0.0
    tool_name: str | None = None
    tool_arguments: dict[str, Any] | None = None
    priority_score: float = 0.0
    status: RecommendationStatus = "open"
    snoozed_until: str | None = None
    suppressed_until: str | None = None
    acknowledged_at: str | None = None
    resolved_task_id: int | None = None
    resolved_task_title: str | None = None
    resolution_path: str | None = None
    learning_applied: bool = False
    learning_explanation: str | None = None
    learning_confidence: float | None = None


class RecommendationStateUpdateRequest(BaseModel):
    status: RecommendationStatus
    snooze_hours: int | None = None
    recommendation_type: str | None = None
    title: str | None = None
    reason: str | None = None
    related_entity_type: RecommendationEntityType | None = None
    related_entity_id: int | None = None
    entity_label: str | None = None
    action_path: str | None = None
    suggested_prompt: str | None = None
    source_signals: list[str] = Field(default_factory=list)
    resolved_task_id: int | None = None
    resolved_task_title: str | None = None
    resolution_path: str | None = None


class RecommendationHistoryItemResponse(BaseModel):
    id: str
    recommendation_type: str | None = None
    title: str | None = None
    reason: str | None = None
    related_entity_type: RecommendationEntityType | None = None
    related_entity_id: int | None = None
    entity_label: str | None = None
    action_path: str | None = None
    suggested_prompt: str | None = None
    source_signals: list[str] = Field(default_factory=list)
    status: RecommendationStatus = "open"
    last_action: RecommendationStatus | None = None
    snoozed_until: str | None = None
    suppressed_until: str | None = None
    acknowledged_at: str | None = None
    updated_at: str | None = None
    resolved_task_id: int | None = None
    resolved_task_title: str | None = None
    resolution_path: str | None = None
