from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SavedViewResponse(BaseModel):
    id: str
    name: str
    route: str = "workspace"
    filters: dict[str, str]
    created_at: str
    watch_status: Literal["active", "paused", "archived"] = "active"
    last_refreshed_at: str | None = None
    last_error: str | None = None


class SavedViewCreateRequest(BaseModel):
    name: str = Field(..., min_length=2)
    route: str = "workspace"
    filters: dict[str, str] = Field(default_factory=dict)


class SavedViewUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2)
    filters: dict[str, str] | None = None
    watch_status: Literal["active", "paused", "archived"] | None = None
    last_refreshed_at: str | None = None
    last_error: str | None = None
