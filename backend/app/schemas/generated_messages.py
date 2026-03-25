from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


GeneratedMessageType = Literal["followup", "listing-kit", "email", "text"]
GeneratedMessageStatus = Literal["draft", "approved", "sent-ready", "sent"]


class GeneratedMessageResponse(BaseModel):
    id: str
    type: GeneratedMessageType
    subject: str | None = None
    body: str
    tone: str | None = None
    channel: str | None = None
    template: str | None = None
    status: GeneratedMessageStatus = "draft"
    metadata: dict[str, Any] = Field(default_factory=dict)
