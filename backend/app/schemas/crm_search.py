from __future__ import annotations
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field

class CRMSearchConstraint(BaseModel):
    field: str
    operator: str  # eq, gt, lt, contains, recent
    value: Any
    reason: Optional[str] = "Specified in query"

class CRMSearchIntent(BaseModel):
    query: str
    entities: List[str] = Field(default_factory=lambda: ["lead"])
    note_keywords: List[str] = Field(default_factory=list)
    constraints: List[CRMSearchConstraint] = Field(default_factory=list)
    limit: int = Field(default=5)
    explain: bool = Field(default=True)

class CRMMatchReason(BaseModel):
    signal: str  # structured_field, note_memory, timeline, intelligence
    reason: str
    snippet: Optional[str] = None
    score_contribution: float

class CRMSearchResult(BaseModel):
    lead_id: int
    lead_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    status: str
    heat_score: str
    match_reasons: List[CRMMatchReason]
    total_score: float
    explanation: str
    route: str

class IntelligenceQueryPlan(BaseModel):
    intent: CRMSearchIntent
    explanation: str
