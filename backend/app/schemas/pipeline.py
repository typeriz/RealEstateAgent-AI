from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.recommendations import RecommendationResponse


PipelineStage = Literal["lead", "showing", "offer", "pending", "closed"]


class PipelineItemBase(BaseModel):
    title: str = Field(..., min_length=2)
    stage: PipelineStage = "lead"
    deal_value: int = Field(..., ge=0)
    probability: float | None = Field(default=None, ge=0, le=1)
    lead_id: int | None = None
    listing_id: int | None = None
    client_name: str | None = None
    next_action: str | None = None


class PipelineItemCreateRequest(PipelineItemBase):
    pass


class PipelineItemUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2)
    stage: PipelineStage | None = None
    deal_value: int | None = Field(default=None, ge=0)
    probability: float | None = Field(default=None, ge=0, le=1)
    lead_id: int | None = None
    listing_id: int | None = None
    client_name: str | None = None
    next_action: str | None = None


class PipelineItemResponse(PipelineItemBase):
    id: int
    days_in_stage: int
    confidence_label: str | None = None
    at_risk: bool = False
    stage_updated_at: str
    created_at: str
    updated_at: str | None = None
    recommendations: list[RecommendationResponse] = Field(default_factory=list)
