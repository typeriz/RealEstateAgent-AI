from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


NotificationPriority = Literal["low", "medium", "high"]


class NotificationResponse(BaseModel):
    id: str
    type: str
    title: str
    message: str
    priority: NotificationPriority
    created_at: str
    read: bool = False
    related_entity_type: str | None = None
    related_entity_id: int | None = None
    action_path: str | None = None
    score: float = 0.0
