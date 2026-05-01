from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db import (
    create_pipeline_item,
    delete_pipeline_item,
    get_lead_by_id,
    get_listing_by_id,
    get_all_pipeline_items,
    get_pipeline_item_by_id,
    update_pipeline_item,
)
from app.schemas.pipeline import PipelineItemCreateRequest, PipelineItemResponse, PipelineItemUpdateRequest
from app.schemas.recommendations import RecommendationResponse
from app.services.pipeline_scoring import compute_probability, confidence_label


router = APIRouter(prefix="/pipeline", tags=["pipeline"])


def _ensure_team_links(db: Session, payload: dict, *, team_id: int) -> None:
    lead_id = payload.get("lead_id")
    if lead_id is not None and get_lead_by_id(db, int(lead_id), team_id=team_id) is None:
        raise HTTPException(status_code=404, detail="Lead not found")

    listing_id = payload.get("listing_id")
    if listing_id is not None and get_listing_by_id(db, int(listing_id), team_id=team_id) is None:
        raise HTTPException(status_code=404, detail="Listing not found")


def _serialize_item(item) -> PipelineItemResponse:
    stage_reference = item.stage_updated_at or item.updated_at or item.created_at or datetime.now(timezone.utc)
    days_in_stage = max((datetime.now(timezone.utc) - stage_reference.replace(tzinfo=timezone.utc)).days, 0) if stage_reference.tzinfo is None else max((datetime.now(timezone.utc) - stage_reference).days, 0)
    probability = compute_probability(
        stage=item.stage,
        days_in_stage=days_in_stage,
        has_next_action=bool(item.next_action),
        lead_heat_score=None,
        current_probability=item.probability,
    )
    return PipelineItemResponse(
        id=item.id,
        title=item.title,
        stage=item.stage,
        deal_value=item.deal_value,
        probability=probability,
        lead_id=item.lead_id,
        listing_id=item.listing_id,
        client_name=item.client_name,
        next_action=item.next_action,
        days_in_stage=days_in_stage,
        confidence_label=confidence_label(probability),
        at_risk=probability < 0.5,
        stage_updated_at=item.stage_updated_at.isoformat() if item.stage_updated_at else datetime.now(timezone.utc).isoformat(),
        created_at=item.created_at.isoformat() if item.created_at else datetime.now(timezone.utc).isoformat(),
        updated_at=item.updated_at.isoformat() if item.updated_at else None,
        recommendations=[
            RecommendationResponse(
                id=f"deal-{item.id}",
                title=item.next_action or f"Advance {item.title}",
                reason="Deal probability reflects stage age and whether a concrete next action is logged.",
                priority="high" if probability < 0.5 else "medium",
                related_entity_type="deal",
                related_entity_id=item.id,
                cta_label="Open pipeline",
            )
        ],
    )


@router.get("/", response_model=list[PipelineItemResponse])
def list_pipeline_items(
    lead_id: int | None = Query(default=None),
    listing_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    items = get_all_pipeline_items(db, team_id=current_user.team_id)
    filtered = []
    for item in items:
        if lead_id is not None and item.lead_id != lead_id:
            continue
        if listing_id is not None and item.listing_id != listing_id:
            continue
        filtered.append(item)
    return [_serialize_item(item) for item in filtered]


@router.post("/", response_model=PipelineItemResponse)
def create_pipeline_item_route(request: PipelineItemCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    payload = request.model_dump()
    payload["team_id"] = current_user.team_id
    _ensure_team_links(db, payload, team_id=current_user.team_id)
    payload["stage_updated_at"] = datetime.now(timezone.utc)
    item = create_pipeline_item(db, payload)
    return _serialize_item(item)


@router.get("/{item_id}", response_model=PipelineItemResponse)
def get_pipeline_item_route(item_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    item = get_pipeline_item_by_id(db, item_id, team_id=current_user.team_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Pipeline item not found")
    return _serialize_item(item)


@router.put("/{item_id}", response_model=PipelineItemResponse)
def update_pipeline_item_route(item_id: int, request: PipelineItemUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    payload = request.model_dump(exclude_none=True)
    _ensure_team_links(db, payload, team_id=current_user.team_id)
    if "stage" in payload:
        payload["stage_updated_at"] = datetime.now(timezone.utc)
    item = update_pipeline_item(db, item_id, payload, team_id=current_user.team_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Pipeline item not found")
    return _serialize_item(item)


@router.delete("/{item_id}")
def delete_pipeline_item_route(item_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    if not delete_pipeline_item(db, item_id, team_id=current_user.team_id):
        raise HTTPException(status_code=404, detail="Pipeline item not found")
    return {"ok": True}
