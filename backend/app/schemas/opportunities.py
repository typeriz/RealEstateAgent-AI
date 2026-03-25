from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


OpportunitySeverity = Literal["info", "warning", "opportunity"]
OpportunityType = Literal["price-drop", "high-demand", "buyer-match", "undervalued"]


class OpportunityResponse(BaseModel):
    id: str
    listing_id: int
    type: OpportunityType
    title: str
    summary: str
    severity: OpportunitySeverity = "opportunity"
    priority: Literal["low", "medium", "high"] = "medium"
    cta_label: str | None = "Open listing"
