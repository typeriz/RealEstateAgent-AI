from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db.recommendation_state import get_recommendation_state, update_recommendation_state
from app.schemas.recommendations import RecommendationHistoryItemResponse, RecommendationStateUpdateRequest
from app.services.assistant_learning import record_recommendation_feedback, reconcile_learning_state


router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("/state")
def list_recommendation_state_route():
    return get_recommendation_state()


@router.get("/history", response_model=list[RecommendationHistoryItemResponse])
def list_recommendation_history_route(
    related_entity_type: str | None = Query(default=None),
    related_entity_id: int | None = Query(default=None),
):
    items: list[RecommendationHistoryItemResponse] = []
    for recommendation_id, payload in get_recommendation_state().items():
        if related_entity_type and payload.get("related_entity_type") != related_entity_type:
            continue
        if related_entity_id is not None and int(payload.get("related_entity_id") or 0) != related_entity_id:
            continue
        items.append(
            RecommendationHistoryItemResponse(
                id=recommendation_id,
                recommendation_type=payload.get("recommendation_type"),
                title=payload.get("title"),
                reason=payload.get("reason"),
                related_entity_type=payload.get("related_entity_type"),
                related_entity_id=int(payload["related_entity_id"]) if payload.get("related_entity_id") else None,
                entity_label=payload.get("entity_label"),
                action_path=payload.get("action_path"),
                suggested_prompt=payload.get("suggested_prompt"),
                source_signals=payload.get("source_signals", []) or [],
                status=payload.get("status", "open"),
                last_action=payload.get("last_action"),
                snoozed_until=payload.get("snoozed_until"),
                suppressed_until=payload.get("suppressed_until"),
                acknowledged_at=payload.get("acknowledged_at"),
                updated_at=payload.get("updated_at"),
                resolved_task_id=int(payload["resolved_task_id"]) if payload.get("resolved_task_id") else None,
                resolved_task_title=payload.get("resolved_task_title"),
                resolution_path=payload.get("resolution_path"),
            )
        )
    items.sort(key=lambda item: item.updated_at or "", reverse=True)
    return items


@router.put("/{recommendation_id}/state")
def update_recommendation_state_route(
    recommendation_id: str,
    request: RecommendationStateUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    now = datetime.now(timezone.utc)
    payload: dict[str, str | None] = {
        "status": request.status,
        "updated_at": now.isoformat(),
        "acknowledged_at": now.isoformat() if request.status != "open" else None,
        "last_action": request.status,
        "recommendation_type": request.recommendation_type,
        "title": request.title,
        "reason": request.reason,
        "related_entity_type": request.related_entity_type,
        "related_entity_id": str(request.related_entity_id) if request.related_entity_id is not None else None,
        "entity_label": request.entity_label,
        "action_path": request.action_path,
        "suggested_prompt": request.suggested_prompt,
        "source_signals": request.source_signals or None,
        "resolved_task_id": str(request.resolved_task_id) if request.resolved_task_id is not None else None,
        "resolved_task_title": request.resolved_task_title,
        "resolution_path": request.resolution_path,
    }
    if request.status == "snoozed":
        hours = request.snooze_hours or 4
        payload["snoozed_until"] = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
        payload["suppressed_until"] = payload["snoozed_until"]
    elif request.status == "done":
        payload["snoozed_until"] = None
        payload["suppressed_until"] = (now + timedelta(hours=18)).isoformat()
    elif request.status == "not_relevant":
        payload["snoozed_until"] = None
        payload["suppressed_until"] = (now + timedelta(days=7)).isoformat()
    else:
        payload["snoozed_until"] = None
        payload["suppressed_until"] = None
    updated = update_recommendation_state(recommendation_id, payload)
    signal = {
        "done": "recommendation_done",
        "snoozed": "recommendation_snoozed",
        "not_relevant": "recommendation_dismissed",
    }.get(request.status, "recommendation_open")
    record_recommendation_feedback(
        db,
        recommendation_id=recommendation_id,
        team_id=current_user.team_id,
        user_id=current_user.id,
        action_type=request.recommendation_type or "recommendation",
        signal=signal,
        metadata={
            "title": request.title,
            "related_entity_type": request.related_entity_type,
            "related_entity_id": request.related_entity_id,
            "source_signals": request.source_signals,
        },
    )
    reconcile_learning_state(db, team_id=current_user.team_id, user_id=current_user.id)
    db.commit()
    return updated
