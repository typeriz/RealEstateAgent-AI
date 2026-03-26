from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


TaskPriority = Literal["low", "medium", "high"]
TaskStatus = Literal["open", "in_progress", "completed"]
TaskReviewState = Literal["new", "reviewed", "waiting"]
TaskRecurringRule = Literal["none", "daily", "weekly", "monthly", "sla_followup"]
RelatedEntityType = Literal["listing", "lead", "pipeline"]


class TaskBase(BaseModel):
    team_id: int | None = None
    owner_user_id: int | None = None
    title: str = Field(..., min_length=2)
    due_date: datetime
    priority: TaskPriority = "medium"
    status: TaskStatus = "open"
    review_state: TaskReviewState = "new"
    recurring_rule: TaskRecurringRule = "none"
    related_entity_type: RelatedEntityType
    related_entity_id: int | None = None
    origin_type: str | None = None
    origin_id: str | None = None
    origin_title: str | None = None
    origin_action_path: str | None = None
    notes: str | None = None


class TaskCreateRequest(TaskBase):
    pass


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2)
    due_date: datetime | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    review_state: TaskReviewState | None = None
    recurring_rule: TaskRecurringRule | None = None
    related_entity_type: RelatedEntityType | None = None
    related_entity_id: int | None = None
    origin_type: str | None = None
    origin_id: str | None = None
    origin_title: str | None = None
    origin_action_path: str | None = None
    notes: str | None = None


class TaskBatchUpdateRequest(BaseModel):
    task_ids: list[int] = Field(..., min_length=1)
    status: TaskStatus | None = None
    review_state: TaskReviewState | None = None
    snooze_hours: int | None = Field(default=None, ge=1, le=168)


class TaskResponse(TaskBase):
    id: int
    created_at: str
    updated_at: str | None = None
