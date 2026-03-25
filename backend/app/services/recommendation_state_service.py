from __future__ import annotations

from datetime import datetime

from app.db.automation_log import append_automation_event
from app.db.recommendation_state import get_recommendation_state
from app.schemas.recommendations import RecommendationResponse


def apply_recommendation_state(recommendations: list[RecommendationResponse]) -> list[RecommendationResponse]:
    state = get_recommendation_state()
    now = datetime.utcnow()
    visible: list[RecommendationResponse] = []
    for recommendation in recommendations:
        item_state = state.get(recommendation.id, {})
        status = item_state.get("status", "open")
        snoozed_until = item_state.get("snoozed_until")
        suppressed_until = item_state.get("suppressed_until")
        acknowledged_at = item_state.get("acknowledged_at")
        recommendation.status = status  # type: ignore[assignment]
        recommendation.snoozed_until = snoozed_until
        recommendation.suppressed_until = suppressed_until
        recommendation.acknowledged_at = acknowledged_at
        if _is_future_timestamp(suppressed_until, now):
            append_automation_event(
                event_type="recommendation-suppressed",
                title=f"Suppressed recommendation: {recommendation.title}",
                summary="This recommendation is currently suppressed and will stay out of the queue until its suppression window expires.",
                severity="info",
                related_entity_type=recommendation.related_entity_type,
                related_entity_id=recommendation.related_entity_id,
                action_path=recommendation.action_path,
                dedupe_key=f"suppressed-{recommendation.id}",
                dedupe_minutes=180,
            )
            continue
        if status == "snoozed" and _is_future_timestamp(snoozed_until, now):
            append_automation_event(
                event_type="recommendation-suppressed",
                title=f"Snoozed recommendation: {recommendation.title}",
                summary="This recommendation was snoozed by the agent and is temporarily held out of the active queue.",
                severity="info",
                related_entity_type=recommendation.related_entity_type,
                related_entity_id=recommendation.related_entity_id,
                action_path=recommendation.action_path,
                dedupe_key=f"snoozed-{recommendation.id}",
                dedupe_minutes=180,
            )
            continue
        recommendation.status = "open"  # type: ignore[assignment]
        recommendation.snoozed_until = None
        recommendation.suppressed_until = None
        visible.append(recommendation)
    return visible


def _is_future_timestamp(value: str | None, now: datetime) -> bool:
    if not value:
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None) > now
    except Exception:
        return False
