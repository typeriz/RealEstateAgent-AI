from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db import get_lead_by_id
from app.models.agent_run import AgentRun
from app.models.agent_run_step import AgentRunStep
from app.models.assistant_attachment import AssistantAttachment
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_session import AssistantSession
from app.models.lead import Lead
from app.models.lead_interaction import LeadInteraction
from app.models.lead_note import LeadNote
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.schemas.assistant import (
    AgentDecisionType,
    AgentGoal,
    AgentPlan,
    AgentPlanStep,
    AgentRunDecisionRequest,
    AgentRunResponse,
    AgentRunState,
    AgentRunStepResponse,
    AgentRunSummary,
)
from app.services.agent_goal_packs import GOAL_PACKS, detect_goal_pack
from app.services.assistant_auto_mode import get_action_policy, normalize_auto_mode
from app.services.assistant_context import get_global_assistant_context
from app.services.assistant_learning import (
    learning_guidance_for_message,
    record_agent_run_feedback,
    record_agent_run_step_outcome,
    reconcile_learning_state,
)
from app.services.assistant_operator_policy import format_operator_response
from app.services.assistant_tools import execute_tool
from app.services.autopilot_service import compute_operational_priorities
from app.services.deal_timeline import compute_deal_timeline, serialize_deal_timeline
from app.services.policy_lab import get_active_policy_runtime, rank_agent_plan_steps
from app.services.team_control import append_audit_log


ACTIVE_RUN_STATUSES = {"active", "awaiting_approval"}
ACTIVE_QUERY_STATUSES = {"active", "awaiting_approval", "planning", "running", "waiting_approval", "waiting_input"}
INACTIVE_RUN_STATUSES = {"completed", "failed", "stale", "canceled", "superseded"}
ACTIVE_RUN_STALE_AFTER = timedelta(minutes=20)
RUN_DEDUPLICATION_WINDOW = timedelta(seconds=15)
LEGACY_RUNTIME_TEMPLATES: list[tuple[str, tuple[str, ...]]] = [
    ("review_missing_items", ("figure out what's missing here", "review missing items", "what's missing here", "take care of whatever is missing here")),
    ("create_follow_up_plan", ("create follow-up plan", "create a follow-up plan", "draft the right follow-up", "take care of this lead and draft the right follow-up")),
]
FOLLOW_UP_PATTERNS: list[tuple[AgentDecisionType, tuple[str, ...]]] = [
    ("confirm", ("confirm that", "confirm it", "do it", "send it", "approve it", "yes", "go ahead")),
    ("skip", ("skip the email", "skip it", "don't send", "do not send", "skip that", "skip that step")),
    ("safe_only", ("run the safe parts only", "only do the internal steps", "don't send anything yet", "safe parts only")),
    ("cancel", ("cancel that", "cancel it", "cancel this", "stop this run", "never mind")),
]
EXPLICIT_CONTINUE_PATTERNS = (
    "continue this run",
    "continue the run",
    "continue with this",
    "resume this run",
    "resume the run",
    "keep going",
    "finish this run",
    "continue on this",
    "use this document",
    "use that document",
    "for this lead",
    "for this document",
)
EXPLICIT_NEW_RUN_PATTERNS = (
    "start a new run",
    "start over",
    "new request",
    "different request",
    "instead",
    "separately",
    "not that",
    "forget that run",
)


@dataclass
class AgentRuntimeTurnOutcome:
    reply: str
    run: AgentRunResponse
    suggested_prompts: list[str] = field(default_factory=list)
    snapshots: list[AgentRunResponse] = field(default_factory=list)


@dataclass
class AgentRuntimeRoutingDecision:
    should_use_runtime: bool
    route_kind: str = "none"
    ambiguity_reply: str | None = None
    active_run_id: str | None = None
    supersede_active_run_id: str | None = None
    goal_type: str | None = None


@dataclass
class UserIntentDecision:
    intent: str
    reason: str
    decision: AgentDecisionType | None = None
    ambiguous: bool = False


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        raw = value.isoformat()
        if "+" not in raw and "Z" not in raw:
            raw += "Z"
        return raw.replace("+00:00", "Z")
    return str(value)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip().lower()


def _normalize_run_status_value(status: str | None) -> str:
    normalized = _normalize_text(status)
    if normalized in {"active", "awaiting_approval", "completed", "failed", "stale", "canceled", "idle"}:
        return normalized
    if normalized in {"planning", "running"}:
        return "active"
    if normalized == "waiting_approval":
        return "awaiting_approval"
    if normalized in {"waiting_input"}:
        return "failed"
    if normalized == "superseded":
        return "stale"
    return "failed" if normalized else "idle"


def _normalize_run_record(db: Session, run: AgentRun) -> AgentRun:
    normalized_status = _normalize_run_status_value(run.status)
    changed = normalized_status != run.status
    if normalized_status == "failed" and not run.last_error and run.status == "waiting_input":
        waiting_for = dict(run.summary_payload or {}).get("waiting_for")
        if isinstance(waiting_for, str) and waiting_for:
            run.last_error = waiting_for
            changed = True
    if normalized_status == "stale" and not run.last_error and run.status == "superseded":
        run.last_error = "This run was replaced by a newer request."
        changed = True
    if changed:
        run.status = normalized_status
        _refresh_summary(db, run)
        db.commit()
        db.refresh(run)
    return run


def _parse_relative_datetime(message: str) -> str | None:
    normalized = _normalize_text(message)
    if not normalized:
        return None
    now = _now().astimezone()
    if "tomorrow" in normalized:
        base = now + timedelta(days=1)
    elif "today" in normalized:
        base = now
    else:
        weekday_map = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6,
        }
        base = None
        for day_name, weekday in weekday_map.items():
            if day_name in normalized:
                delta = (weekday - now.weekday()) % 7
                if f"next {day_name}" in normalized:
                    delta = delta or 7
                base = now + timedelta(days=delta)
                break
        if base is None:
            return None
    hour = 9
    minute = 0
    if "afternoon" in normalized:
        hour = 14
    elif "evening" in normalized or "tonight" in normalized:
        hour = 18
    match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", normalized)
    if match:
        hour = int(match.group(1)) % 12
        minute = int(match.group(2) or 0)
        if match.group(3) == "pm":
            hour += 12
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0).astimezone(timezone.utc).isoformat()


def _serialize_context_lead(lead: Lead | None) -> dict[str, Any]:
    if lead is None:
        return {}
    return {
        "id": lead.id,
        "name": lead.lead_name,
        "stage": lead.status,
        "email": lead.email,
        "phone": lead.phone,
        "budget": lead.budget,
        "source": lead.source,
        "property_address": lead.property_address,
        "heat_score": lead.heat_score,
        "next_follow_up_at": _iso(lead.next_follow_up_at),
        "notes": lead.notes,
        "unread_count": lead.unread_count,
        "ai_summary": lead.ai_summary,
        "next_best_actions": list(lead.next_best_actions or []),
    }


def _serialize_attachment(attachment: AssistantAttachment) -> dict[str, Any]:
    return {
        "id": attachment.id,
        "document_id": attachment.document_id or attachment.id,
        "file_name": attachment.original_filename,
        "kind": attachment.file_kind,
        "content_type": attachment.content_type,
        "caption": attachment.caption,
        "created_at": _iso(attachment.created_at),
    }


def _primary_lead_id(context: dict[str, Any]) -> int | None:
    lead = context.get("lead")
    if isinstance(lead, dict) and isinstance(lead.get("id"), int):
        return int(lead["id"])
    if context.get("entity_type") == "lead" and isinstance(context.get("entity_id"), int):
        return int(context["entity_id"])
    pipeline = context.get("pipeline")
    if isinstance(pipeline, dict) and isinstance(pipeline.get("lead_id"), int):
        return int(pipeline["lead_id"])
    return None


def _append_audit(db: Session, run: AgentRun, event_type: str, summary: str, *, decision: str | None = None, payload: dict[str, Any] | None = None) -> None:
    if run.team_id is None:
        return
    append_audit_log(
        db,
        team_id=run.team_id,
        lead_id=_primary_lead_id(run.context_payload or {}),
        assigned_agent_id=run.user_id,
        event_type=event_type,
        summary=summary,
        decision=decision,
        payload=payload or {},
    )


def _classify_goal_type(message: str, context: dict[str, Any]) -> str | None:
    pack = detect_goal_pack(message, context)
    if pack is not None:
        return pack.goal_type
    normalized = _normalize_text(message)
    if not normalized:
        return None
    for goal_type, phrases in LEGACY_RUNTIME_TEMPLATES:
        if any(phrase in normalized for phrase in phrases):
            return goal_type
    return None


def _infer_followup_decision(message: str) -> tuple[AgentDecisionType | None, dict[str, Any]]:
    normalized = _normalize_text(message)
    for decision, phrases in FOLLOW_UP_PATTERNS:
        if any(phrase in normalized for phrase in phrases):
            return decision, {}
    if normalized in {"change it", "edit it", "change that", "edit that"}:
        return "edit", {"edit_requested": True}
    if normalized.startswith("change it to") or normalized.startswith("move it to") or normalized.startswith("reschedule it to"):
        updates: dict[str, Any] = {}
        parsed = _parse_relative_datetime(message)
        if parsed:
            updates["reschedule_to"] = parsed
        return "edit", updates
    if "just summarize" in normalized or "summarize instead" in normalized:
        return "safe_only", {"complete_when_safe": True}
    return None, {}


def _context_document_id(context: dict[str, Any]) -> str | None:
    document = context.get("document")
    if isinstance(document, dict):
        value = document.get("document_id") or document.get("id")
        if value is not None:
            return str(value)
    attachments = context.get("attachments")
    if isinstance(attachments, list) and attachments:
        first = attachments[0]
        if isinstance(first, dict):
            value = first.get("document_id") or first.get("id")
            if value is not None:
                return str(value)
    request_attachment_ids = context.get("request_attachment_ids")
    if isinstance(request_attachment_ids, list) and request_attachment_ids:
        return str(request_attachment_ids[0])
    return None


def _scope_identity(goal_type: str | None, context: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    entity_type = context.get("entity_type")
    entity_id = context.get("entity_id")
    if goal_type in {"handle_document", "review_missing_items"}:
        return goal_type, "document", _context_document_id(context)
    return goal_type, str(entity_type) if entity_type else None, str(entity_id) if entity_id is not None else None


def detect_user_intent(message: str, *, active_run: AgentRun | None, context_payload: dict[str, Any]) -> UserIntentDecision:
    normalized = _normalize_text(message)
    decision, _ = _infer_followup_decision(message)
    if decision is not None:
        if decision == "edit":
            return UserIntentDecision(intent="edit_request", reason="matched_followup_edit", decision=decision)
        return UserIntentDecision(intent="approval_decision", reason="matched_followup_decision", decision=decision)
    if normalized in {"confirm that", "confirm this", "approve that", "approve this"}:
        return UserIntentDecision(intent="approval_decision", reason="explicit_confirmation", decision="confirm")
    if normalized.startswith("change it to") or normalized.startswith("edit it to") or normalized.startswith("change that to"):
        return UserIntentDecision(intent="edit_request", reason="explicit_edit_request", decision="edit")
    if normalized.startswith("change it") or normalized.startswith("edit it") or normalized.startswith("change that"):
        return UserIntentDecision(intent="edit_request", reason="short_edit_request", decision="edit")

    goal_type = _classify_goal_type(message, context_payload)
    if goal_type is not None:
        if active_run is None:
            return UserIntentDecision(intent="new_goal", reason="classified_goal_without_active_run")
        same_scope = _scope_identity(goal_type, context_payload) == _scope_identity(active_run.goal_type, dict(active_run.context_payload or {}))
        if same_scope and "again" in normalized:
            return UserIntentDecision(intent="ambiguous", reason="same_scope_again", ambiguous=True)
        return UserIntentDecision(intent="new_goal", reason="classified_goal")

    if any(pattern in normalized for pattern in EXPLICIT_CONTINUE_PATTERNS):
        return UserIntentDecision(intent="continuation", reason="explicit_continue")
    if any(pattern in normalized for pattern in EXPLICIT_NEW_RUN_PATTERNS):
        return UserIntentDecision(intent="new_goal", reason="explicit_new_run")
    if normalized.startswith("what about this one") or normalized.startswith("what about this"):
        if active_run is None:
            return UserIntentDecision(intent="new_goal", reason="context_reference_without_active_run")
        return UserIntentDecision(intent="ambiguous", reason="context_reference_with_active_run", ambiguous=True)
    if active_run is not None and normalized in {"change it", "edit it", "change that", "edit that"}:
        return UserIntentDecision(intent="edit_request", reason="active_run_edit", decision="edit")
    if active_run is not None:
        return UserIntentDecision(intent="none", reason="default_non_runtime")
    return UserIntentDecision(intent="new_goal", reason="default_fallback")


def detectUserIntent(message: str, *, active_run: AgentRun | None, context_payload: dict[str, Any]) -> UserIntentDecision:
    return detect_user_intent(message, active_run=active_run, context_payload=context_payload)


def _build_runtime_ambiguity_reply(run: AgentRun) -> str:
    summary_title = (run.summary_payload or {}).get("headline") or run.goal_text
    status_label = run.status.replace("_", " ")
    return (
        f'I still have an active run ({status_label}) for "{summary_title}". '
        "Your new message could mean continue that run or start a new one. "
        'Reply with "continue this run", "confirm that", or "start a new run".'
    )


def _mark_run_inactive(run: AgentRun, *, status: str, reason: str) -> None:
    run.status = status
    run.completed_at = _now()
    if status in {"stale", "failed"}:
        run.last_error = reason
    run.pending_decision = {}


def _mark_step_inactive(step: AgentRunStep, reason: str) -> None:
    if step.status in {"completed", "skipped", "canceled", "failed"}:
        return
    step.status = "canceled"
    step.error_message = reason
    step.result_payload = {
        **dict(step.result_payload or {}),
        "summary": reason,
        "not_executed": True,
    }
    step.completed_at = _now()


def _expire_or_supersede_run(db: Session, run: AgentRun, *, status: str, reason: str) -> None:
    for step in (
        db.query(AgentRunStep)
        .filter(AgentRunStep.run_id == run.id, AgentRunStep.status.in_(list(ACTIVE_RUN_STATUSES)))
        .all()
    ):
        _mark_step_inactive(step, reason)
    _mark_run_inactive(run, status=status, reason=reason)
    _refresh_summary(db, run)
    db.commit()


def _expire_stale_runs(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> None:
    query = _resolve_active_run_query(db, session_id)
    if user_id is not None:
        query = query.filter(AgentRun.user_id == user_id)
    if team_id is not None:
        query = query.filter(AgentRun.team_id == team_id)
    stale_before = _now() - ACTIVE_RUN_STALE_AFTER
    stale_runs = [run for run in query.all() if run.updated_at and run.updated_at < stale_before]
    for run in stale_runs:
        _expire_or_supersede_run(
            db,
            run,
            status="stale",
            reason="This run became stale after sitting idle and can no longer be continued safely.",
        )


def classify_agent_runtime_request(
    db: Session,
    session: AssistantSession,
    message: str,
    context_payload: dict[str, Any],
) -> AgentRuntimeRoutingDecision:
    active_run = get_active_run(db, session.id, user_id=session.user_id, team_id=session.team_id)
    if active_run is not None:
        active_run = _normalize_run_record(db, active_run)
    goal_type = _classify_goal_type(message, context_payload)
    intent = detect_user_intent(message, active_run=active_run, context_payload=context_payload)
    if active_run is None:
        return AgentRuntimeRoutingDecision(
            should_use_runtime=goal_type is not None,
            route_kind="new" if goal_type is not None else "none",
            goal_type=goal_type,
        )
    if intent.intent in {"approval_decision", "edit_request"} and intent.decision is not None:
        return AgentRuntimeRoutingDecision(
            should_use_runtime=True,
            route_kind="decision",
            active_run_id=active_run.id,
            goal_type=active_run.goal_type,
        )
    if goal_type is None:
        if intent.intent == "continuation":
            return AgentRuntimeRoutingDecision(
                should_use_runtime=True,
                route_kind="continue",
                active_run_id=active_run.id,
                goal_type=active_run.goal_type,
            )
        if intent.ambiguous:
            return AgentRuntimeRoutingDecision(
                should_use_runtime=False,
                route_kind="ambiguous",
                ambiguity_reply=_build_runtime_ambiguity_reply(active_run),
                active_run_id=active_run.id,
                goal_type=active_run.goal_type,
            )
        return AgentRuntimeRoutingDecision(should_use_runtime=False, route_kind="none", active_run_id=active_run.id)

    normalized = _normalize_text(message)
    same_scope = _scope_identity(goal_type, context_payload) == _scope_identity(active_run.goal_type, dict(active_run.context_payload or {}))
    explicit_continue = any(pattern in normalized for pattern in EXPLICIT_CONTINUE_PATTERNS)
    explicit_new = any(pattern in normalized for pattern in EXPLICIT_NEW_RUN_PATTERNS)

    if intent.ambiguous:
        return AgentRuntimeRoutingDecision(
            should_use_runtime=False,
            route_kind="ambiguous",
            ambiguity_reply=_build_runtime_ambiguity_reply(active_run),
            active_run_id=active_run.id,
            goal_type=goal_type,
        )
    if explicit_new:
        return AgentRuntimeRoutingDecision(
            should_use_runtime=True,
            route_kind="new",
            active_run_id=active_run.id,
            supersede_active_run_id=active_run.id,
            goal_type=goal_type,
        )
    if same_scope and (_normalize_run_status_value(active_run.status) == "active" or explicit_continue or intent.intent == "continuation"):
        return AgentRuntimeRoutingDecision(
            should_use_runtime=True,
            route_kind="continue",
            active_run_id=active_run.id,
            goal_type=goal_type,
        )
    if same_scope and _normalize_run_status_value(active_run.status) == "awaiting_approval":
        return AgentRuntimeRoutingDecision(
            should_use_runtime=False,
            route_kind="ambiguous",
            ambiguity_reply=_build_runtime_ambiguity_reply(active_run),
            active_run_id=active_run.id,
            goal_type=goal_type,
        )
    return AgentRuntimeRoutingDecision(
        should_use_runtime=False,
        route_kind="ambiguous",
        ambiguity_reply=_build_runtime_ambiguity_reply(active_run),
        active_run_id=active_run.id,
        goal_type=goal_type,
    )


def _resolve_active_run_query(db: Session, session_id: str):
    return (
        db.query(AgentRun)
        .filter(AgentRun.session_id == session_id, AgentRun.status.in_(ACTIVE_QUERY_STATUSES))
        .order_by(AgentRun.updated_at.desc(), AgentRun.created_at.desc())
    )


def get_active_run(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AgentRun | None:
    _expire_stale_runs(db, session_id, user_id=user_id, team_id=team_id)
    query = _resolve_active_run_query(db, session_id)
    if user_id is not None:
        query = query.filter(AgentRun.user_id == user_id)
    if team_id is not None:
        query = query.filter(AgentRun.team_id == team_id)
    run = query.first()
    if run is None:
        return None
    run = _normalize_run_record(db, run)
    return run if run.status in ACTIVE_RUN_STATUSES else None


def get_run(db: Session, session_id: str, run_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AgentRun | None:
    query = db.query(AgentRun).filter(AgentRun.session_id == session_id, AgentRun.id == run_id)
    if user_id is not None:
        query = query.filter(AgentRun.user_id == user_id)
    if team_id is not None:
        query = query.filter(AgentRun.team_id == team_id)
    run = query.first()
    if run is None:
        return None
    return _normalize_run_record(db, run)


def should_use_agent_runtime(db: Session, session: AssistantSession, message: str, context_payload: dict[str, Any]) -> bool:
    return classify_agent_runtime_request(db, session, message, context_payload).should_use_runtime


def attach_run_to_message(db: Session, run_id: str, message_id: str) -> None:
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        return
    run.latest_message_id = message_id
    steps = db.query(AgentRunStep).filter(AgentRunStep.run_id == run_id, AgentRunStep.message_id.is_(None)).all()
    for step in steps:
        step.message_id = message_id
    db.commit()


def _step_metadata_map(run: AgentRun) -> dict[str, dict[str, Any]]:
    plan_payload = dict(run.plan_payload or {})
    raw_steps = plan_payload.get("steps")
    if not isinstance(raw_steps, list):
        return {}
    metadata: dict[str, dict[str, Any]] = {}
    for item in raw_steps:
        if not isinstance(item, dict):
            continue
        step_id = item.get("id")
        if isinstance(step_id, str) and step_id:
            metadata[step_id] = item
    return metadata


def _serialize_step(step: AgentRunStep, metadata: dict[str, Any] | None = None) -> AgentRunStepResponse:
    metadata = metadata or {}
    return AgentRunStepResponse(
        id=step.id,
        step_index=step.step_index,
        step_type=step.step_type,  # type: ignore[arg-type]
        title=step.title,
        description=step.description,
        status=step.status,  # type: ignore[arg-type]
        tool_name=step.tool_name,
        tool_arguments=dict(step.tool_arguments or {}),
        result_payload=dict(step.result_payload or {}),
        requires_approval=bool(step.requires_approval),
        risk_level=metadata.get("risk_level"),
        step_group=metadata.get("step_group"),
        execution_expectation=metadata.get("execution_expectation"),
        approval_action_id=step.approval_action_id,
        error_message=step.error_message,
        created_at=_iso(step.created_at),
        updated_at=_iso(step.updated_at),
        completed_at=_iso(step.completed_at),
    )


def serialize_agent_run(db: Session, run: AgentRun) -> AgentRunResponse:
    run = _normalize_run_record(db, run)
    steps = (
        db.query(AgentRunStep)
        .filter(AgentRunStep.run_id == run.id)
        .order_by(AgentRunStep.step_index.asc(), AgentRunStep.created_at.asc())
        .all()
    )
    metadata_map = _step_metadata_map(run)
    plan_summary = dict(run.plan_payload or {})
    plan = AgentPlan(
        summary=str(plan_summary.get("summary") or "Agent run plan"),
        success_criteria=list(plan_summary.get("success_criteria") or []),
        steps=[
            AgentPlanStep(
                id=step.id,
                step_type=step.step_type,  # type: ignore[arg-type]
                title=step.title,
                description=step.description or "",
                status=step.status,  # type: ignore[arg-type]
                tool_name=step.tool_name,
                tool_arguments=dict(step.tool_arguments or {}),
                requires_approval=bool(step.requires_approval),
                risk_level=metadata_map.get(step.id, {}).get("risk_level"),
                step_group=metadata_map.get(step.id, {}).get("step_group"),
                execution_expectation=metadata_map.get(step.id, {}).get("execution_expectation"),
                result_payload=dict(step.result_payload or {}),
                error_message=step.error_message,
            )
            for step in steps
        ],
    )
    goal_payload = dict(run.goal_payload or {})
    return AgentRunResponse(
        id=run.id,
        session_id=run.session_id,
        status=run.status,  # type: ignore[arg-type]
        mode=normalize_auto_mode(run.mode),
        goal=AgentGoal(
            type=goal_payload.get("type") or run.goal_type,  # type: ignore[arg-type]
            goal=goal_payload.get("goal") or run.goal_text,
            scope=goal_payload.get("scope"),
            source_message=goal_payload.get("source_message"),
        ),
        context=dict(run.context_payload or {}),
        plan=plan,
        state=AgentRunState(
            status=run.status,  # type: ignore[arg-type]
            current_step_index=int(run.current_step_index or 0),
            waiting_on=(run.pending_decision or {}).get("title"),
            last_error=run.last_error,
        ),
        steps=[_serialize_step(step, metadata_map.get(step.id)) for step in steps],
        summary=AgentRunSummary(**dict(run.summary_payload)) if run.summary_payload else None,
        pending_decision=dict(run.pending_decision or {}),
        created_at=_iso(run.created_at) or _iso(_now()) or "",
        updated_at=_iso(run.updated_at),
        completed_at=_iso(run.completed_at),
    )


def build_active_run_fields(db: Session, session: AssistantSession) -> tuple[str | None, str | None]:
    active = get_active_run(db, session.id, user_id=session.user_id, team_id=session.team_id)
    if active is None:
        return None, None
    return active.id, active.status


def get_active_run_response(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AgentRunResponse | None:
    run = get_active_run(db, session_id, user_id=user_id, team_id=team_id)
    if run is None:
        return None
    return serialize_agent_run(db, run)


def get_run_response(db: Session, session_id: str, run_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AgentRunResponse | None:
    run = get_run(db, session_id, run_id, user_id=user_id, team_id=team_id)
    if run is None:
        return None
    return serialize_agent_run(db, run)


def _build_goal_context(db: Session, session: AssistantSession, message: str, context_payload: dict[str, Any], goal_type: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "route": context_payload.get("route"),
        "entity_type": context_payload.get("entity_type"),
        "entity_id": context_payload.get("entity_id"),
        "assistant_auto_mode": normalize_auto_mode(context_payload.get("assistant_auto_mode")),
        "user_id": session.user_id,
        "team_id": session.team_id,
        "message": message,
        "session_attachments": [],
        "attachments": list(context_payload.get("attachments") or []),
        "request_attachment_ids": list(context_payload.get("request_attachment_ids") or []),
    }
    attachments = (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.session_id == session.id)
        .order_by(AssistantAttachment.created_at.desc())
        .limit(6)
        .all()
    )
    result["session_attachments"] = [_serialize_attachment(item) for item in reversed(attachments)]
    lead: Lead | None = None
    if context_payload.get("entity_type") == "lead" and isinstance(context_payload.get("entity_id"), int):
        lead = get_lead_by_id(db, int(context_payload["entity_id"]), team_id=session.team_id)
    elif context_payload.get("entity_type") in {"pipeline", "deal"} and isinstance(context_payload.get("entity_id"), int):
        pipeline = (
            db.query(PipelineItem)
            .filter(PipelineItem.id == int(context_payload["entity_id"]), PipelineItem.team_id == session.team_id)
            .first()
        )
        if pipeline is not None:
            result["pipeline"] = {
                "id": pipeline.id,
                "title": pipeline.title,
                "stage": pipeline.stage,
                "deal_value": pipeline.deal_value,
                "lead_id": pipeline.lead_id,
                "listing_id": pipeline.listing_id,
                "next_action": pipeline.next_action,
            }
            if pipeline.lead_id is not None:
                lead = get_lead_by_id(db, pipeline.lead_id, team_id=session.team_id)
    if lead is None and goal_type in {"handle_lead", "handle_deal", "prepare_showing", "create_follow_up_plan"} and session.entity_context:
        pipeline_entity_id = session.entity_context.get("entity_id")
        if session.entity_context.get("entity_type") == "pipeline" and isinstance(pipeline_entity_id, int):
            pipeline = (
                db.query(PipelineItem)
                .filter(PipelineItem.id == pipeline_entity_id, PipelineItem.team_id == session.team_id)
                .first()
            )
            if pipeline is not None and pipeline.lead_id is not None:
                lead = get_lead_by_id(db, pipeline.lead_id, team_id=session.team_id)
    if lead is not None:
        result["lead"] = _serialize_context_lead(lead)
        notes = (
            db.query(LeadNote)
            .filter(LeadNote.lead_id == lead.id)
            .order_by(LeadNote.created_at.desc())
            .limit(5)
            .all()
        )
        interactions = (
            db.query(LeadInteraction)
            .filter(LeadInteraction.lead_id == lead.id)
            .order_by(LeadInteraction.created_at.desc())
            .limit(8)
            .all()
        )
        tasks = (
            db.query(Task)
            .filter(Task.related_entity_type == "lead", Task.related_entity_id == lead.id, Task.status != "completed")
            .order_by(Task.due_date.asc())
            .limit(6)
            .all()
        )
        events = (
            db.query(AssistantCalendarEvent)
            .filter(
                AssistantCalendarEvent.related_entity_type == "lead",
                AssistantCalendarEvent.related_entity_id == lead.id,
            )
            .order_by(AssistantCalendarEvent.starts_at.asc())
            .limit(6)
            .all()
        )
        result["lead_notes"] = [item.content for item in notes]
        result["recent_interactions"] = [
            {
                "type": item.interaction_type,
                "direction": item.direction,
                "channel": item.channel,
                "content": item.content,
                "created_at": _iso(item.created_at),
            }
            for item in interactions
        ]
        result["lead_tasks"] = [
            {
                "id": item.id,
                "title": item.title,
                "priority": item.priority,
                "due_date": _iso(item.due_date),
                "status": item.status,
            }
            for item in tasks
        ]
        result["lead_events"] = [
            {
                "id": item.id,
                "title": item.title,
                "starts_at": _iso(item.starts_at),
                "ends_at": _iso(item.ends_at),
                "status": item.status,
                "location": item.location,
                "appointment_type": item.appointment_type,
                "description": item.description,
            }
            for item in events
        ]
    if goal_type == "handle_priorities":
        result["global_context"] = get_global_assistant_context(db, user_id=session.user_id, team_id=session.team_id).model_dump()
        result["priority_items"] = [item.model_dump() for item in compute_operational_priorities(db, user_id=session.user_id)[:5]]
        if lead is None:
            for item in result["priority_items"]:
                if not isinstance(item, dict):
                    continue
                if item.get("related_entity_type") == "lead" and isinstance(item.get("related_entity_id"), int):
                    lead = db.query(Lead).filter(Lead.id == int(item["related_entity_id"]), Lead.team_id == session.team_id).first()
                    if lead is not None:
                        result["lead"] = _serialize_context_lead(lead)
                        break
                if item.get("related_entity_type") in {"pipeline", "deal"} and isinstance(item.get("related_entity_id"), int):
                    pipeline = (
                        db.query(PipelineItem)
                        .filter(PipelineItem.id == int(item["related_entity_id"]), PipelineItem.team_id == session.team_id)
                        .first()
                    )
                    if pipeline is not None:
                        result["pipeline"] = {
                            "id": pipeline.id,
                            "title": pipeline.title,
                            "stage": pipeline.stage,
                            "deal_value": pipeline.deal_value,
                            "lead_id": pipeline.lead_id,
                            "listing_id": pipeline.listing_id,
                            "next_action": pipeline.next_action,
                        }
                        if pipeline.lead_id is not None:
                            lead = db.query(Lead).filter(Lead.id == pipeline.lead_id, Lead.team_id == session.team_id).first()
                            if lead is not None:
                                result["lead"] = _serialize_context_lead(lead)
                                break
    if goal_type in {"handle_document", "review_missing_items"}:
        request_attachments = result.get("attachments") if isinstance(result.get("attachments"), list) else []
        primary_attachment = None
        if request_attachments:
            candidate = request_attachments[-1]
            if isinstance(candidate, dict):
                primary_attachment = candidate
        if primary_attachment is None:
            primary_attachment = result["session_attachments"][-1] if result["session_attachments"] else None
        if primary_attachment is not None:
            result["document"] = primary_attachment
    if goal_type in {"handle_deal", "review_missing_items"}:
        lead_id = _primary_lead_id(result)
        if lead_id is not None:
            result["deal_timeline"] = serialize_deal_timeline(compute_deal_timeline(db, lead_id=lead_id))
    if goal_type == "prepare_showing":
        lead_events = result.get("lead_events") if isinstance(result.get("lead_events"), list) else []
        showing_event = None
        for item in lead_events:
            if not isinstance(item, dict):
                continue
            title = _normalize_text(str(item.get("title") or ""))
            appointment_type = _normalize_text(str(item.get("appointment_type") or ""))
            if "showing" in title or appointment_type == "showing":
                showing_event = item
                break
        if showing_event is None and lead_events:
            showing_event = lead_events[0]
        if showing_event is not None:
            result["showing_event"] = showing_event
    return result


def _make_step(
    step_index: int,
    step_type: str,
    title: str,
    description: str,
    *,
    tool_name: str | None = None,
    tool_arguments: dict[str, Any] | None = None,
    requires_approval: bool = False,
    risk_level: str | None = None,
    step_group: str | None = None,
    execution_expectation: str | None = None,
) -> dict[str, Any]:
    resolved_arguments = dict(tool_arguments or {})
    if tool_name:
        policy = get_action_policy(tool_name, resolved_arguments)
        risk_level = risk_level or policy.risk
        execution_expectation = execution_expectation or ("approval" if requires_approval or (policy.is_mutation and (policy.is_external or policy.risk == "high")) else "auto")
    else:
        execution_expectation = execution_expectation or "auto"
    return {
        "id": uuid4().hex,
        "step_index": step_index,
        "step_type": step_type,
        "title": title,
        "description": description,
        "tool_name": tool_name,
        "tool_arguments": resolved_arguments,
        "requires_approval": requires_approval,
        "risk_level": risk_level,
        "step_group": step_group,
        "execution_expectation": execution_expectation,
    }


def _lead_follow_up_body(lead: dict[str, Any] | None) -> str:
    if not lead:
        return "I reviewed the record and prepared the next follow-up. Let me know if you want me to send it."
    name = lead.get("name") or "there"
    property_address = lead.get("property_address") or "the property"
    return f"Hi {name}, I reviewed your file and wanted to follow up on {property_address}. Let me know what questions you want to tackle next."


def _document_follow_up_body(document: dict[str, Any] | None) -> str:
    filename = (document or {}).get("file_name") or "your document"
    return f"I reviewed {filename} and flagged a few items that may need clarification. Reply here and I can walk you through each one."


def _build_plan(db: Session, goal_type: str, goal_text: str, context: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    lead = context.get("lead") if isinstance(context.get("lead"), dict) else {}
    lead_id = lead.get("id") if isinstance(lead.get("id"), int) else _primary_lead_id(context)
    lead_name = lead.get("name") or "this lead"
    document = context.get("document") if isinstance(context.get("document"), dict) else {}
    document_id = document.get("document_id")
    document_name = document.get("file_name") or "this document"
    schedule_iso = _parse_relative_datetime(goal_text)
    task_due = schedule_iso or (_now() + timedelta(days=1)).isoformat()
    plan_summary = ""
    success_criteria: list[str] = []
    steps: list[dict[str, Any]] = []
    goal_pack = GOAL_PACKS.get(goal_type)
    if goal_pack is not None:
        success_map: dict[str, list[str]] = {
            "handle_lead": [
                "Lead context reviewed",
                "Missing or risky follow-up items surfaced",
                "Safe internal work created automatically when allowed",
                "Outbound follow-up staged only with approval",
            ],
            "handle_deal": [
                "Deal timeline reviewed",
                "Risks, deadlines, and missing actions surfaced",
                "Next internal task prepared automatically when allowed",
                "Risky outreach staged for approval",
            ],
            "handle_document": [
                "Document intelligence completed",
                "California knowledge comparison run when relevant",
                "Deadlines and action items extracted",
                "Follow-up work summarized clearly",
            ],
            "prepare_showing": [
                "Showing context reviewed",
                "Readiness gaps and checklist generated",
                "Prep tasks created automatically when allowed",
                "Confirmation outreach staged safely",
            ],
            "handle_priorities": [
                "Daily intelligence loaded",
                "Top priorities grouped and ranked",
                "Low-risk internal actions completed automatically when allowed",
                "Risky follow-up work staged for approval",
            ],
        }
        runtime_policy = get_active_policy_runtime(db, context.get("team_id"))
        static_steps = rank_agent_plan_steps(
            goal_pack.build_steps(goal_text, context),
            runtime=runtime_policy,
            goal_type=goal_type,
        )
        steps = [
            _make_step(
                index,
                str(item["step_type"]),
                str(item["title"]),
                str(item["description"]),
                tool_name=item.get("tool_name"),
                tool_arguments=item.get("tool_arguments") if isinstance(item.get("tool_arguments"), dict) else {},
                requires_approval=bool(item.get("requires_approval")),
                risk_level=str(item["risk_level"]) if item.get("risk_level") else None,
                step_group=str(item["step_group"]) if item.get("step_group") else None,
                execution_expectation=str(item["execution_expectation"]) if item.get("execution_expectation") else None,
            )
            for index, item in enumerate(static_steps)
        ]
        scope_summary = goal_pack.build_scope(context) or goal_pack.name
        plan_summary = goal_pack.description
        success_criteria = success_map.get(goal_type, ["Structured plan generated", "Run summarized clearly"])
        plan_payload = {
            "summary": plan_summary,
            "success_criteria": success_criteria,
            "goal_pack": {
                "goal_type": goal_pack.goal_type,
                "name": goal_pack.name,
                "description": goal_pack.description,
                "tool_expectations": list(goal_pack.tool_expectations),
            },
            "steps": steps,
        }
        return plan_payload, steps, scope_summary
    if goal_type == "handle_lead":
        plan_summary = f"Review {lead_name}, identify what is missing or at risk, prepare the next internal step, and stage outbound follow-up for approval if needed."
        success_criteria = ["Lead context reviewed", "Next-step task or update prepared", "Follow-up drafted or staged", "Run summarized clearly"]
        steps = [
            _make_step(0, "inspect", "Load lead profile", f"Review the CRM record, qualifications, and current status for {lead_name}."),
            _make_step(1, "inspect", "Review notes and recent interactions", f"Inspect saved notes, open tasks, and recent lead activity for {lead_name}."),
            _make_step(2, "tool", "Review the deal timeline", f"Pull unified timeline and risk signals for {lead_name}.", tool_name="getDealTimeline", tool_arguments={"lead_id": lead_id}),
            _make_step(3, "analyze", "Identify missing or risky follow-up items", f"Summarize what appears stalled, overdue, or missing for {lead_name}."),
            _make_step(4, "tool", "Create a follow-up task", f"Prepare the next internal follow-up task for {lead_name}.", tool_name="createTask", tool_arguments={"title": f"Follow up with {lead_name}", "due_date": task_due, "priority": "high", "notes": f"Created by agent runtime for goal: {goal_text}", "related_entity_type": "lead", "related_entity_id": lead_id}),
            _make_step(5, "tool", "Draft the lead follow-up", f"Prepare a follow-up draft for {lead_name}.", tool_name="createLeadFollowup", tool_arguments={"lead_id": lead_id, "tone": "warm"}),
            _make_step(6, "approval", "Stage the outbound follow-up", f"Pause before sending a message to {lead_name}.", tool_name="sendLeadMessage", tool_arguments={"lead_reference": str(lead_id) if lead_id is not None else None, "lead_id": lead_id, "channel": "sms" if lead.get("phone") else "email", "body": _lead_follow_up_body(lead), "subject": f"Follow-up for {lead_name}"}, requires_approval=True),
            _make_step(7, "summary", "Summarize the run", "Present completed work, anything waiting on approval, and the next steps."),
        ]
    elif goal_type == "handle_deal":
        plan_summary = f"Review the deal context, timeline, and risks, then prepare the next internal and external follow-up steps."
        success_criteria = ["Deal timeline reviewed", "Risk or missing items surfaced", "Internal task prepared", "External follow-up staged when appropriate"]
        steps = [
            _make_step(0, "inspect", "Load deal context", "Review the linked lead, pipeline, tasks, documents, and event context for this deal."),
            _make_step(1, "tool", "Review the deal timeline", "Pull unified timeline, missing actions, and risks for this deal.", tool_name="getDealTimeline", tool_arguments={"lead_id": lead_id}),
            _make_step(2, "analyze", "Identify deal risks and missing actions", "Determine what is at risk, overdue, or missing from the current transaction state."),
            _make_step(3, "tool", "Create the next deal task", f"Create the next internal deal task for {lead_name}.", tool_name="createTask", tool_arguments={"title": f"Advance next step for {lead_name}", "due_date": task_due, "priority": "high", "notes": f"Deal follow-up generated for goal: {goal_text}", "related_entity_type": "lead", "related_entity_id": lead_id}),
            _make_step(4, "tool", "Draft a follow-up email", f"Prepare a follow-up draft for {lead_name}.", tool_name="createLeadFollowup", tool_arguments={"lead_id": lead_id, "tone": "professional"}),
            _make_step(5, "approval", "Stage deal communication", f"Pause before sending the follow-up to {lead_name}.", tool_name="sendEmail" if lead.get("email") else "sendLeadMessage", tool_arguments={"to_email": lead.get("email"), "subject": f"Next steps for {lead_name}", "body": _lead_follow_up_body(lead), "lead_reference": str(lead_id) if lead_id is not None else None, "lead_id": lead_id, "channel": "sms", "provider": None}, requires_approval=True),
            _make_step(6, "summary", "Summarize the run", "Present completed work, outstanding risks, and any approval gates."),
        ]
    elif goal_type == "handle_document":
        plan_summary = f"Review {document_name}, compare it to domain knowledge, prepare next steps, and pause before any risky outbound action."
        success_criteria = ["Document reviewed", "Missing or unclear items identified", "Internal follow-up prepared", "Outbound clarification staged only with approval"]
        steps = [
            _make_step(0, "inspect", "Load document context", f"Review the uploaded file and any related lead or deal context for {document_name}."),
            _make_step(1, "tool", "Analyze the document", f"Run document intelligence on {document_name}.", tool_name="analyzeDocumentIntelligence", tool_arguments={"document_id": document_id, "query": goal_text or f"Review {document_name} and extract what matters."}),
            _make_step(2, "tool", "Compare against California knowledge", f"Compare {document_name} to California real estate concepts.", tool_name="compareDocumentToKnowledgeBase", tool_arguments={"document_id": document_id, "query": f"Review {document_name} for missing, unclear, or important California real estate concepts."}),
            _make_step(3, "analyze", "Identify follow-up items", "Determine which items are present, unclear, missing, or require review."),
            _make_step(4, "tool", "Create an internal review task", f"Create a task to follow up on issues found in {document_name}.", tool_name="createTask", tool_arguments={"title": f"Review follow-up items from {document_name}", "due_date": task_due, "priority": "high", "notes": f"Generated while handling {document_name}.", "related_entity_type": "lead" if lead_id is not None else None, "related_entity_id": lead_id}),
            _make_step(5, "approval", "Stage clarification email", "Pause before sending an external clarification request.", tool_name="sendEmail", tool_arguments={"to_email": lead.get("email"), "subject": f"Clarification needed for {document_name}", "body": _document_follow_up_body(document)}, requires_approval=True),
            _make_step(6, "summary", "Summarize the run", "Present the analysis, created follow-up work, and anything waiting on approval."),
        ]
    elif goal_type == "prepare_showing":
        plan_summary = f"Review showing context, prepare internal tasks, and organize what is needed before the showing."
        success_criteria = ["Showing context reviewed", "Prep tasks created", "Any schedule-sensitive item staged safely", "Run summarized clearly"]
        steps = [
            _make_step(0, "inspect", "Load showing context", "Review the linked lead, upcoming events, and prep requirements."),
            _make_step(1, "analyze", "Identify showing prep needs", "Determine what materials, reminders, and confirmations are needed before the showing."),
            _make_step(2, "tool", "Create showing prep task", "Create the primary internal prep task for the showing.", tool_name="createTask", tool_arguments={"title": f"Prepare showing for {lead_name}", "due_date": task_due, "priority": "high", "notes": f"Prep created from goal: {goal_text}", "related_entity_type": "lead" if lead_id is not None else None, "related_entity_id": lead_id}),
            _make_step(3, "tool", "Create logistics reminder", "Create a reminder to confirm logistics and materials.", tool_name="createTask", tool_arguments={"title": f"Confirm logistics for {lead_name}", "due_date": task_due, "priority": "medium", "notes": "Reminder generated by agent runtime.", "related_entity_type": "lead" if lead_id is not None else None, "related_entity_id": lead_id}),
            _make_step(4, "summary", "Summarize the run", "Present the prep tasks and any remaining gaps before the showing."),
        ]
    elif goal_type == "handle_priorities":
        plan_summary = "Review workspace priorities, act on the hottest items, and stage any risky outreach for approval."
        success_criteria = ["Priority context reviewed", "Top internal action executed", "Recommended outreach prepared", "Run summarized clearly"]
        priority_items = list(context.get("priority_items") or [])
        top_priority = priority_items[0] if priority_items else {}
        priority_title = top_priority.get("title") or "Top priority review"
        priority_entity_type = top_priority.get("related_entity_type")
        priority_entity_id = top_priority.get("related_entity_id")
        priority_lead = lead_name if lead else "priority contacts"
        steps = [
            _make_step(0, "inspect", "Load workspace priorities", "Review global operational context and the highest-priority items in the workspace."),
            _make_step(1, "analyze", "Identify the hottest priorities", "Determine which lead, deal, or document needs action first."),
            _make_step(2, "tool", "Create a priority task", "Create the primary internal task for the hottest current priority.", tool_name="createTask", tool_arguments={"title": priority_title, "due_date": task_due, "priority": "high", "notes": "Created from the agent runtime priority review.", "related_entity_type": priority_entity_type, "related_entity_id": priority_entity_id}),
            _make_step(3, "tool", "Draft the highest-value follow-up", f"Prepare the follow-up draft for {priority_lead}.", tool_name="createLeadFollowup", tool_arguments={"lead_id": lead_id, "tone": "warm"}),
            _make_step(4, "approval", "Stage priority outreach", "Pause before sending any external message tied to the current priority.", tool_name="sendLeadMessage", tool_arguments={"lead_reference": str(lead_id) if lead_id is not None else None, "lead_id": lead_id, "channel": "sms" if lead.get("phone") else "email", "body": _lead_follow_up_body(lead)}, requires_approval=True),
            _make_step(5, "summary", "Summarize the run", "Present what was handled and what still needs approval."),
        ]
    elif goal_type == "review_missing_items":
        if document_id:
            plan_summary = f"Review {document_name}, identify missing or unclear items, and prepare internal follow-up."
            steps = [
                _make_step(0, "inspect", "Load document context", f"Review the uploaded file and related context for {document_name}."),
                _make_step(1, "tool", "Compare against California knowledge", f"Check {document_name} for missing or unclear concepts.", tool_name="compareDocumentToKnowledgeBase", tool_arguments={"document_id": document_id, "query": f"Identify what is missing or unclear in {document_name}."}),
                _make_step(2, "analyze", "Review missing items", "Summarize what needs follow-up, clarification, or escalation."),
                _make_step(3, "tool", "Create a missing-items task", f"Create a task to review missing items in {document_name}.", tool_name="createTask", tool_arguments={"title": f"Resolve missing items in {document_name}", "due_date": task_due, "priority": "high", "notes": f"Missing-items review generated for {document_name}.", "related_entity_type": "lead" if lead_id is not None else None, "related_entity_id": lead_id}),
                _make_step(4, "summary", "Summarize the run", "Present missing items and internal next steps."),
            ]
        else:
            plan_summary = "Review the current deal or lead context, identify missing actions, and prepare internal follow-up."
            steps = [
                _make_step(0, "inspect", "Load current context", "Review the current record, tasks, and recent history."),
                _make_step(1, "tool", "Review the deal timeline", "Check for missing steps, overdue work, and at-risk items.", tool_name="getDealTimeline", tool_arguments={"lead_id": lead_id}),
                _make_step(2, "analyze", "Identify missing items", "Summarize what is missing, overdue, or unclear."),
                _make_step(3, "tool", "Create a remediation task", "Create the next internal task to close the identified gap.", tool_name="createTask", tool_arguments={"title": f"Resolve missing items for {lead_name}", "due_date": task_due, "priority": "high", "notes": f"Gap-closure task generated for goal: {goal_text}", "related_entity_type": "lead", "related_entity_id": lead_id}),
                _make_step(4, "summary", "Summarize the run", "Present missing items and the resulting next-step plan."),
            ]
        success_criteria = ["Missing items identified", "Internal follow-up prepared", "Run summarized clearly"]
    else:
        plan_summary = f"Review the current context, prepare the right follow-up plan, and pause before anything risky."
        success_criteria = ["Context reviewed", "Follow-up task prepared", "Draft staged safely", "Run summarized clearly"]
        steps = [
            _make_step(0, "inspect", "Load context", "Review the current lead, deal, or document context."),
            _make_step(1, "analyze", "Determine the follow-up plan", "Identify the right internal next step and the most useful draft to prepare."),
            _make_step(2, "tool", "Create an internal follow-up task", "Create the primary internal follow-up task.", tool_name="createTask", tool_arguments={"title": f"Prepare next follow-up for {lead_name}", "due_date": task_due, "priority": "high", "notes": f"Generated by agent runtime for goal: {goal_text}", "related_entity_type": "lead" if lead_id is not None else None, "related_entity_id": lead_id}),
            _make_step(3, "tool", "Draft the follow-up", f"Prepare the outbound follow-up draft for {lead_name}.", tool_name="createLeadFollowup", tool_arguments={"lead_id": lead_id, "tone": "warm"}),
            _make_step(4, "approval", "Stage the outbound follow-up", "Pause before sending any external follow-up.", tool_name="sendLeadMessage", tool_arguments={"lead_reference": str(lead_id) if lead_id is not None else None, "lead_id": lead_id, "channel": "sms" if lead.get("phone") else "email", "body": _lead_follow_up_body(lead)}, requires_approval=True),
            _make_step(5, "summary", "Summarize the run", "Present completed work, any pending approval, and the next steps."),
        ]
    return {"summary": plan_summary, "success_criteria": success_criteria, "steps": steps}, steps, plan_summary


def _step_result_summary(step: AgentRunStep) -> str | None:
    payload = dict(step.result_payload or {})
    if isinstance(payload.get("summary"), str) and payload.get("summary"):
        return str(payload["summary"])
    if isinstance(payload.get("assistant_answer"), str) and payload.get("assistant_answer"):
        return str(payload["assistant_answer"])
    if step.status == "completed":
        return step.title
    return None


def _dedupe_lines(items: list[str], *, limit: int | None = None) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        normalized = str(item or "").strip()
        if not normalized:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
        if limit is not None and len(result) >= limit:
            break
    return result


def _summary_title_for_goal(goal_type: str) -> str:
    titles = {
        "handle_lead": "Lead handled",
        "handle_deal": "Deal reviewed",
        "handle_document": "Document processed",
        "prepare_showing": "Showing prepared",
        "handle_priorities": "Priorities handled",
        "review_missing_items": "Missing items reviewed",
        "create_follow_up_plan": "Follow-up plan prepared",
    }
    return titles.get(goal_type, "Agent run")


def _completed_lines(steps: list[AgentRunStep]) -> list[str]:
    items: list[str] = []
    for step in steps:
        if step.status != "completed" or step.step_type == "summary":
            continue
        summary = _step_result_summary(step)
        if summary:
            items.append(summary)
    return _dedupe_lines(items, limit=6)


def _auto_action_lines(steps: list[AgentRunStep]) -> list[str]:
    items: list[str] = []
    for step in steps:
        if step.status != "completed" or not step.tool_name:
            continue
        payload = dict(step.result_payload or {})
        execution = payload.get("execution")
        if not isinstance(execution, dict) or not execution.get("auto_executed"):
            continue
        policy = get_action_policy(step.tool_name, dict(step.tool_arguments or {}))
        if not policy.is_mutation or policy.is_external:
            continue
        items.append(_step_result_summary(step) or step.title)
    return _dedupe_lines(items, limit=6)


def _pending_approval_lines(steps: list[AgentRunStep]) -> list[str]:
    items: list[str] = []
    for step in steps:
        if step.status != "waiting_approval":
            continue
        payload = dict(step.result_payload or {})
        preview = payload.get("preview")
        if isinstance(preview, dict):
            subject = preview.get("subject") or preview.get("title")
            if isinstance(subject, str) and subject:
                items.append(f"{step.title}: {subject}")
                continue
        items.append(step.title)
    return _dedupe_lines(items, limit=4)


def _insight_lines(run: AgentRun, steps: list[AgentRunStep]) -> list[str]:
    items: list[str] = []
    context = dict(run.context_payload or {})
    for step in steps:
        if step.status != "completed":
            continue
        payload = dict(step.result_payload or {})
        if step.tool_name == "getDealTimeline":
            summary = payload.get("summary")
            if isinstance(summary, dict):
                headline = summary.get("headline")
                if isinstance(headline, str) and headline:
                    items.append(headline)
            for risk in list(payload.get("risks") or [])[:2]:
                if isinstance(risk, dict) and risk.get("title") and risk.get("description"):
                    items.append(f"Risk: {risk['title']}: {risk['description']}")
            for missing in list(payload.get("missing_actions") or [])[:2]:
                if isinstance(missing, dict) and missing.get("title") and missing.get("description"):
                    items.append(f"Missing action: {missing['title']}: {missing['description']}")
            for action in list(payload.get("next_best_actions") or [])[:2]:
                if isinstance(action, dict) and action.get("title") and action.get("rationale"):
                    items.append(f"Next best action: {action['title']}: {action['rationale']}")
        elif payload.get("type") == "document_intelligence":
            summary = payload.get("summary")
            if isinstance(summary, str) and summary:
                items.append(summary)
            for deadline in list(payload.get("deadlines") or [])[:2]:
                if isinstance(deadline, dict) and deadline.get("title"):
                    date = deadline.get("date") or "date not clear"
                    items.append(f"Deadline: {deadline['title']} ({date})")
            for action_item in list(payload.get("action_items") or [])[:2]:
                if isinstance(action_item, dict) and action_item.get("title") and action_item.get("description"):
                    items.append(f"Action item: {action_item['title']}: {action_item['description']}")
            for uncertainty in list(payload.get("risks_or_uncertainties") or [])[:2]:
                if isinstance(uncertainty, str) and uncertainty:
                    items.append(f"Needs review: {uncertainty}")
        elif payload.get("type") == "document_kb_comparison":
            summary = payload.get("summary")
            if isinstance(summary, str) and summary:
                items.append(summary)
            status_counts = payload.get("status_counts")
            if isinstance(status_counts, dict):
                unclear = status_counts.get("unclear")
                not_found = status_counts.get("not_found")
                if isinstance(unclear, int) and unclear:
                    items.append(f"{unclear} California concepts were still unclear.")
                if isinstance(not_found, int) and not_found:
                    items.append(f"{not_found} California concepts were not found in the document.")
            for suggestion in list(payload.get("follow_up_suggestions") or [])[:2]:
                if isinstance(suggestion, str) and suggestion:
                    items.append(suggestion)
        elif step.step_type == "analyze":
            summary = _step_result_summary(step)
            if summary:
                items.append(summary)
    if run.goal_type == "handle_priorities":
        top_priority = next((item for item in list(context.get("priority_items") or []) if isinstance(item, dict)), None)
        if isinstance(top_priority, dict):
            title = top_priority.get("title")
            reason = top_priority.get("reason")
            if isinstance(title, str) and title:
                if isinstance(reason, str) and reason:
                    items.append(f"Top priority: {title}: {reason}")
                else:
                    items.append(f"Top priority: {title}")
    if run.goal_type == "prepare_showing":
        showing_event = context.get("showing_event")
        if isinstance(showing_event, dict) and showing_event.get("starts_at"):
            items.append(f"Showing timing: {showing_event.get('starts_at')}")
    return _dedupe_lines(items, limit=6)


def _next_step_lines(run: AgentRun, steps: list[AgentRunStep]) -> list[str]:
    items: list[str] = []
    if run.status == "stale":
        items.append("This run is stale. Start a new run if you still want this work handled.")
        return _dedupe_lines(items, limit=3)
    if run.status == "canceled":
        items.append("This run was canceled before any remaining staged actions executed.")
        return _dedupe_lines(items, limit=3)
    pending = _pending_approval_lines(steps)
    if pending:
        items.append(f"Review the staged approval item: {pending[0]}")
    for step in steps:
        if step.status != "completed":
            continue
        payload = dict(step.result_payload or {})
        if step.tool_name == "getDealTimeline":
            for action in list(payload.get("next_best_actions") or [])[:2]:
                if isinstance(action, dict) and action.get("title"):
                    rationale = action.get("rationale")
                    if isinstance(rationale, str) and rationale:
                        items.append(f"{action['title']}: {rationale}")
                    else:
                        items.append(str(action["title"]))
        elif payload.get("type") == "document_intelligence":
            for action in list(payload.get("recommended_actions") or [])[:2]:
                if isinstance(action, str) and action:
                    items.append(action)
                elif isinstance(action, dict):
                    label = str(action.get("label") or "").strip()
                    title = str((action.get("arguments") or {}).get("title") or "").strip() if isinstance(action.get("arguments"), dict) else ""
                    if label:
                        items.append(label)
                    elif title:
                        items.append(title)
        elif payload.get("type") == "document_kb_comparison":
            for action in list(payload.get("recommended_actions") or [])[:2]:
                if isinstance(action, str) and action:
                    items.append(action)
                elif isinstance(action, dict):
                    label = str(action.get("label") or "").strip()
                    title = str((action.get("arguments") or {}).get("title") or "").strip() if isinstance(action.get("arguments"), dict) else ""
                    if label:
                        items.append(label)
                    elif title:
                        items.append(title)
    if run.status == "failed" and run.last_error:
        items.append(run.last_error)
    if not items and run.status == "completed":
        items.append("Review the completed run summary and move to the next priority.")
    return _dedupe_lines(items, limit=4)


def _refresh_summary(db: Session, run: AgentRun) -> None:
    steps = (
        db.query(AgentRunStep)
        .filter(AgentRunStep.run_id == run.id)
        .order_by(AgentRunStep.step_index.asc())
        .all()
    )
    completed = _completed_lines(steps)
    auto_actions = _auto_action_lines(steps)
    pending_approval = _pending_approval_lines(steps)
    insights = _insight_lines(run, steps)
    next_steps = _next_step_lines(run, steps)
    waiting_step = next((step for step in steps if step.status == "waiting_approval"), None)
    if run.status == "completed":
        headline = f"Completed: {run.goal_text}"
    elif run.status == "awaiting_approval":
        headline = f"Paused: {run.goal_text}"
    elif run.status == "stale":
        headline = f"Stale: {run.goal_text}"
    elif run.status == "canceled":
        headline = f"Canceled: {run.goal_text}"
    elif run.status == "failed":
        headline = f"Blocked: {run.goal_text}"
    else:
        headline = f"In progress: {run.goal_text}"
    run.summary_payload = {
        "headline": headline,
        "bullets": completed,
        "waiting_for": waiting_step.title if waiting_step else None,
        "title": _summary_title_for_goal(run.goal_type),
        "completed": completed,
        "auto_actions": auto_actions,
        "pending_approval": pending_approval,
        "insights": insights,
        "next_steps": next_steps,
    }


def _mark_step_completed(step: AgentRunStep, payload: dict[str, Any] | None = None) -> None:
    step.status = "completed"
    step.result_payload = dict(payload or {})
    step.error_message = None
    step.completed_at = _now()


def _complete_non_tool_step(run: AgentRun, step: AgentRunStep) -> None:
    context = dict(run.context_payload or {})
    if step.step_type == "inspect":
        payload = {"summary": step.description, "context_keys": sorted(key for key, value in context.items() if value)}
        if step.title.lower().startswith("load lead") and context.get("lead"):
            payload["lead"] = context["lead"]
        elif "document" in step.title.lower() and context.get("document"):
            payload["document"] = context["document"]
        elif "priorit" in step.title.lower():
            payload["priority_count"] = len(context.get("priority_items") or [])
        _mark_step_completed(step, payload)
        return
    if step.step_type == "analyze":
        summary = step.description
        if context.get("deal_timeline"):
            timeline = context["deal_timeline"]
            summary = timeline.get("summary", {}).get("headline") or summary
        elif context.get("document"):
            summary = f"Analyzed {context['document'].get('file_name') or 'document'} for follow-up items."
        elif context.get("lead"):
            summary = f"Reviewed follow-up signals for {context['lead'].get('name') or 'the active lead'}."
        _mark_step_completed(step, {"summary": summary})
        return
    _mark_step_completed(step, {"summary": step.description})


def _adjust_tool_arguments_for_step(db: Session, run: AgentRun, step: AgentRunStep, updates: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(step.tool_arguments or {})
    if updates:
        args.update(updates)
    reschedule_to = (updates or {}).get("reschedule_to")
    if reschedule_to:
        if "starts_at" in args:
            original_start = args.get("starts_at")
            original_end = args.get("ends_at")
            args["starts_at"] = reschedule_to
            if original_start and original_end:
                try:
                    start_dt = datetime.fromisoformat(str(original_start).replace("Z", "+00:00"))
                    end_dt = datetime.fromisoformat(str(original_end).replace("Z", "+00:00"))
                    new_start = datetime.fromisoformat(str(reschedule_to).replace("Z", "+00:00"))
                    args["ends_at"] = (new_start + (end_dt - start_dt)).isoformat()
                except ValueError:
                    pass
        elif "due_date" in args:
            args["due_date"] = reschedule_to
    if step.tool_name in {"createLeadFollowup", "sendLeadMessage", "sendEmail", "sendSms"}:
        guidance = learning_guidance_for_message(db, team_id=run.team_id, user_id=run.user_id)
        preferred_tone = guidance.get("preferred_tone")
        preferred_length_bucket = guidance.get("preferred_length_bucket")
        if preferred_tone and "tone" not in args:
            args["tone"] = preferred_tone
        if preferred_length_bucket and isinstance(args.get("body"), str):
            body = str(args["body"]).strip()
            if preferred_length_bucket == "short":
                first_sentence = next((segment.strip() for segment in re.split(r"(?<=[.!?])\s+", body) if segment.strip()), body)
                args["body"] = first_sentence
            elif preferred_length_bucket == "medium":
                sentences = [segment.strip() for segment in re.split(r"(?<=[.!?])\s+", body) if segment.strip()]
                if len(sentences) > 2:
                    args["body"] = " ".join(sentences[:2])
        if guidance:
            args["learning_guidance"] = guidance
    return args


def _skip_step(step: AgentRunStep, reason: str) -> None:
    step.status = "skipped"
    step.result_payload = {"summary": reason}
    step.error_message = None
    step.completed_at = _now()


def _execute_step(db: Session, run: AgentRun, step: AgentRunStep, *, confirmed: bool = False, updates: dict[str, Any] | None = None, safe_only: bool = False) -> bool:
    if confirmed and step.status == "waiting_approval":
        step.approval_action_id = None
        run.pending_decision = {k: v for k, v in dict(run.pending_decision or {}).items() if k == "safe_only"}
    step.status = "running"
    db.flush()
    if step.step_type in {"inspect", "analyze", "summary"}:
        _complete_non_tool_step(run, step)
        run.current_step_index = step.step_index + 1
        return True
    if not step.tool_name:
        step.status = "failed"
        step.error_message = "No tool was configured for this step."
        run.status = "failed"
        run.last_error = step.error_message
        return False
    tool_args = _adjust_tool_arguments_for_step(db, run, step, updates)
    policy = get_action_policy(step.tool_name, tool_args)
    if safe_only and policy.is_mutation and (policy.is_external or policy.risk == "high"):
        _skip_step(step, f"Skipped {step.title.lower()} because the run is limited to safe internal steps.")
        record_agent_run_feedback(
            db,
            run_id=run.id,
            run_step_id=step.id,
            session_id=run.session_id,
            team_id=run.team_id,
            user_id=run.user_id,
            action_type=step.tool_name,
            context=dict(run.context_payload or {}),
            signal="skipped",
            metadata={"reason": "safe_only"},
        )
        run.current_step_index = step.step_index + 1
        return True
    result = execute_tool(db, step.tool_name, tool_args, dict(run.context_payload or {}), confirmed=confirmed)
    step.tool_arguments = tool_args
    step.result_payload = {
        **dict(result.result_payload or {}),
        "summary": dict(result.result_payload or {}).get("summary") or result.description or step.title,
    }
    step.requires_approval = bool(result.requires_confirmation and not confirmed)
    if result.status == "pending_confirmation" and not confirmed:
        step.status = "waiting_approval"
        step.approval_action_id = step.id
        step.error_message = None
        run.status = "awaiting_approval"
        run.pending_decision = {
            "target_step_id": step.id,
            "title": step.title,
            "tool_name": step.tool_name,
            "preview": dict(result.result_payload or {}),
            "safe_only": bool((run.pending_decision or {}).get("safe_only")),
        }
        run.current_step_index = step.step_index
        record_agent_run_step_outcome(
            db,
            run_id=run.id,
            run_step_id=step.id,
            session_id=run.session_id,
            message_id=None,
            action_type=step.tool_name,
            team_id=run.team_id,
            user_id=run.user_id,
            raw_input=tool_args,
            result_payload=step.result_payload,
            context=dict(run.context_payload or {}),
            status="waiting_approval",
        )
        _append_audit(db, run, "assistant_agent_waiting_approval", f"Paused agent run for approval: {step.title}", payload={"run_id": run.id, "step_id": step.id, "tool_name": step.tool_name})
        return False
    if result.status == "pending_confirmation":
        step.status = "failed"
        step.error_message = f"Confirmed step {step.title} returned to pending confirmation unexpectedly."
        run.status = "failed"
        run.last_error = step.error_message
        run.pending_decision = {}
        return False
    if result.status == "pending_confirmation":
        step.status = "failed"
        step.error_message = f"Confirmed step {step.title} returned to pending confirmation unexpectedly."
        run.status = "failed"
        run.last_error = step.error_message
        run.pending_decision = {}
        return False
    if result.status == "failed":
        step.status = "failed"
        step.approval_action_id = None
        step.completed_at = _now()
        step.error_message = result.description
        run.status = "failed"
        run.last_error = result.description
        run.pending_decision = {}
        record_agent_run_step_outcome(
            db,
            run_id=run.id,
            run_step_id=step.id,
            session_id=run.session_id,
            message_id=None,
            action_type=step.tool_name,
            team_id=run.team_id,
            user_id=run.user_id,
            raw_input=tool_args,
            result_payload=step.result_payload,
            context=dict(run.context_payload or {}),
            status="failed",
        )
        _append_audit(db, run, "assistant_agent_step_failed", f"Agent step failed: {step.title}", payload={"run_id": run.id, "step_id": step.id, "tool_name": step.tool_name, "error": result.description})
        return False
    step.status = "completed"
    step.approval_action_id = None
    step.completed_at = _now()
    run.current_step_index = step.step_index + 1
    run.pending_decision = {
        k: v
        for k, v in dict(run.pending_decision or {}).items()
        if k == "safe_only" and bool(v)
    }
    record_agent_run_step_outcome(
        db,
        run_id=run.id,
        run_step_id=step.id,
        session_id=run.session_id,
        message_id=None,
        action_type=step.tool_name,
        team_id=run.team_id,
        user_id=run.user_id,
        raw_input=tool_args,
        result_payload=step.result_payload,
        context=dict(run.context_payload or {}),
        status="completed",
    )
    _append_audit(db, run, "assistant_agent_step_completed", f"Completed agent step: {step.title}", payload={"run_id": run.id, "step_id": step.id, "tool_name": step.tool_name})
    return True


def _find_target_step(db: Session, run: AgentRun, target_step_id: str | None = None) -> AgentRunStep | None:
    steps = (
        db.query(AgentRunStep)
        .filter(AgentRunStep.run_id == run.id)
        .order_by(AgentRunStep.step_index.asc())
        .all()
    )
    actionable_statuses = {"waiting_approval", "running", "pending"}
    if target_step_id:
        targeted = next((step for step in steps if step.id == target_step_id), None)
        if targeted is not None and targeted.status in actionable_statuses:
            return targeted
    pending_id = (run.pending_decision or {}).get("target_step_id")
    if pending_id:
        pending = next((step for step in steps if step.id == pending_id), None)
        if pending is not None and pending.status in actionable_statuses:
            return pending
    return next((step for step in steps if step.status in actionable_statuses), None)


def _run_execution_loop(db: Session, run: AgentRun, snapshots: list[AgentRunResponse]) -> None:
    safe_only = bool((run.pending_decision or {}).get("safe_only"))
    steps = (
        db.query(AgentRunStep)
        .filter(AgentRunStep.run_id == run.id)
        .order_by(AgentRunStep.step_index.asc())
        .all()
    )
    for step in steps:
        if step.status in {"completed", "skipped", "canceled"}:
            continue
        if step.status == "waiting_approval":
            run.status = "awaiting_approval"
            run.current_step_index = step.step_index
            return
        run.status = "active"
        completed = _execute_step(db, run, step, safe_only=safe_only)
        db.commit()
        db.refresh(run)
        _refresh_summary(db, run)
        db.commit()
        snapshots.append(serialize_agent_run(db, run))
        if run.team_id is not None:
            reconcile_learning_state(db, team_id=run.team_id, user_id=run.user_id)
        if not completed:
            return
    if all(step.status in {"completed", "skipped"} for step in steps):
        run.status = "completed"
        run.completed_at = _now()
        run.pending_decision = {
            k: v
            for k, v in dict(run.pending_decision or {}).items()
            if k == "safe_only" and bool(v)
        }
        _refresh_summary(db, run)
        db.commit()
        if run.team_id is not None:
            reconcile_learning_state(db, team_id=run.team_id, user_id=run.user_id)
        _append_audit(db, run, "assistant_agent_completed", f"Completed agent run: {run.goal_text}", payload={"run_id": run.id})


def _build_reply(run_response: AgentRunResponse) -> str:
    summary = run_response.summary
    if summary is None:
        return "The agent run is ready."
    pending = list(summary.pending_approval[:2]) if summary.pending_approval else ([summary.waiting_for] if summary.waiting_for else [])
    return format_operator_response(
        summary=summary.title or summary.headline,
        what_matters=list((summary.completed or summary.bullets)[:3]) + list(summary.insights[:2]),
        pending=pending,
        next_steps=list(summary.next_steps[:3]),
    )


def _build_suggested_prompts(run_response: AgentRunResponse) -> list[str]:
    if run_response.status == "awaiting_approval":
        return ["Confirm that", "Change it", "Run the safe parts only"]
    if run_response.status == "completed":
        return ["Handle this lead", "Take care of this deal", "Review this document and create next steps"]
    return ["Just summarize instead", "Run the safe parts only"]


def _create_run(db: Session, session: AssistantSession, goal_type: str, goal_text: str, context: dict[str, Any]) -> AgentRun:
    scope_identity = _scope_identity(goal_type, context)
    recent_runs = (
        db.query(AgentRun)
        .filter(AgentRun.session_id == session.id)
        .order_by(AgentRun.created_at.desc())
        .limit(6)
        .all()
    )
    cutoff = _now() - RUN_DEDUPLICATION_WINDOW
    for existing in recent_runs:
        existing = _normalize_run_record(db, existing)
        if not existing.created_at or existing.created_at < cutoff:
            continue
        if _normalize_text(existing.goal_text) != _normalize_text(goal_text):
            continue
        if _scope_identity(existing.goal_type, dict(existing.context_payload or {})) != scope_identity:
            continue
        return existing

    plan_payload, steps, scope_summary = _build_plan(db, goal_type, goal_text, context)
    run = AgentRun(
        id=uuid4().hex,
        session_id=session.id,
        user_id=session.user_id,
        team_id=session.team_id,
        status="active",
        goal_type=goal_type,
        goal_text=goal_text,
        mode=normalize_auto_mode(context.get("assistant_auto_mode")),
        current_step_index=0,
        goal_payload={
            "type": goal_type,
            "goal": goal_text,
            "scope": scope_summary,
            "source_message": goal_text,
        },
        context_payload=context,
        plan_payload=plan_payload,
        summary_payload={
            "headline": f"Started: {goal_text}",
            "bullets": [],
            "waiting_for": None,
            "title": _summary_title_for_goal(goal_type),
            "completed": [],
            "auto_actions": [],
            "pending_approval": [],
            "insights": [],
            "next_steps": [],
        },
        pending_decision={},
    )
    db.add(run)
    db.flush()
    for item in steps:
        db.add(
            AgentRunStep(
                id=item["id"],
                run_id=run.id,
                session_id=session.id,
                step_index=item["step_index"],
                step_type=item["step_type"],
                title=item["title"],
                description=item["description"],
                status="pending",
                tool_name=item["tool_name"],
                tool_arguments=item["tool_arguments"],
                requires_approval=bool(item["requires_approval"]),
                execution_mode=run.mode,
            )
        )
    db.commit()
    db.refresh(run)
    _append_audit(db, run, "assistant_agent_started", f"Started agent run: {goal_text}", payload={"run_id": run.id, "goal_type": goal_type})
    return run


def decide_agent_run(
    db: Session,
    session: AssistantSession,
    run_id: str,
    request: AgentRunDecisionRequest,
) -> AgentRuntimeTurnOutcome:
    run = get_run(db, session.id, run_id, user_id=session.user_id, team_id=session.team_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found")
    run = _normalize_run_record(db, run)
    if run.status not in ACTIVE_RUN_STATUSES:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "assistant_run_inactive",
                "message": f'This run is {run.status.replace("_", " ")} and can no longer continue.',
                "run_id": run.id,
                "run_status": run.status,
            },
        )
    snapshots: list[AgentRunResponse] = [serialize_agent_run(db, run)]
    step = _find_target_step(db, run, request.target_step_id)
    decision = request.decision
    safe_only = bool((run.pending_decision or {}).get("safe_only"))
    if decision == "cancel":
        run.status = "canceled"
        run.completed_at = _now()
        run.last_error = None
        for item in db.query(AgentRunStep).filter(AgentRunStep.run_id == run.id, AgentRunStep.status.in_(["pending", "running", "waiting_approval"])).all():
            item.status = "canceled"
            item.completed_at = _now()
            if item.tool_name:
                record_agent_run_feedback(
                    db,
                    run_id=run.id,
                    run_step_id=item.id,
                    session_id=run.session_id,
                    team_id=run.team_id,
                    user_id=run.user_id,
                    action_type=item.tool_name,
                    context=dict(run.context_payload or {}),
                    signal="canceled",
                )
        run.pending_decision = {}
        _refresh_summary(db, run)
        if run.team_id is not None:
            reconcile_learning_state(db, team_id=run.team_id, user_id=run.user_id)
        db.commit()
        _append_audit(db, run, "assistant_agent_canceled", f"Canceled agent run: {run.goal_text}", decision=decision, payload={"run_id": run.id})
        response = serialize_agent_run(db, run)
        snapshots.append(response)
        return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=_build_suggested_prompts(response), snapshots=snapshots)
    if step is None:
        response = serialize_agent_run(db, run)
        return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=_build_suggested_prompts(response), snapshots=snapshots)
    if decision == "skip":
        _skip_step(step, f"Skipped by user: {step.title}")
        if step.tool_name:
            record_agent_run_feedback(
                db,
                run_id=run.id,
                run_step_id=step.id,
                session_id=run.session_id,
                team_id=run.team_id,
                user_id=run.user_id,
                action_type=step.tool_name,
                context=dict(run.context_payload or {}),
                signal="skipped",
            )
        run.status = "active"
        run.current_step_index = step.step_index + 1
        run.pending_decision = {
            k: v
            for k, v in dict(run.pending_decision or {}).items()
            if k == "safe_only" and bool(v)
        }
        _append_audit(db, run, "assistant_agent_decision", f"Skipped agent step: {step.title}", decision=decision, payload={"run_id": run.id, "step_id": step.id})
    elif decision == "safe_only":
        run.pending_decision = {
            **dict(run.pending_decision or {}),
            "safe_only": True,
        }
        if step.status == "waiting_approval":
            _skip_step(step, f"Skipped {step.title.lower()} because the user requested safe internal steps only.")
            if step.tool_name:
                record_agent_run_feedback(
                    db,
                    run_id=run.id,
                    run_step_id=step.id,
                    session_id=run.session_id,
                    team_id=run.team_id,
                    user_id=run.user_id,
                    action_type=step.tool_name,
                    context=dict(run.context_payload or {}),
                    signal="skipped",
                    metadata={"reason": "safe_only"},
                )
            run.current_step_index = step.step_index + 1
        run.status = "active"
        if request.updates.get("complete_when_safe"):
            for item in db.query(AgentRunStep).filter(AgentRunStep.run_id == run.id, AgentRunStep.status == "pending").all():
                policy = get_action_policy(item.tool_name or "", dict(item.tool_arguments or {}))
                if item.step_type == "approval" or (item.tool_name and policy.is_mutation and (policy.is_external or policy.risk == "high")):
                    _skip_step(item, "Skipped because the user requested safe internal steps only.")
                    if item.tool_name:
                        record_agent_run_feedback(
                            db,
                            run_id=run.id,
                            run_step_id=item.id,
                            session_id=run.session_id,
                            team_id=run.team_id,
                            user_id=run.user_id,
                            action_type=item.tool_name,
                            context=dict(run.context_payload or {}),
                            signal="skipped",
                            metadata={"reason": "safe_only"},
                        )
        _append_audit(db, run, "assistant_agent_decision", f"Continuing agent run in safe-only mode: {run.goal_text}", decision=decision, payload={"run_id": run.id, "step_id": step.id})
    elif decision == "edit" and step.status == "waiting_approval":
        updates = {k: v for k, v in dict(request.updates or {}).items() if k != "edit_requested"}
        updated_arguments = _adjust_tool_arguments_for_step(db, run, step, updates)
        existing_payload = dict(step.result_payload or {})
        preview = dict(existing_payload.get("preview") or {})
        preview.update(updated_arguments)
        step.tool_arguments = updated_arguments
        step.result_payload = {
            **existing_payload,
            "preview": preview,
            "summary": existing_payload.get("summary") or f"Updated preview for {step.title}",
        }
        run.status = "awaiting_approval"
        run.pending_decision = {
            **dict(run.pending_decision or {}),
            "target_step_id": step.id,
            "title": step.title,
            "tool_name": step.tool_name,
            "preview": preview,
            "safe_only": bool((run.pending_decision or {}).get("safe_only")),
        }
        if step.tool_name:
            record_agent_run_feedback(
                db,
                run_id=run.id,
                run_step_id=step.id,
                session_id=run.session_id,
                team_id=run.team_id,
                user_id=run.user_id,
                action_type=step.tool_name,
                context=dict(run.context_payload or {}),
                signal="edited_heavily" if updates else "edited",
                metadata={"fields": sorted(updates.keys())},
            )
        _append_audit(db, run, "assistant_agent_decision", f"Updated staged agent step: {step.title}", decision=decision, payload={"run_id": run.id, "step_id": step.id})
        _refresh_summary(db, run)
        if run.team_id is not None:
            reconcile_learning_state(db, team_id=run.team_id, user_id=run.user_id)
        db.commit()
        response = serialize_agent_run(db, run)
        snapshots.append(response)
        return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=_build_suggested_prompts(response), snapshots=snapshots)
    else:
        updates = dict(request.updates or {})
        run.status = "active"
        completed = _execute_step(db, run, step, confirmed=decision == "confirm", updates=updates, safe_only=safe_only)
        if not completed and run.status == "awaiting_approval":
            _append_audit(db, run, "assistant_agent_decision", f"Updated approval step: {step.title}", decision=decision, payload={"run_id": run.id, "step_id": step.id})
            db.commit()
            response = serialize_agent_run(db, run)
            snapshots.append(response)
            return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=_build_suggested_prompts(response), snapshots=snapshots)
        _append_audit(db, run, "assistant_agent_decision", f"Applied decision to agent step: {step.title}", decision=decision, payload={"run_id": run.id, "step_id": step.id})
    _refresh_summary(db, run)
    if run.team_id is not None:
        reconcile_learning_state(db, team_id=run.team_id, user_id=run.user_id)
    db.commit()
    snapshots.append(serialize_agent_run(db, run))
    _run_execution_loop(db, run, snapshots)
    db.refresh(run)
    _refresh_summary(db, run)
    db.commit()
    response = serialize_agent_run(db, run)
    snapshots.append(response)
    return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=_build_suggested_prompts(response), snapshots=snapshots)


def execute_agent_runtime_turn(
    db: Session,
    session: AssistantSession,
    message: str,
    context_payload: dict[str, Any],
) -> AgentRuntimeTurnOutcome:
    routing = classify_agent_runtime_request(db, session, message, context_payload)
    active_run = get_active_run(db, session.id, user_id=session.user_id, team_id=session.team_id)
    snapshots: list[AgentRunResponse] = []
    if active_run is not None:
        intent = detect_user_intent(message, active_run=active_run, context_payload=context_payload)
        if intent.intent in {"approval_decision", "edit_request"} and intent.decision is not None:
            _, inferred_updates = _infer_followup_decision(message)
            return decide_agent_run(
                db,
                session,
                active_run.id,
                AgentRunDecisionRequest(decision=intent.decision, updates=inferred_updates),
            )
        if routing.supersede_active_run_id == active_run.id:
            _expire_or_supersede_run(
                db,
                active_run,
                status="stale",
                reason=f'A newer request replaced this run before it finished: "{message}".',
            )
            snapshots.append(serialize_agent_run(db, active_run))
            active_run = None
        elif routing.route_kind == "continue":
            run = active_run
        else:
            run = active_run
    if active_run is None or routing.route_kind == "new":
        goal_type = routing.goal_type or _classify_goal_type(message, context_payload)
        if goal_type is None:
            raise HTTPException(status_code=400, detail="Message does not map to an agent runtime goal.")
        context = _build_goal_context(db, session, message, context_payload, goal_type)
        run = _create_run(db, session, goal_type, message, context)
        snapshots.append(serialize_agent_run(db, run))
    goal_pack = GOAL_PACKS.get(run.goal_type)
    required_context: tuple[str, str] | None = None
    if goal_pack is not None:
        for key in goal_pack.required_context_keys:
            if not (run.context_payload or {}).get(key):
                required_context = (key, goal_pack.missing_context_message or f"I need {key.replace('_', ' ')} context before I can continue.")
                break
    else:
        legacy_required_context: dict[str, tuple[str, str]] = {
            "create_follow_up_plan": ("lead", "I need a lead context to prepare the follow-up plan."),
        }
        required_context = legacy_required_context.get(run.goal_type)
        if required_context is not None and (run.context_payload or {}).get(required_context[0]):
            required_context = None
    if required_context is not None:
        run.status = "failed"
        run.completed_at = _now()
        run.last_error = required_context[1]
        run.summary_payload = {
            "headline": f"Blocked: {run.goal_text}",
            "bullets": [],
            "waiting_for": required_context[1],
            "title": _summary_title_for_goal(run.goal_type),
            "completed": [],
            "auto_actions": [],
            "pending_approval": [],
            "insights": [],
            "next_steps": [required_context[1]],
        }
        db.commit()
        response = serialize_agent_run(db, run)
        snapshots.append(response)
        return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=["Just summarize instead"], snapshots=snapshots)
    _run_execution_loop(db, run, snapshots)
    db.refresh(run)
    _refresh_summary(db, run)
    db.commit()
    response = serialize_agent_run(db, run)
    snapshots.append(response)
    return AgentRuntimeTurnOutcome(reply=_build_reply(response), run=response, suggested_prompts=_build_suggested_prompts(response), snapshots=snapshots)
