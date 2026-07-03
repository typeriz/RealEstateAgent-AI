from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.automation_log import append_automation_event
from app.db.automation_preferences import DEFAULT_AGENT_KEY, get_automation_preferences
from app.db.lead_interactions_dao import create_lead_interaction, get_interactions_for_lead
from app.db.leads_dao import get_all_leads, get_lead_by_id
from app.models.lead import Lead
from app.schemas.generated_messages import GeneratedMessageResponse
from app.services.billing import METRIC_AUTO_MESSAGES, track_usage_and_enforce_limit
from app.services.lead_conversion import LeadConversionSnapshot, persist_conversion_snapshot
from app.services.lead_sequences import build_sequence_state, get_sequence_template
from app.services.policy_lab import ResolvedPolicyRuntime
from app.services.sms_integrations import sms_provider_status, sync_sms_timeline
from app.services.team_control import append_audit_log, get_team, resolve_automation_preferences_for_lead, resolve_approval_queue_item, upsert_approval_queue_item


SAFE_AUTOMATION_KINDS = {"first_response", "follow_up", "nurture", "appointment_booking", "check_in", "reactivation"}
FINANCING_TERMS = ("pre-approve", "preapprove", "lender", "mortgage", "loan", "rate", "apr", "down payment", "afford")
COMPLEX_TERMS = ("contract", "contingency", "earnest", "escrow", "inspection", "legal", "lawsuit")
NEGATIVE_TERMS = ("stop", "unsubscribe", "leave me alone", "annoy", "upset", "angry", "not interested")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _latest_inbound_text(snapshot: LeadConversionSnapshot) -> str:
    for message in reversed(snapshot.conversation_messages):
        if message["direction"] == "inbound":
            return str(message["content"] or "")
    return ""


def count_unanswered_outbound_messages(snapshot: LeadConversionSnapshot) -> int:
    count = 0
    for message in reversed(snapshot.conversation_messages):
        if message["direction"] == "inbound":
            break
        if message["direction"] == "outbound":
            count += 1
    return count


def detect_opt_out(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in ("stop", "unsubscribe", "do not text", "don't text", "do not contact"))


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in terms)


def infer_sequence_strategy(sequence: dict[str, Any], draft: GeneratedMessageResponse) -> str:
    step = f"{sequence.get('current_step', '')} {draft.template or ''}".lower()
    if "appointment" in step or "showing" in step or "consult" in step:
        return "appointment_booking"
    if "nurture" in step or "market pulse" in step:
        return "nurture"
    if "finance" in step or "pre-approval" in step:
        return "finance"
    if "reactivation" in step:
        return "re_engage"
    return "follow_up"


def evaluate_auto_send_guardrails(
    *,
    lead: Lead,
    snapshot: LeadConversionSnapshot,
    sequence: dict[str, Any],
    draft: GeneratedMessageResponse,
    preferences: dict[str, Any] | None = None,
    runtime_policy: ResolvedPolicyRuntime | None = None,
) -> dict[str, Any]:
    prefs = preferences or get_automation_preferences(DEFAULT_AGENT_KEY)
    mode = str(sequence.get("mode_override") or prefs.get("automation_mode") or "review_before_send")
    provider_ready = any(item.get("can_send") for item in sms_provider_status()["providers"] if item["id"] != "local")
    latest_inbound = _latest_inbound_text(snapshot)
    unanswered = count_unanswered_outbound_messages(snapshot)
    policy_thresholds = runtime_policy.bundle_payload.guardrail_thresholds if runtime_policy is not None else None
    unanswered_cap = int(prefs.get("max_unanswered_outbound", 2))
    if policy_thresholds is not None and policy_thresholds.max_unanswered_outbound_cap is not None:
        unanswered_cap = min(unanswered_cap, int(policy_thresholds.max_unanswered_outbound_cap))
    review_negative_sentiment = bool(prefs.get("human_review_on_negative_sentiment", True)) or bool(
        policy_thresholds.always_review_negative_sentiment if policy_thresholds is not None else False
    )
    review_financing = bool(prefs.get("human_review_on_financing", True)) or bool(
        policy_thresholds.always_review_financing if policy_thresholds is not None else False
    )
    always_review_templates = {
        str(item).strip().lower()
        for item in (
            policy_thresholds.always_review_templates
            if policy_thresholds is not None
            else []
        )
        if str(item).strip()
    }
    reasons: list[str] = []
    decision = "review_required"
    explanation = "Prepared for review."

    if detect_opt_out(latest_inbound):
        reasons.append("opt_out_detected")
    if _contains_any(latest_inbound, NEGATIVE_TERMS) and review_negative_sentiment:
        reasons.append("negative_sentiment")
    if _contains_any(latest_inbound, FINANCING_TERMS) and review_financing:
        reasons.append("financing_sensitive")
    if _contains_any(latest_inbound, COMPLEX_TERMS):
        reasons.append("complex_question")
    if unanswered >= unanswered_cap:
        reasons.append("too_many_unanswered")
    if not bool(sequence.get("enabled", True)):
        reasons.append("sequence_disabled")
    if sequence.get("force_manual"):
        reasons.append("manual_takeover")
    if sequence.get("require_review"):
        reasons.append("lead_requires_review")
    if draft.channel == "text" and not lead.phone:
        reasons.append("provider_not_ready")
    if draft.channel == "text" and mode == "safe_auto_send" and not provider_ready:
        reasons.append("provider_not_ready")
    if draft.template and draft.template not in SAFE_AUTOMATION_KINDS:
        reasons.append("unsupported_strategy")
    for keyword in prefs.get("restricted_keywords", []):
        if keyword and keyword.lower() in (draft.body or "").lower():
            reasons.append("restricted_keyword")
            break
    if bool(prefs.get("require_approval_for_all_auto_send", False)):
        reasons.append("team_policy_review")
    allowed_types = {str(item) for item in prefs.get("allowed_auto_send_message_types", [])}
    if draft.template and allowed_types and draft.template not in allowed_types:
        reasons.append("unsupported_strategy")
    if draft.template and draft.template.lower() in always_review_templates:
        reasons.append("template_requires_review")

    if "opt_out_detected" in reasons:
        decision = "blocked"
        explanation = "Lead opted out. Stop automation immediately."
    elif "too_many_unanswered" in reasons:
        decision = "paused"
        explanation = "Too many unanswered outbound messages. Back off before sending again."
    elif reasons:
        decision = "review_required"
        explanation = "This touchpoint needs agent review before it sends."
    elif mode == "manual_only":
        decision = "manual_only"
        explanation = "Manual mode keeps this as a suggestion only."
    elif mode == "review_before_send":
        decision = "review_required"
        explanation = "Review-before-send mode queued this for approval."
    elif mode == "safe_auto_send" and bool(prefs.get("safe_auto_send_enabled", False)):
        decision = "auto_send"
        explanation = "Low-risk touchpoint is eligible for safe auto-send."
    else:
        decision = "review_required"
        explanation = "Prepared for review."

    return {
        "decision": decision,
        "reasons": reasons,
        "explanation": explanation,
        "mode": mode,
        "unanswered_outbound_count": unanswered,
        "strategy": infer_sequence_strategy(sequence, draft),
    }


def build_review_queue(db: Session, *, team_id: int | None = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for lead in get_all_leads(db, team_id=team_id):
        sequence = dict(lead.follow_up_sequence or {})
        for draft in reversed(list(lead.followup_drafts or [])):
            metadata = dict(draft.get("metadata") or {})
            if metadata.get("approval_state") != "review_required":
                continue
            items.append(
                {
                    "lead_id": lead.id,
                    "lead_name": lead.lead_name,
                    "draft_id": str(draft.get("id")),
                    "channel": str(draft.get("channel") or "email"),
                    "body_preview": str(draft.get("body") or "")[:180],
                    "created_at": metadata.get("created_at"),
                    "sequence_step": sequence.get("current_step"),
                    "template": sequence.get("template"),
                    "review_reason": str(metadata.get("review_reason") or "Review required"),
                    "safety_decision": str(metadata.get("safety_decision") or "review_required"),
                    "action_path": f"/leads/{lead.id}",
                }
            )
    items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return items


def _clear_review_state(sequence: dict[str, Any]) -> None:
    sequence["review_required"] = False
    sequence["review_reason"] = None
    sequence["blocked_reason"] = None


def _resolve_next_sequence_step(db: Session, sequence: dict[str, Any], now: datetime) -> tuple[bool, int, str | None, str | None]:
    current_index = int(sequence.get("current_step_index", 0))
    template_id = sequence.get("template_id")
    template = get_sequence_template(db, str(template_id)) if template_id else None
    stages = list(template.stages or []) if template is not None else []
    next_index = current_index + 1
    if next_index >= len(stages):
        touchpoints = list(sequence.get("touchpoints") or [])
        if next_index >= len(touchpoints):
            return True, current_index, None, None
        next_label = str(touchpoints[next_index] or "").strip() or None
        return False, next_index, next_label, now.isoformat()

    next_stage = stages[next_index]
    delay_hours = int(next_stage.get("delay_hours", 0) or 0)
    next_label = str(next_stage.get("label") or sequence.get("current_step") or "").strip() or None
    return False, next_index, next_label, (now + timedelta(hours=delay_hours)).isoformat()


def update_lead_automation_state(
    db: Session,
    *,
    lead_id: int,
    team_id: int | None = None,
    enabled: bool | None = None,
    force_manual: bool | None = None,
    require_review: bool | None = None,
    pause_reason: str | None = None,
    automation_mode: str | None = None,
    sequence_template_id: str | None = None,
) -> Lead:
    lead = get_lead_by_id(db, lead_id, team_id=team_id)
    if lead is None:
        raise ValueError("Lead not found")
    sequence = dict(lead.follow_up_sequence or {})
    if sequence_template_id is not None:
        template = get_sequence_template(db, sequence_template_id)
        if template is None:
            raise ValueError("Sequence template not found")
        replacement = build_sequence_state(template)
        replacement["enabled"] = bool(sequence.get("enabled", True))
        replacement["force_manual"] = bool(sequence.get("force_manual", False))
        replacement["require_review"] = bool(sequence.get("require_review", False))
        replacement["mode_override"] = sequence.get("mode_override")
        replacement["metrics"] = {
            "attempted": 0,
            "sent": 0,
            "delivery_failures": 0,
            "reply_detected": False,
            "last_outcome_summary": f"Sequence reassigned to {template.name}.",
        }
        sequence = replacement
    if enabled is not None:
        sequence["enabled"] = enabled
        sequence["status"] = "active" if enabled else "paused"
    if force_manual is not None:
        sequence["force_manual"] = force_manual
    if require_review is not None:
        sequence["require_review"] = require_review
    if pause_reason is not None:
        sequence["pause_reason"] = pause_reason
        if pause_reason:
            sequence["status"] = "paused"
    if automation_mode is not None:
        sequence["mode_override"] = None if automation_mode == "default" else automation_mode
        sequence["mode"] = None
    lead.follow_up_sequence = sequence
    persist_after_automation_update(db, lead)
    team = get_team(db, lead.team_id)
    append_audit_log(
        db,
        team_id=team.id,
        lead_id=lead.id,
        assigned_agent_id=lead.assigned_agent_id,
        event_type="automation_state_updated",
        summary=f"Automation state updated for {lead.lead_name}.",
        payload={"enabled": enabled, "force_manual": force_manual, "require_review": require_review, "automation_mode": automation_mode},
    )
    return lead


def resolve_review_queue_item(
    db: Session,
    *,
    lead_id: int,
    draft_id: str,
    action: str,
    provider: str | None = None,
    team_id: int | None = None,
) -> dict[str, Any]:
    lead = get_lead_by_id(db, lead_id, team_id=team_id)
    if lead is None:
        raise ValueError("Lead not found")
    sequence = dict(lead.follow_up_sequence or {})
    drafts = list(lead.followup_drafts or [])
    target: dict[str, Any] | None = None
    for draft in drafts:
        if str(draft.get("id")) == draft_id:
            target = draft
            break
    if target is None:
        raise ValueError("Draft not found")

    metadata = dict(target.get("metadata") or {})
    metrics = dict(sequence.get("metrics") or {})
    now = _now()
    if action == "discard":
        metadata["approval_state"] = "discarded"
        target["status"] = "draft"
        sequence["status"] = "active"
        sequence["execution_status"] = "discarded"
        _clear_review_state(sequence)
        sequence["pause_reason"] = None
        metrics["last_outcome_summary"] = "Queued automation draft discarded by agent."
    elif action == "mark_manual":
        metadata["approval_state"] = "manual_only"
        sequence["force_manual"] = True
        sequence["status"] = "active"
        sequence["execution_status"] = "manual_only"
        _clear_review_state(sequence)
        sequence["pause_reason"] = None
        metrics["last_outcome_summary"] = "Lead moved to manual handling from the review queue."
    elif action == "pause_automation":
        metadata["approval_state"] = "paused"
        sequence["status"] = "paused"
        sequence["pause_reason"] = "Paused from review queue"
        sequence["execution_status"] = "paused"
        _clear_review_state(sequence)
        metrics["last_outcome_summary"] = "Lead automation paused from the review queue."
    elif action == "approve_send":
        channel = str(target.get("channel") or "email")
        body = str(target.get("body") or "")
        if channel == "text" and not lead.phone:
            raise ValueError("Lead does not have a phone number for SMS delivery.")
        if lead.team_id:
            track_usage_and_enforce_limit(db, lead.team_id, METRIC_AUTO_MESSAGES)
        if channel == "text" and lead.phone:
            sync_sms_timeline(db, lead_id=lead.id, direction="outbound", to_phone=lead.phone, body=body, provider=provider, metadata={"automation": True, "approved_by_agent": True, "draft_id": draft_id}, team_id=lead.team_id)
        else:
            create_lead_interaction(
                db,
                {
                    "lead_id": lead.id,
                    "interaction_type": "email" if channel == "email" else "note",
                    "direction": "outbound",
                    "channel": "email" if channel == "email" else "text",
                    "content": body,
                    "interaction_metadata": {"draft_id": draft_id, "automation": True, "approved_by_agent": True},
                },
            )
        target["status"] = "sent"
        metadata["approval_state"] = "approved_and_sent"
        lead.last_contacted_at = now
        metrics["sent"] = int(metrics.get("sent", 0)) + 1
        metrics["last_outcome_summary"] = "Agent approved and sent queued automation draft."
        sequence["status"] = "active"
        sequence["execution_status"] = "sent"
        sequence["last_executed_at"] = now.isoformat()
        _clear_review_state(sequence)
        sequence["pause_reason"] = None
        completed, next_index, next_label, next_scheduled_for = _resolve_next_sequence_step(db, sequence, now)
        if not completed:
            sequence["current_step_index"] = next_index
            sequence["current_step"] = next_label
            sequence["scheduled_for"] = next_scheduled_for
            lead.next_follow_up_at = _parse_iso(next_scheduled_for)
        else:
            sequence["status"] = "completed"
            sequence["execution_status"] = "completed"
            sequence["scheduled_for"] = None
            lead.next_follow_up_at = None
    else:
        raise ValueError("Unsupported review action")

    sequence["metrics"] = metrics
    metadata["review_resolved_at"] = now.isoformat()
    target["metadata"] = metadata
    lead.followup_drafts = drafts
    lead.follow_up_sequence = sequence
    team = get_team(db, lead.team_id)
    resolve_approval_queue_item(
        db,
        lead_id,
        draft_id,
        action="approve" if action == "approve_send" else "reject" if action == "discard" else "manual" if action == "mark_manual" else "pause",
        resolver_name="Broker",
    )
    append_automation_event(
        event_type="review-queue-action",
        title="Automation review item updated",
        summary=f"{action.replace('_', ' ').title()} for {lead.lead_name}.",
        related_entity_type="lead",
        related_entity_id=lead.id,
        action_path=f"/leads/{lead.id}",
        metadata={"draft_id": draft_id, "action": action},
    )
    append_audit_log(
        db,
        team_id=team.id,
        lead_id=lead.id,
        assigned_agent_id=lead.assigned_agent_id,
        event_type="approval_decision",
        decision=action,
        summary=f"Review queue action {action} for {lead.lead_name}.",
        payload={"draft_id": draft_id},
    )
    snapshot = persist_after_automation_update(db, lead)
    return {"lead": lead, "snapshot": snapshot, "draft": target}


def persist_after_automation_update(db: Session, lead: Lead) -> LeadConversionSnapshot:
    interactions = get_interactions_for_lead(db, lead.id)
    from app.services.lead_conversion import build_conversion_snapshot  # local import to avoid cycle

    snapshot = build_conversion_snapshot(lead, interactions)
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    return snapshot


def append_automation_audit(
    *,
    lead: Lead,
    sequence: dict[str, Any],
    decision: dict[str, Any],
    draft: GeneratedMessageResponse,
    summary: str,
) -> None:
    append_automation_event(
        event_type="lead-sequence-decision",
        title="Lead automation evaluated",
        summary=summary,
        related_entity_type="lead",
        related_entity_id=lead.id,
        action_path=f"/leads/{lead.id}",
        metadata={
            "sequence_step": sequence.get("current_step"),
            "draft_id": draft.id,
            "decision": decision["decision"],
            "reasons": decision["reasons"],
            "mode": decision["mode"],
            "strategy": decision["strategy"],
        },
    )
