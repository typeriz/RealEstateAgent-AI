from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any, Iterable
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.agent_learning import (
    ActionConfidenceScore,
    ActionFeedbackEvent,
    AgentActionOutcome,
    AgentLearningProfile,
    LeadInteractionProfile,
    MessagePatternStats,
)
from app.models.assistant_action import AssistantAction
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_preference import AssistantPreference
from app.models.lead import Lead
from app.models.lead_interaction import LeadInteraction
from app.models.task import Task
from app.schemas.assistant import AssistantLearningInsightsResponse
from app.schemas.assistant_intelligence import OperationalPriority
from app.schemas.leads import ReplySuggestionResponse
from app.schemas.recommendations import RecommendationResponse
from app.services.assistant_auto_mode import get_action_policy


MESSAGE_SAMPLE_THRESHOLD = 5
PRIORITY_SAMPLE_THRESHOLD = 10
AUTO_MODE_SAMPLE_THRESHOLD = 15
AUTO_MODE_CONFIDENCE_THRESHOLD = 0.70
LEARNING_SCORE_CAP = 0.15
MESSAGE_REPLY_WINDOW = timedelta(hours=48)
APPOINTMENT_WINDOW = timedelta(days=7)
TASK_GRACE_WINDOW = timedelta(hours=24)
REJECTION_WINDOW = timedelta(days=14)
DEFAULT_TEAM_LEARNING_EPOCH = 0


@dataclass(frozen=True)
class LearningAutoDecision:
    allowed: bool
    explanation: str | None = None
    confidence: float | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat().replace("+00:00", "Z")


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _bucket_message_length(text: Any) -> str | None:
    normalized = _normalize_text(text)
    if not normalized:
        return None
    words = len(normalized.split())
    if words <= 12:
        return "short"
    if words <= 28:
        return "medium"
    return "long"


def _bucket_follow_up_delay(next_follow_up_at: datetime | str | None, created_at: datetime) -> str | None:
    if next_follow_up_at is None:
        return None
    if isinstance(next_follow_up_at, str):
        try:
            parsed = datetime.fromisoformat(next_follow_up_at.replace("Z", "+00:00"))
        except ValueError:
            return None
        next_follow_up_at = parsed
    aware = next_follow_up_at if next_follow_up_at.tzinfo else next_follow_up_at.replace(tzinfo=timezone.utc)
    delta = aware - created_at
    hours = delta.total_seconds() / 3600
    if hours <= 1:
        return "within_1h"
    if hours <= 4:
        return "within_4h"
    if hours <= 24:
        return "within_24h"
    return "later"


def _assistant_preference(db: Session, team_id: int | None, user_id: int | None) -> AssistantPreference | None:
    if user_id is not None:
        preference = (
            db.query(AssistantPreference)
            .filter(AssistantPreference.user_id == user_id)
            .order_by(AssistantPreference.id.asc())
            .first()
        )
        if preference is not None:
            return preference
    if team_id is not None:
        return (
            db.query(AssistantPreference)
            .filter(AssistantPreference.team_id == team_id, AssistantPreference.user_id.is_(None))
            .order_by(AssistantPreference.id.asc())
            .first()
        )
    return None


def learning_enabled_for_scope(db: Session, team_id: int | None, user_id: int | None) -> bool:
    preference = _assistant_preference(db, team_id, user_id)
    if preference is None:
        return True
    return bool(getattr(preference, "learning_enabled", True))


def _get_or_create_profile(db: Session, team_id: int, user_id: int | None) -> AgentLearningProfile:
    profile = (
        db.query(AgentLearningProfile)
        .filter(AgentLearningProfile.team_id == team_id, AgentLearningProfile.user_id == user_id)
        .order_by(AgentLearningProfile.id.asc())
        .first()
    )
    if profile is not None:
        return profile
    profile = AgentLearningProfile(
        id=uuid4().hex,
        team_id=team_id,
        user_id=user_id,
        learning_epoch=DEFAULT_TEAM_LEARNING_EPOCH if user_id is None else 0,
        learning_enabled=True,
        aggregate_data={},
        insights_payload={},
    )
    db.add(profile)
    db.flush()
    return profile


def _current_user_epoch(db: Session, team_id: int | None, user_id: int | None) -> int:
    if team_id is None or user_id is None:
        return 0
    return _get_or_create_profile(db, team_id, user_id).learning_epoch


def _resolve_lead(db: Session, context: dict[str, Any], raw_input: dict[str, Any], result_payload: dict[str, Any], entity_type: str | None, entity_id: str | None) -> Lead | None:
    lead_id: int | None = None
    for candidate in (
        raw_input.get("lead_id"),
        result_payload.get("lead_id"),
        context.get("entity_id") if context.get("entity_type") == "lead" else None,
    ):
        if isinstance(candidate, int):
            lead_id = candidate
            break
        if isinstance(candidate, str) and candidate.isdigit():
            lead_id = int(candidate)
            break
    if lead_id is None and entity_type == "lead" and entity_id and str(entity_id).isdigit():
        lead_id = int(entity_id)
    if lead_id is None and raw_input.get("related_entity_type") == "lead":
        related_id = raw_input.get("related_entity_id")
        if isinstance(related_id, int):
            lead_id = related_id
    if lead_id is None:
        return None
    return db.query(Lead).filter(Lead.id == lead_id).first()


def _window_for_action(action_type: str) -> timedelta:
    if action_type in {"sendEmail", "sendLeadMessage", "sendSms", "createLeadFollowup"}:
        return MESSAGE_REPLY_WINDOW
    if action_type in {"createCalendarEvent", "proposeAppointmentSlots", "confirmAppointment"}:
        return APPOINTMENT_WINDOW
    if action_type in {"createTask", "createReminder", "updateTask", "completeTask", "completeLeadTask"}:
        return TASK_GRACE_WINDOW
    return timedelta(hours=24)


def _context_key(action_type: str, snapshot: dict[str, Any]) -> str:
    parts = [action_type]
    for key in ("lead_stage", "lead_heat", "channel", "length_bucket", "delay_bucket"):
        value = snapshot.get(key)
        if value:
            parts.append(f"{key}:{value}")
    return "|".join(parts)


def _build_snapshot(
    db: Session,
    *,
    action_type: str,
    raw_input: dict[str, Any],
    result_payload: dict[str, Any],
    context: dict[str, Any],
    entity_type: str | None,
    entity_id: str | None,
) -> tuple[Lead | None, dict[str, Any]]:
    lead = _resolve_lead(db, context, raw_input, result_payload, entity_type, entity_id)
    created_at = _now()
    body = raw_input.get("body") or result_payload.get("body") or result_payload.get("preview", {}).get("body")
    tone_style = raw_input.get("tone") or result_payload.get("tone") or context.get("assistant_tone_style")
    channel = raw_input.get("channel")
    if not channel and action_type in {"sendEmail", "createLeadFollowup"}:
        channel = "email"
    if not channel and action_type in {"sendSms", "sendLeadMessage"}:
        channel = raw_input.get("channel") or "sms"
    snapshot = {
        "route": context.get("route"),
        "entity_type": context.get("entity_type") or entity_type,
        "entity_id": context.get("entity_id") or entity_id,
        "assistant_auto_mode": context.get("assistant_auto_mode"),
        "channel": channel,
        "tone_style": tone_style,
        "length_bucket": _bucket_message_length(body),
        "message_length": len(str(body or "").strip()),
        "lead_stage": getattr(lead, "status", None),
        "lead_heat": getattr(lead, "heat_score", None),
        "delay_bucket": _bucket_follow_up_delay(getattr(lead, "next_follow_up_at", None), created_at) if lead else None,
        "related_entity_type": raw_input.get("related_entity_type") or entity_type,
        "related_entity_id": raw_input.get("related_entity_id") or entity_id,
    }
    return lead, snapshot


def _find_outcome(
    db: Session,
    *,
    action_id: str | None = None,
    run_step_id: str | None = None,
    recommendation_id: str | None = None,
) -> AgentActionOutcome | None:
    query = db.query(AgentActionOutcome)
    if action_id is not None:
        found = query.filter(AgentActionOutcome.action_id == action_id).order_by(AgentActionOutcome.created_at.desc()).first()
        if found is not None:
            return found
    if run_step_id is not None:
        found = query.filter(AgentActionOutcome.run_step_id == run_step_id).order_by(AgentActionOutcome.created_at.desc()).first()
        if found is not None:
            return found
    if recommendation_id is not None:
        return query.filter(AgentActionOutcome.recommendation_id == recommendation_id).order_by(AgentActionOutcome.created_at.desc()).first()
    return None


def _create_or_update_outcome(
    db: Session,
    *,
    action_id: str | None,
    run_id: str | None,
    run_step_id: str | None,
    recommendation_id: str | None,
    session_id: str | None,
    message_id: str | None,
    team_id: int | None,
    user_id: int | None,
    lead_id: int | None,
    action_type: str,
    status: str,
    channel: str | None,
    context_key: str,
    context_snapshot: dict[str, Any],
    created_at: datetime | None = None,
) -> AgentActionOutcome:
    outcome = _find_outcome(db, action_id=action_id, run_step_id=run_step_id, recommendation_id=recommendation_id)
    if outcome is None:
        outcome = AgentActionOutcome(
            id=uuid4().hex,
            action_id=action_id,
            run_id=run_id,
            run_step_id=run_step_id,
            recommendation_id=recommendation_id,
            session_id=session_id,
            message_id=message_id,
            team_id=team_id,
            user_id=user_id,
            lead_id=lead_id,
            action_type=action_type,
            status=status,
            channel=channel,
            context_key=context_key,
            context_snapshot=context_snapshot,
            learning_epoch=_current_user_epoch(db, team_id, user_id),
        )
        db.add(outcome)
    else:
        outcome.status = status
        outcome.team_id = team_id
        outcome.user_id = user_id
        outcome.lead_id = lead_id
        outcome.channel = channel
        outcome.context_key = context_key
        outcome.context_snapshot = context_snapshot
    reference_time = created_at or _now()
    outcome.success_window_ends_at = reference_time + _window_for_action(action_type)
    return outcome


def _feedback_weight(signal: str) -> float:
    if signal in {"confirmed_quickly", "recommendation_done", "task_completed"}:
        return 0.5
    if signal in {"edited_heavily", "recommendation_dismissed", "recommendation_repeated_rejection", "skipped", "canceled"}:
        return -0.7
    if signal in {"recommendation_snoozed", "edited"}:
        return -0.25
    return 0.0


def record_feedback_event(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    lead_id: int | None,
    action_type: str,
    event_type: str,
    signal: str,
    action_id: str | None = None,
    run_id: str | None = None,
    run_step_id: str | None = None,
    recommendation_id: str | None = None,
    context_key: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> ActionFeedbackEvent:
    outcome = _find_outcome(db, action_id=action_id, run_step_id=run_step_id, recommendation_id=recommendation_id)
    event = ActionFeedbackEvent(
        id=uuid4().hex,
        outcome_id=outcome.id if outcome is not None else None,
        team_id=team_id,
        user_id=user_id,
        lead_id=lead_id,
        action_id=action_id,
        run_id=run_id,
        run_step_id=run_step_id,
        recommendation_id=recommendation_id,
        action_type=action_type,
        context_key=context_key,
        event_type=event_type,
        signal=signal,
        weight=_feedback_weight(signal),
        event_metadata=dict(metadata or {}),
    )
    db.add(event)
    return event


def record_assistant_action_created(db: Session, action: AssistantAction, context: dict[str, Any]) -> None:
    if action.tool_name == "reviewCurrentPage":
        return
    lead, snapshot = _build_snapshot(
        db,
        action_type=action.tool_name,
        raw_input=dict(action.input_payload or {}),
        result_payload=dict(action.result_payload or {}),
        context=context,
        entity_type=action.entity_type,
        entity_id=action.entity_id,
    )
    policy = get_action_policy(action.tool_name, dict(action.input_payload or {}))
    if not policy.is_mutation and action.tool_name not in {"createLeadFollowup"}:
        return
    status = "pending" if action.status == "pending_confirmation" else "neutral" if action.status == "failed" else "pending"
    outcome = _create_or_update_outcome(
        db,
        action_id=action.id,
        run_id=None,
        run_step_id=None,
        recommendation_id=None,
        session_id=action.session_id,
        message_id=action.message_id,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        lead_id=lead.id if lead else None,
        action_type=action.tool_name,
        status=status,
        channel=snapshot.get("channel"),
        context_key=_context_key(action.tool_name, snapshot),
        context_snapshot=snapshot,
        created_at=action.created_at if action.created_at else None,
    )
    if action.status == "pending_confirmation":
        record_feedback_event(
            db,
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
            lead_id=lead.id if lead else None,
            action_type=action.tool_name,
            event_type="prepared",
            signal="awaiting_confirmation",
            action_id=action.id,
            context_key=outcome.context_key,
            metadata={
                "title": action.title,
                "channel": snapshot.get("channel"),
                "tone_style": snapshot.get("tone_style"),
                "length_bucket": snapshot.get("length_bucket"),
                "delay_bucket": snapshot.get("delay_bucket"),
            },
        )


def _similarity_ratio(original: Any, updated: Any) -> float:
    return SequenceMatcher(a=_normalize_text(original), b=_normalize_text(updated)).ratio()


def record_assistant_action_confirmation(
    db: Session,
    action: AssistantAction,
    *,
    context: dict[str, Any],
    original_input: dict[str, Any],
    updates: dict[str, Any] | None = None,
) -> None:
    lead, snapshot = _build_snapshot(
        db,
        action_type=action.tool_name,
        raw_input=dict(action.input_payload or {}),
        result_payload=dict(action.result_payload or {}),
        context=context,
        entity_type=action.entity_type,
        entity_id=action.entity_id,
    )
    outcome = _create_or_update_outcome(
        db,
        action_id=action.id,
        run_id=None,
        run_step_id=None,
        recommendation_id=None,
        session_id=action.session_id,
        message_id=action.message_id,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        lead_id=lead.id if lead else None,
        action_type=action.tool_name,
        status="pending",
        channel=snapshot.get("channel"),
        context_key=_context_key(action.tool_name, snapshot),
        context_snapshot=snapshot,
        created_at=action.created_at if action.created_at else None,
    )
    if action.created_at:
        action_created_at = action.created_at if action.created_at.tzinfo else action.created_at.replace(tzinfo=timezone.utc)
        if (_now() - action_created_at) <= timedelta(minutes=10):
            record_feedback_event(
                db,
                team_id=context.get("team_id"),
                user_id=context.get("user_id"),
                lead_id=lead.id if lead else None,
                action_type=action.tool_name,
                event_type="confirm",
                signal="confirmed_quickly",
                action_id=action.id,
                context_key=outcome.context_key,
                metadata={"confirmed_at": _iso(action.confirmed_at)},
            )
    effective_updates = dict(updates or {})
    if effective_updates:
        tracked_fields = ("body", "subject", "title", "description")
        changed = False
        heavy_edit = False
        for field in tracked_fields:
            if field in effective_updates and _normalize_text(effective_updates[field]) != _normalize_text(original_input.get(field)):
                changed = True
                if _similarity_ratio(original_input.get(field), effective_updates[field]) < 0.72:
                    heavy_edit = True
        if changed:
            record_feedback_event(
                db,
                team_id=context.get("team_id"),
                user_id=context.get("user_id"),
                lead_id=lead.id if lead else None,
                action_type=action.tool_name,
                event_type="edit",
                signal="edited_heavily" if heavy_edit else "edited",
                action_id=action.id,
                context_key=outcome.context_key,
                metadata={"fields": sorted(effective_updates.keys())},
            )


def record_agent_run_step_outcome(
    db: Session,
    *,
    run_id: str,
    run_step_id: str,
    session_id: str,
    message_id: str | None,
    action_type: str,
    team_id: int | None,
    user_id: int | None,
    raw_input: dict[str, Any],
    result_payload: dict[str, Any],
    context: dict[str, Any],
    status: str,
) -> AgentActionOutcome | None:
    if action_type == "reviewCurrentPage":
        return None
    lead, snapshot = _build_snapshot(
        db,
        action_type=action_type,
        raw_input=raw_input,
        result_payload=result_payload,
        context=context,
        entity_type=str(context.get("entity_type")) if context.get("entity_type") else None,
        entity_id=str(context.get("entity_id")) if context.get("entity_id") is not None else None,
    )
    policy = get_action_policy(action_type, raw_input)
    if not policy.is_mutation and action_type not in {"createLeadFollowup"}:
        return None
    normalized_status = status
    if status == "waiting_approval":
        normalized_status = "pending"
    elif status == "completed" and action_type in {
        "createTask",
        "createReminder",
        "updateTask",
        "completeTask",
        "completeLeadTask",
        "createCalendarEvent",
        "confirmAppointment",
        "proposeAppointmentSlots",
        "sendLeadMessage",
        "sendEmail",
        "sendSms",
        "createLeadFollowup",
    }:
        normalized_status = "pending"
    outcome = _create_or_update_outcome(
        db,
        action_id=None,
        run_id=run_id,
        run_step_id=run_step_id,
        recommendation_id=None,
        session_id=session_id,
        message_id=message_id,
        team_id=team_id,
        user_id=user_id,
        lead_id=lead.id if lead else None,
        action_type=action_type,
        status=normalized_status,
        channel=snapshot.get("channel"),
        context_key=_context_key(action_type, snapshot),
        context_snapshot=snapshot,
    )
    return outcome


def record_agent_run_feedback(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    lead_id: int | None = None,
    run_id: str,
    run_step_id: str,
    action_type: str,
    decision: str | None = None,
    signal: str | None = None,
    session_id: str | None = None,
    context: dict[str, Any] | None = None,
    context_key: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    signal_map = {
        "skip": "skipped",
        "cancel": "canceled",
        "edit": "edited",
        "safe_only": "skipped",
    }
    signal = signal or signal_map.get(decision or "")
    if signal is None:
        return
    resolved_lead_id = lead_id
    resolved_context_key = context_key
    if context:
        if resolved_lead_id is None and context.get("entity_type") == "lead":
            entity_id = context.get("entity_id")
            if isinstance(entity_id, int):
                resolved_lead_id = entity_id
            elif isinstance(entity_id, str) and entity_id.isdigit():
                resolved_lead_id = int(entity_id)
        if resolved_context_key is None:
            _, snapshot = _build_snapshot(
                db,
                action_type=action_type,
                raw_input={},
                result_payload={},
                context=context,
                entity_type=str(context.get("entity_type")) if context.get("entity_type") else None,
                entity_id=str(context.get("entity_id")) if context.get("entity_id") is not None else None,
            )
            resolved_context_key = _context_key(action_type, snapshot)
    event_metadata = dict(metadata or {})
    if session_id:
        event_metadata.setdefault("session_id", session_id)
    record_feedback_event(
        db,
        team_id=team_id,
        user_id=user_id,
        lead_id=resolved_lead_id,
        action_type=action_type,
        event_type="runtime_decision",
        signal=signal,
        run_id=run_id,
        run_step_id=run_step_id,
        context_key=resolved_context_key,
        metadata=event_metadata,
    )


def record_recommendation_feedback(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    recommendation_id: str,
    recommendation_type: str | None = None,
    related_entity_id: int | None = None,
    status: str | None = None,
    source_signals: list[str] | None = None,
    action_type: str | None = None,
    signal: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    if team_id is None:
        return
    action_type = recommendation_type or action_type or "recommendation"
    if related_entity_id is None:
        raw_related_id = (metadata or {}).get("related_entity_id")
        if isinstance(raw_related_id, int):
            related_entity_id = raw_related_id
        elif isinstance(raw_related_id, str) and raw_related_id.isdigit():
            related_entity_id = int(raw_related_id)
    if source_signals is None:
        raw_signals = (metadata or {}).get("source_signals")
        if isinstance(raw_signals, list):
            source_signals = [str(item) for item in raw_signals if str(item).strip()]
    if status is None:
        status = {
            "recommendation_done": "done",
            "recommendation_snoozed": "snoozed",
            "recommendation_dismissed": "not_relevant",
            "recommendation_open": "open",
        }.get(signal or "", "open")
    repeated_rejections = False
    if status in {"not_relevant", "snoozed"}:
        cutoff = _now() - REJECTION_WINDOW
        recent = (
            db.query(ActionFeedbackEvent)
            .filter(
                ActionFeedbackEvent.team_id == team_id,
                ActionFeedbackEvent.action_type == action_type,
                ActionFeedbackEvent.recommendation_id == recommendation_id,
                ActionFeedbackEvent.created_at >= cutoff,
                ActionFeedbackEvent.signal.in_(["recommendation_dismissed", "recommendation_snoozed"]),
            )
            .count()
        )
        repeated_rejections = recent >= 1
    outcome = _create_or_update_outcome(
        db,
        action_id=None,
        run_id=None,
        run_step_id=None,
        recommendation_id=recommendation_id,
        session_id=None,
        message_id=None,
        team_id=team_id,
        user_id=user_id,
        lead_id=related_entity_id,
        action_type=action_type,
        status="success" if status == "done" else "negative" if status == "not_relevant" else "neutral",
        channel=None,
        context_key="|".join([action_type, *(source_signals or [])[:2]])[:255],
        context_snapshot={"source_signals": source_signals or []},
    )
    signal = signal or {
        "done": "recommendation_done",
        "snoozed": "recommendation_snoozed",
        "not_relevant": "recommendation_dismissed",
    }.get(status)
    if signal:
        record_feedback_event(
            db,
            team_id=team_id,
            user_id=user_id,
            lead_id=related_entity_id,
            action_type=action_type,
            event_type="recommendation",
            signal=signal,
            recommendation_id=recommendation_id,
            context_key=outcome.context_key,
            metadata=metadata,
        )
    if repeated_rejections:
        record_feedback_event(
            db,
            team_id=team_id,
            user_id=user_id,
            lead_id=related_entity_id,
            action_type=action_type,
            event_type="recommendation",
            signal="recommendation_repeated_rejection",
            recommendation_id=recommendation_id,
            context_key=outcome.context_key,
            metadata=metadata,
        )


def _feedback_weight_totals(events: Iterable[ActionFeedbackEvent]) -> tuple[float, float]:
    positive = 0.0
    negative = 0.0
    for event in events:
        if event.weight > 0:
            positive += event.weight
        elif event.weight < 0:
            negative += abs(event.weight)
    return positive, negative


def reconcile_learning_state(db: Session, *, team_id: int | None = None, user_id: int | None = None) -> None:
    query = db.query(AgentActionOutcome).filter(AgentActionOutcome.status == "pending")
    if team_id is not None:
        query = query.filter(AgentActionOutcome.team_id == team_id)
    if user_id is not None:
        query = query.filter(AgentActionOutcome.user_id == user_id)
    pending = query.order_by(AgentActionOutcome.created_at.asc()).all()
    now = _now()
    touched_teams: set[int] = set()
    touched_pairs: set[tuple[int, int]] = set()
    for outcome in pending:
        if outcome.team_id is not None:
            touched_teams.add(outcome.team_id)
        if outcome.team_id is not None and outcome.user_id is not None:
            touched_pairs.add((outcome.team_id, outcome.user_id))
        snapshot = dict(outcome.context_snapshot or {})
        resolved = False
        if outcome.lead_id is not None and outcome.action_type in {"sendEmail", "sendLeadMessage", "sendSms", "createLeadFollowup"}:
            latest_inbound = (
                db.query(LeadInteraction)
                .filter(
                    LeadInteraction.lead_id == outcome.lead_id,
                    LeadInteraction.direction == "inbound",
                    LeadInteraction.created_at >= outcome.created_at,
                )
                .order_by(LeadInteraction.created_at.desc())
                .first()
            )
            if latest_inbound is not None:
                outcome.status = "success"
                outcome.resolved_at = latest_inbound.created_at if latest_inbound.created_at else now
                resolved = True
        if not resolved and outcome.action_type in {"createTask", "createReminder", "updateTask", "completeTask", "completeLeadTask"}:
            task_id = snapshot.get("task_id") or snapshot.get("related_entity_id")
            if isinstance(task_id, str) and task_id.isdigit():
                task_id = int(task_id)
            task = db.query(Task).filter(Task.id == task_id).first() if isinstance(task_id, int) else None
            if task is not None and task.status == "completed":
                due_reference = task.due_date if task.due_date.tzinfo else task.due_date.replace(tzinfo=timezone.utc)
                outcome.status = "success" if now <= due_reference + TASK_GRACE_WINDOW else "neutral"
                outcome.resolved_at = now
                resolved = True
            elif task is not None:
                due_reference = task.due_date if task.due_date.tzinfo else task.due_date.replace(tzinfo=timezone.utc)
                if now > due_reference + TASK_GRACE_WINDOW:
                    outcome.status = "negative"
                    outcome.resolved_at = now
                    resolved = True
        if not resolved and outcome.action_type in {"createCalendarEvent", "proposeAppointmentSlots", "confirmAppointment"}:
            event_id = snapshot.get("event_id") or snapshot.get("related_entity_id")
            event = None
            if isinstance(event_id, str):
                event = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == event_id).first()
            elif isinstance(event_id, int):
                event = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == str(event_id)).first()
            if event is not None and event.status in {"confirmed", "completed"}:
                outcome.status = "success"
                outcome.resolved_at = now
                resolved = True
        if not resolved and outcome.success_window_ends_at and outcome.success_window_ends_at <= now:
            outcome.status = "negative" if outcome.action_type in {"sendEmail", "sendLeadMessage", "sendSms"} else "neutral"
            outcome.resolved_at = now
    if touched_teams:
        for scoped_team_id in sorted(touched_teams):
            refresh_learning_aggregates(db, scoped_team_id, user_id=None)
        for scoped_team_id, scoped_user_id in sorted(touched_pairs):
            refresh_learning_aggregates(db, scoped_team_id, user_id=scoped_user_id)


def _resolved_outcomes_for_scope(db: Session, *, team_id: int, user_id: int | None) -> list[AgentActionOutcome]:
    query = db.query(AgentActionOutcome).filter(AgentActionOutcome.team_id == team_id, AgentActionOutcome.status.in_(["success", "neutral", "negative", "canceled"]))
    if user_id is None:
        return query.all()
    epoch = _current_user_epoch(db, team_id, user_id)
    return query.filter(AgentActionOutcome.user_id == user_id, AgentActionOutcome.learning_epoch == epoch).all()


def _feedback_events_for_scope(db: Session, *, team_id: int, user_id: int | None) -> list[ActionFeedbackEvent]:
    query = db.query(ActionFeedbackEvent).filter(ActionFeedbackEvent.team_id == team_id)
    if user_id is not None:
        query = query.filter(ActionFeedbackEvent.user_id == user_id)
    return query.all()


def _safe_divide(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _delete_scope_rows(db: Session, model: Any, *, team_id: int, user_id: int | None) -> None:
    db.query(model).filter(model.team_id == team_id, model.user_id == user_id).delete(synchronize_session=False)


def _rate_explanation(label: str, success_rate: float, sample_count: int) -> str:
    pct = round(success_rate * 100)
    return f"{label} has worked about {pct}% of the time across {sample_count} comparable runs."


def refresh_learning_aggregates(db: Session, team_id: int, *, user_id: int | None) -> AgentLearningProfile:
    profile = _get_or_create_profile(db, team_id, user_id)
    profile.learning_enabled = learning_enabled_for_scope(db, team_id, user_id)
    outcomes = _resolved_outcomes_for_scope(db, team_id=team_id, user_id=user_id)
    events = _feedback_events_for_scope(db, team_id=team_id, user_id=user_id)
    _delete_scope_rows(db, MessagePatternStats, team_id=team_id, user_id=user_id)
    _delete_scope_rows(db, ActionConfidenceScore, team_id=team_id, user_id=user_id)
    _delete_scope_rows(db, LeadInteractionProfile, team_id=team_id, user_id=user_id)

    message_groups: dict[tuple[str | None, str | None, str | None, str | None], dict[str, Any]] = {}
    action_groups: dict[tuple[str, str], dict[str, Any]] = {}
    lead_groups: dict[int, dict[str, Any]] = {}

    for outcome in outcomes:
        snapshot = dict(outcome.context_snapshot or {})
        if outcome.lead_id is not None:
            lead_entry = lead_groups.setdefault(outcome.lead_id, {"sample_count": 0, "success_count": 0, "neutral_count": 0, "negative_count": 0, "channels": set()})
            lead_entry["sample_count"] += 1
            lead_entry[f"{outcome.status}_count"] = lead_entry.get(f"{outcome.status}_count", 0) + 1
            if outcome.channel:
                lead_entry["channels"].add(outcome.channel)
        if outcome.action_type in {"sendEmail", "sendLeadMessage", "sendSms", "createLeadFollowup"}:
            key = (outcome.channel, snapshot.get("tone_style"), snapshot.get("length_bucket"), snapshot.get("delay_bucket"))
            entry = message_groups.setdefault(key, {"sample_count": 0, "success_count": 0, "neutral_count": 0, "negative_count": 0, "last_outcome_at": None})
            entry["sample_count"] += 1
            entry[f"{outcome.status}_count"] = entry.get(f"{outcome.status}_count", 0) + 1
            entry["last_outcome_at"] = max(filter(None, [entry.get("last_outcome_at"), outcome.resolved_at or outcome.updated_at]), default=None)
        action_key = (outcome.action_type, outcome.context_key or outcome.action_type)
        action_entry = action_groups.setdefault(action_key, {"sample_count": 0, "success_count": 0, "neutral_count": 0, "negative_count": 0})
        action_entry["sample_count"] += 1
        normalized_status = outcome.status if outcome.status in {"success", "neutral", "negative"} else "neutral"
        action_entry[f"{normalized_status}_count"] = action_entry.get(f"{normalized_status}_count", 0) + 1

    feedback_map: dict[tuple[str, str], list[ActionFeedbackEvent]] = {}
    message_feedback_map: dict[tuple[str | None, str | None, str | None, str | None], list[ActionFeedbackEvent]] = {}
    for event in events:
        event_key = (event.action_type, event.context_key or event.action_type)
        feedback_map.setdefault(event_key, []).append(event)
        meta = dict(event.event_metadata or {})
        message_key = (
            meta.get("channel"),
            meta.get("tone_style"),
            meta.get("length_bucket"),
            meta.get("delay_bucket"),
        )
        if any(message_key):
            message_feedback_map.setdefault(message_key, []).append(event)

    best_message: tuple[float, str] | None = None
    for (channel, tone_style, length_bucket, delay_bucket), counts in message_groups.items():
        feedback_positive, feedback_negative = _feedback_weight_totals(message_feedback_map.get((channel, tone_style, length_bucket, delay_bucket), []))
        effective_success = counts.get("success_count", 0) + feedback_positive
        effective_samples = counts.get("sample_count", 0) + feedback_positive + feedback_negative
        success_rate = _safe_divide(effective_success, effective_samples)
        label = ", ".join(item for item in [str(channel or "").upper() if channel else None, tone_style, length_bucket, delay_bucket] if item)
        explanation = _rate_explanation(label or "This message pattern", success_rate, counts.get("sample_count", 0))
        db.add(
            MessagePatternStats(
                id=uuid4().hex,
                team_id=team_id,
                user_id=user_id,
                channel=channel,
                tone_style=tone_style,
                length_bucket=length_bucket,
                delay_bucket=delay_bucket,
                sample_count=counts.get("sample_count", 0),
                success_count=counts.get("success_count", 0),
                neutral_count=counts.get("neutral_count", 0),
                negative_count=counts.get("negative_count", 0),
                success_rate=success_rate,
                explanation=explanation,
                last_outcome_at=counts.get("last_outcome_at"),
            )
        )
        if counts.get("sample_count", 0) >= MESSAGE_SAMPLE_THRESHOLD and (best_message is None or success_rate > best_message[0]):
            best_message = (success_rate, explanation)

    best_action: tuple[float, str] | None = None
    for (action_type, context_key), counts in action_groups.items():
        feedback_positive, feedback_negative = _feedback_weight_totals(feedback_map.get((action_type, context_key), []))
        effective_success = counts.get("success_count", 0) + feedback_positive
        effective_samples = counts.get("sample_count", 0) + feedback_positive + feedback_negative
        success_rate = _safe_divide(effective_success, effective_samples)
        confidence = min(max(success_rate, 0.0), 1.0)
        explanation = _rate_explanation(action_type.replace("_", " "), confidence, counts.get("sample_count", 0))
        db.add(
            ActionConfidenceScore(
                id=uuid4().hex,
                team_id=team_id,
                user_id=user_id,
                action_type=action_type,
                context_key=context_key,
                sample_count=counts.get("sample_count", 0),
                success_count=counts.get("success_count", 0),
                neutral_count=counts.get("neutral_count", 0),
                negative_count=counts.get("negative_count", 0),
                success_rate=success_rate,
                confidence_score=confidence,
                explanation=explanation,
            )
        )
        if counts.get("sample_count", 0) >= PRIORITY_SAMPLE_THRESHOLD and (best_action is None or confidence > best_action[0]):
            best_action = (confidence, explanation)

    best_lead: tuple[int, dict[str, Any]] | None = None
    for lead_id, counts in lead_groups.items():
        sample_count = counts.get("sample_count", 0)
        success_count = counts.get("success_count", 0)
        neutral_count = counts.get("neutral_count", 0)
        negative_count = counts.get("negative_count", 0)
        profile_payload = {
            "favorite_channels": sorted(counts.get("channels", set())),
            "success_rate": _safe_divide(success_count, sample_count),
        }
        db.add(
            LeadInteractionProfile(
                id=uuid4().hex,
                team_id=team_id,
                user_id=user_id,
                lead_id=lead_id,
                sample_count=sample_count,
                success_count=success_count,
                neutral_count=neutral_count,
                negative_count=negative_count,
                profile_payload=profile_payload,
            )
        )
        if best_lead is None or sample_count > best_lead[1].get("sample_count", 0):
            best_lead = (lead_id, counts)

    highlight_lines: list[str] = []
    message_insights: list[str] = []
    priority_insights: list[str] = []
    auto_mode_insights: list[str] = []
    if best_message is not None:
        message_insights.append(best_message[1])
        highlight_lines.append(best_message[1].replace("This message pattern", "Your best message pattern"))
    if best_action is not None:
        priority_insights.append(best_action[1])
        highlight_lines.append(best_action[1].replace(" has worked", " is being prioritized because it has worked"))
    best_auto = next(
        (
            item
            for item in sorted(
                [
                    row
                    for row in db.query(ActionConfidenceScore)
                    .filter(
                        ActionConfidenceScore.team_id == team_id,
                        ActionConfidenceScore.user_id == user_id,
                        ActionConfidenceScore.sample_count >= AUTO_MODE_SAMPLE_THRESHOLD,
                    )
                    .all()
                ],
                key=lambda row: row.confidence_score,
                reverse=True,
            )
            if row.confidence_score >= AUTO_MODE_CONFIDENCE_THRESHOLD and not get_action_policy(row.action_type, {}).is_external
        ),
        None,
    )
    if best_auto is not None:
        auto_mode_insights.append(f"{best_auto.action_type} is trusted for safe automation at about {round(best_auto.confidence_score * 100)}% confidence.")
    elif outcomes:
        auto_mode_insights.append("Auto mode still needs more successful low-risk samples before expanding safe automation.")
    if best_lead is not None and best_lead[1].get("sample_count", 0) >= 3:
        success_rate = _safe_divide(best_lead[1].get("success_count", 0), best_lead[1].get("sample_count", 0))
        highlight_lines.append(f"Similar work around one of your active leads has succeeded about {round(success_rate * 100)}% of the time.")

    profile.sample_count = len(outcomes)
    profile.aggregate_data = {
        "message_insights": message_insights,
        "priority_insights": priority_insights,
        "auto_mode_insights": auto_mode_insights,
        "best_message_success_rate": best_message[0] if best_message is not None else None,
        "best_action_confidence": best_action[0] if best_action is not None else None,
    }
    profile.insights_payload = {
        "summary": "The assistant is still gathering outcome data." if not outcomes else "The assistant is using recent outcomes to improve timing, message style, and action ranking.",
        "highlights": highlight_lines[:4],
        "message_insights": message_insights[:3],
        "priority_insights": priority_insights[:3],
        "auto_mode_insights": auto_mode_insights[:3],
    }
    profile.last_reconciled_at = _now()
    db.flush()
    return profile


def build_learning_insights(db: Session, *, team_id: int, user_id: int | None) -> AssistantLearningInsightsResponse:
    reconcile_learning_state(db, team_id=team_id, user_id=user_id)
    team_profile = refresh_learning_aggregates(db, team_id, user_id=None)
    user_profile = refresh_learning_aggregates(db, team_id, user_id=user_id) if user_id is not None else team_profile
    active_profile = user_profile if user_profile.sample_count else team_profile
    insights = dict(active_profile.insights_payload or {})
    return AssistantLearningInsightsResponse(
        learning_enabled=learning_enabled_for_scope(db, team_id, user_id),
        summary=str(insights.get("summary") or "The assistant is still gathering outcome data."),
        highlights=[str(item) for item in list(insights.get("highlights") or []) if str(item).strip()],
        message_insights=[str(item) for item in list(insights.get("message_insights") or []) if str(item).strip()],
        priority_insights=[str(item) for item in list(insights.get("priority_insights") or []) if str(item).strip()],
        auto_mode_insights=[str(item) for item in list(insights.get("auto_mode_insights") or []) if str(item).strip()],
        updated_at=_iso(active_profile.updated_at),
        sample_count=int(active_profile.sample_count or 0),
    )


def reset_learning_profile(db: Session, *, team_id: int, user_id: int) -> AssistantLearningInsightsResponse:
    profile = _get_or_create_profile(db, team_id, user_id)
    profile.learning_epoch = int(profile.learning_epoch or 0) + 1
    profile.sample_count = 0
    profile.aggregate_data = {}
    profile.insights_payload = {}
    profile.reset_at = _now()
    profile.last_reconciled_at = profile.reset_at
    db.flush()
    db.refresh(profile)
    return AssistantLearningInsightsResponse(
        learning_enabled=learning_enabled_for_scope(db, team_id, user_id),
        summary="The assistant is still gathering outcome data.",
        highlights=[],
        message_insights=[],
        priority_insights=[],
        auto_mode_insights=[],
        updated_at=_iso(profile.reset_at or profile.updated_at),
        sample_count=0,
    )


def _scope_rows(db: Session, model: Any, *, team_id: int | None, user_id: int | None):
    if team_id is None:
        return []
    rows = db.query(model).filter(model.team_id == team_id)
    if user_id is not None:
        user_rows = rows.filter(model.user_id == user_id).all()
        if user_rows:
            return user_rows
    return rows.filter(model.user_id.is_(None)).all()


def _best_message_stat(db: Session, *, team_id: int | None, user_id: int | None) -> MessagePatternStats | None:
    rows = _scope_rows(db, MessagePatternStats, team_id=team_id, user_id=user_id)
    eligible = [row for row in rows if (row.sample_count or 0) >= MESSAGE_SAMPLE_THRESHOLD]
    eligible.sort(key=lambda row: (row.success_rate, row.sample_count), reverse=True)
    return eligible[0] if eligible else None


def _best_action_score(db: Session, *, team_id: int | None, user_id: int | None, action_type: str, context_key: str | None = None) -> ActionConfidenceScore | None:
    if team_id is None:
        return None
    query = db.query(ActionConfidenceScore).filter(ActionConfidenceScore.team_id == team_id, ActionConfidenceScore.action_type == action_type)
    if user_id is not None:
        scoped = query.filter(ActionConfidenceScore.user_id == user_id)
        if context_key:
            targeted = scoped.filter(ActionConfidenceScore.context_key == context_key).first()
            if targeted is not None:
                return targeted
        fallback = scoped.order_by(ActionConfidenceScore.confidence_score.desc(), ActionConfidenceScore.sample_count.desc()).first()
        if fallback is not None:
            return fallback
    if context_key:
        targeted = query.filter(ActionConfidenceScore.user_id.is_(None), ActionConfidenceScore.context_key == context_key).first()
        if targeted is not None:
            return targeted
    return query.filter(ActionConfidenceScore.user_id.is_(None)).order_by(ActionConfidenceScore.confidence_score.desc(), ActionConfidenceScore.sample_count.desc()).first()


def can_auto_execute_with_learning(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    action_type: str,
    payload: dict[str, Any] | None,
    context: dict[str, Any],
    base_allowed: bool,
) -> LearningAutoDecision:
    if not base_allowed or team_id is None or not learning_enabled_for_scope(db, team_id, user_id):
        return LearningAutoDecision(allowed=base_allowed)
    policy = get_action_policy(action_type, payload or {})
    if not policy.is_mutation or policy.is_external or policy.risk == "high":
        return LearningAutoDecision(allowed=base_allowed)
    lead, snapshot = _build_snapshot(
        db,
        action_type=action_type,
        raw_input=dict(payload or {}),
        result_payload={},
        context=context,
        entity_type=str(context.get("entity_type")) if context.get("entity_type") else None,
        entity_id=str(context.get("entity_id")) if context.get("entity_id") is not None else None,
    )
    context_key = _context_key(action_type, snapshot)
    score = _best_action_score(db, team_id=team_id, user_id=user_id, action_type=action_type, context_key=context_key)
    if score is None or score.sample_count < AUTO_MODE_SAMPLE_THRESHOLD:
        return LearningAutoDecision(
            allowed=base_allowed,
            confidence=score.confidence_score if score is not None else None,
        )
    if score.confidence_score < AUTO_MODE_CONFIDENCE_THRESHOLD:
        return LearningAutoDecision(
            allowed=False,
            explanation=f"Safe automation confidence for {action_type} is only {round(score.confidence_score * 100)}% so the assistant is staging it for review.",
            confidence=score.confidence_score,
        )
    return LearningAutoDecision(allowed=True, explanation=score.explanation, confidence=score.confidence_score)


def apply_learning_to_reply_suggestions(
    db: Session,
    suggestions: list[ReplySuggestionResponse],
    *,
    team_id: int | None,
    user_id: int | None,
) -> list[ReplySuggestionResponse]:
    if team_id is None or not suggestions:
        return suggestions
    best_message = _best_message_stat(db, team_id=team_id, user_id=user_id)
    if best_message is None:
        return suggestions
    adjusted: list[ReplySuggestionResponse] = []
    for suggestion in suggestions:
        text = suggestion.text
        if best_message.length_bucket == "short":
            sentences = [segment.strip() for segment in text.split(".") if segment.strip()]
            if sentences:
                text = f"{sentences[0]}."
        confidence = min(max(suggestion.confidence + min(max(best_message.success_rate - 0.5, -LEARNING_SCORE_CAP), LEARNING_SCORE_CAP), 0.0), 1.0)
        adjusted.append(
            suggestion.model_copy(
                update={
                    "text": text,
                    "learning_applied": True,
                    "learning_explanation": best_message.explanation,
                    "learning_confidence": best_message.success_rate,
                    "confidence": confidence,
                }
            )
        )
    return adjusted


def apply_learning_to_recommendation(
    db: Session,
    recommendation: RecommendationResponse,
    *,
    team_id: int | None,
    user_id: int | None,
) -> RecommendationResponse:
    if team_id is None:
        return recommendation
    action_type = recommendation.tool_name or recommendation.recommendation_type or "recommendation"
    if not action_type:
        return recommendation
    context_key = "|".join(
        [
            action_type,
            *(str(item) for item in list(recommendation.source_signals or [])[:2]),
            str(recommendation.related_entity_type or ""),
        ]
    ).strip("|")
    score = _best_action_score(db, team_id=team_id, user_id=user_id, action_type=action_type, context_key=context_key)
    if score is None or score.sample_count < PRIORITY_SAMPLE_THRESHOLD:
        return recommendation
    shift = min(max(score.confidence_score - 0.5, -LEARNING_SCORE_CAP), LEARNING_SCORE_CAP)
    priority_score = float(recommendation.priority_score or recommendation.score or 0.0)
    updated_score = round(priority_score * (1 + shift), 2) if priority_score else priority_score
    updated_confidence = recommendation.confidence
    if updated_confidence is None:
        updated_confidence = score.confidence_score
    else:
        updated_confidence = min(max((updated_confidence + score.confidence_score) / 2, 0.0), 1.0)
    return recommendation.model_copy(
        update={
            "priority_score": updated_score,
            "score": updated_score or recommendation.score,
            "confidence": updated_confidence,
            "learning_applied": True,
            "learning_explanation": score.explanation,
            "learning_confidence": score.confidence_score,
        }
    )


def apply_learning_to_priority(
    db: Session,
    priority: OperationalPriority,
    *,
    team_id: int | None,
    user_id: int | None,
) -> OperationalPriority:
    if team_id is None or not priority.tool_name:
        return priority
    context_key_parts = [priority.tool_name]
    context_key_parts.extend(str(item) for item in list(priority.supporting_signals or [])[:2])
    context_key = "|".join(part for part in context_key_parts if part)
    score = _best_action_score(db, team_id=team_id, user_id=user_id, action_type=priority.tool_name, context_key=context_key)
    if score is None or score.sample_count < PRIORITY_SAMPLE_THRESHOLD:
        return priority
    shift = min(max(score.confidence_score - 0.5, -LEARNING_SCORE_CAP), LEARNING_SCORE_CAP)
    base_priority_score = float(priority.priority_score or 0.0)
    updated_priority_score = round(base_priority_score * (1 + shift), 2) if base_priority_score else base_priority_score
    updated_confidence = min(max((float(priority.confidence_score or 0.0) + score.confidence_score) / 2, 0.0), 1.0)
    signals = list(priority.supporting_signals or [])
    if score.explanation and score.explanation not in signals:
        signals.append(score.explanation)
    return priority.model_copy(
        update={
            "priority_score": updated_priority_score,
            "confidence_score": updated_confidence,
            "supporting_signals": signals[:6],
            "learning_applied": True,
            "learning_explanation": score.explanation,
            "learning_confidence": score.confidence_score,
        }
    )


def learning_guidance_for_message(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
) -> dict[str, Any]:
    best_message = _best_message_stat(db, team_id=team_id, user_id=user_id)
    if best_message is None:
        return {}
    guidance = {
        "learning_applied": True,
        "learning_explanation": best_message.explanation,
        "learning_confidence": best_message.success_rate,
    }
    if best_message.length_bucket:
        guidance["preferred_length_bucket"] = best_message.length_bucket
    if best_message.channel:
        guidance["preferred_channel"] = best_message.channel
    if best_message.tone_style:
        guidance["preferred_tone"] = best_message.tone_style
    return guidance
