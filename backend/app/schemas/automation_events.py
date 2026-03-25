from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


AutomationSeverity = Literal["info", "warning", "critical"]


class AutomationEventResponse(BaseModel):
    id: str
    event_type: str
    title: str
    summary: str
    severity: AutomationSeverity
    created_at: str
    related_entity_type: str | None = None
    related_entity_id: str | None = None
    action_path: str | None = None
    metadata: dict = {}


class AutomationAnalyticsResponse(BaseModel):
    worker_runs: int
    escalations: int
    holds: int
    sla_tasks_created: int
    suppressed_recommendations: int


class AutomationWorkerStatusResponse(BaseModel):
    enabled: bool
    interval_seconds: int
    last_started_at: str | None = None
    last_completed_at: str | None = None
    last_error: str | None = None
    last_sequence_summary: dict | None = None
