from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


InsightSeverity = Literal["info", "warning", "opportunity"]


class InsightResponse(BaseModel):
    id: str
    type: str
    title: str
    summary: str
    severity: InsightSeverity = "info"
