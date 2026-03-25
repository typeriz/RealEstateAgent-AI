from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.recommendations import RecommendationResponse
from app.services.proactive_assistant import build_proactive_recommendations
from app.services.recommendation_state_service import apply_recommendation_state


router = APIRouter(prefix="/proactive", tags=["proactive"])


@router.get("/recommendations", response_model=list[RecommendationResponse])
def get_proactive_recommendations_route(
    surface: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    entity_id: int | None = Query(default=None),
    limit: int = Query(default=12, ge=1, le=40),
    db: Session = Depends(get_db),
):
    recommendations = build_proactive_recommendations(
        db,
        surface=surface,
        entity_type=entity_type,
        entity_id=entity_id,
        limit=limit,
    )
    return apply_recommendation_state(recommendations)
