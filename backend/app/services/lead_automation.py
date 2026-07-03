from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.automation_log import append_automation_event
from app.db.lead_interactions_dao import get_interactions_for_lead
from app.db.leads_dao import get_all_leads
from app.models.lead import Lead
from app.schemas.generated_messages import GeneratedMessageResponse
from app.services.billing import METRIC_AUTO_MESSAGES, track_usage_and_enforce_limit
from app.services.lead_conversion import build_conversion_snapshot, generate_conversion_draft, persist_conversion_snapshot
from app.services.lead_autosend import append_automation_audit, evaluate_auto_send_guardrails
from app.services.policy_lab import get_active_policy_runtime
from app.services.lead_sequences import get_sequence_template
from app.services.sms_integrations import sync_sms_timeline
from app.services.team_control import append_audit_log, get_team, resolve_automation_preferences_for_lead, upsert_approval_queue_item


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _sequence_draft_kind(lead: Lead, sequence: dict[str, Any], snapshot) -> str:
    step_label = str(sequence.get("current_step", "")).lower()
    if "appointment" in step_label or snapshot.appointment_intent.get("ready"):
        return "appointment_booking"
    if "nurture" in step_label or lead.status in {"nurturing", "lost"}:
        return "nurture"
    if "first response" in step_label or not sequence.get("last_executed_at"):
        return "first_response"
    return "follow_up"


def run_sequence_automation(db: Session, *, limit: int = 50, team_id: int | None = None) -> dict[str, Any]:
    processed = 0
    drafts_prepared = 0
    messages_sent = 0
    review_queued = 0
    blocked = 0
    paused = 0
    completed = 0
    now = datetime.now(timezone.utc)
    for lead in get_all_leads(db, team_id=team_id)[:limit]:
        team = get_team(db, lead.team_id)
        preferences = resolve_automation_preferences_for_lead(db, lead)
        interactions = get_interactions_for_lead(db, lead.id)
        snapshot = build_conversion_snapshot(lead, interactions)
        sequence = dict(snapshot.follow_up_sequence or {})
        template_id = sequence.get("template_id")
        if not template_id:
            continue
        if not bool(sequence.get("enabled", True)):
            continue
        if sequence.get("status") in {"stopped", "completed"}:
            continue
        if sequence.get("execution_status") == "queued_for_review" and sequence.get("status") == "queued_for_review":
            continue
        scheduled_for = _parse_iso(sequence.get("scheduled_for"))
        if scheduled_for and scheduled_for > now:
            continue
        if snapshot.unread_count and sequence.get("pause_on_reply", True) and sequence.get("last_executed_at"):
            sequence["status"] = "reply_needed"
            sequence["execution_status"] = "paused_on_reply"
            lead.follow_up_sequence = sequence
            persist_conversion_snapshot(lead, build_conversion_snapshot(lead, interactions))
            db.commit()
            paused += 1
            continue

        template = get_sequence_template(db, str(template_id))
        if template is None:
            continue

        draft = generate_conversion_draft(
            lead=lead,
            snapshot=snapshot,
            channel=sequence.get("default_channel", template.default_channel),
            tone=sequence.get("default_tone", template.default_tone),
            draft_kind=_sequence_draft_kind(lead, sequence, snapshot),  # type: ignore[arg-type]
        )
        draft_payload = draft.model_dump()
        channel = str(draft_payload.get("channel") or template.default_channel)
        metrics = dict(sequence.get("metrics") or {})
        metrics["attempted"] = int(metrics.get("attempted", 0)) + 1
        decision = evaluate_auto_send_guardrails(
            lead=lead,
            snapshot=snapshot,
            sequence=sequence,
            draft=draft,
            preferences=preferences,
            runtime_policy=get_active_policy_runtime(db, lead.team_id),
        )
        sequence["mode"] = decision["mode"]
        sequence["last_guardrail_decision"] = decision["decision"]
        sequence["unanswered_outbound_count"] = decision["unanswered_outbound_count"]
        sequence["review_required"] = decision["decision"] == "review_required"
        sequence["review_reason"] = ", ".join(decision["reasons"]) if decision["reasons"] else None
        sequence["blocked_reason"] = ", ".join(decision["reasons"]) if decision["decision"] == "blocked" else None
        sequence["pause_reason"] = "too_many_unanswered" if decision["decision"] == "paused" else None

        draft_payload["metadata"] = {
            **dict(draft_payload.get("metadata") or {}),
            "automation": True,
            "template_id": template.id,
            "approval_state": "review_required" if decision["decision"] == "review_required" else "approved" if decision["decision"] == "auto_send" else "blocked" if decision["decision"] == "blocked" else "manual_only" if decision["decision"] == "manual_only" else "paused",
            "review_reason": decision["explanation"],
            "safety_decision": decision["decision"],
            "safety_reasons": decision["reasons"],
            "strategy": decision["strategy"],
            "created_at": now.isoformat(),
        }

        if decision["decision"] == "auto_send" and channel == "text" and lead.phone:
            if lead.team_id:
                try:
                    track_usage_and_enforce_limit(db, lead.team_id, METRIC_AUTO_MESSAGES)
                except HTTPException:
                    decision["decision"] = "review_required"
                    decision["explanation"] = "Auto-send usage limit reached. Broker review required."
                    decision["reasons"] = [*decision["reasons"], "usage_limit_reached"]
            if decision["decision"] == "auto_send":
                sms_payload = sync_sms_timeline(
                    db,
                    lead_id=lead.id,
                    direction="outbound",
                    to_phone=lead.phone,
                    body=draft_payload["body"],
                    provider=None,
                    metadata={"automation": True, "template_id": template.id, "draft_id": draft_payload["id"], "auto_sent": True},
                    team_id=lead.team_id,
                )
                draft_payload["status"] = "sent"
                lead.last_contacted_at = now
                lead.followup_drafts = [*list(lead.followup_drafts or []), draft_payload]
                messages_sent += 1
                metrics["sent"] = int(metrics.get("sent", 0)) + 1
                metrics["last_outcome_summary"] = f"Auto-sent {channel} touchpoint via {sms_payload.get('provider')}."
                sequence["execution_status"] = "sent"
            else:
                draft_payload["status"] = "draft"
                lead.followup_drafts = [*list(lead.followup_drafts or []), draft_payload]
                drafts_prepared += 1
                review_queued += 1
                metrics["last_outcome_summary"] = decision["explanation"]
                sequence["execution_status"] = "queued_for_review"
                sequence["status"] = "queued_for_review"
                upsert_approval_queue_item(
                    db,
                    team_id=team.id,
                    lead=lead,
                    draft_id=str(draft_payload["id"]),
                    review_reason=decision["explanation"],
                    message_preview=str(draft_payload["body"]),
                    priority="high" if snapshot.score_category == "hot" else "medium",
                )
        elif decision["decision"] == "review_required":
            draft_payload["status"] = "draft"
            lead.followup_drafts = [*list(lead.followup_drafts or []), draft_payload]
            drafts_prepared += 1
            review_queued += 1
            metrics["last_outcome_summary"] = decision["explanation"]
            sequence["execution_status"] = "queued_for_review"
            sequence["status"] = "queued_for_review"
            upsert_approval_queue_item(
                db,
                team_id=team.id,
                lead=lead,
                draft_id=str(draft_payload["id"]),
                review_reason=decision["explanation"],
                message_preview=str(draft_payload["body"]),
                priority="high" if snapshot.score_category == "hot" else "medium",
            )
        elif decision["decision"] == "manual_only":
            draft_payload["status"] = "draft"
            lead.followup_drafts = [*list(lead.followup_drafts or []), draft_payload]
            drafts_prepared += 1
            metrics["last_outcome_summary"] = decision["explanation"]
            sequence["execution_status"] = "manual_only"
            sequence["status"] = "active"
        elif decision["decision"] == "paused":
            lead.followup_drafts = [*list(lead.followup_drafts or []), draft_payload]
            paused += 1
            metrics["last_outcome_summary"] = decision["explanation"]
            sequence["execution_status"] = "paused"
            sequence["status"] = "paused"
        else:
            lead.followup_drafts = [*list(lead.followup_drafts or []), draft_payload]
            blocked += 1
            metrics["last_outcome_summary"] = decision["explanation"]
            sequence["execution_status"] = "blocked"
            sequence["status"] = "blocked"

        append_automation_audit(
            lead=lead,
            sequence=sequence,
            decision=decision,
            draft=draft,
            summary=metrics["last_outcome_summary"],
        )
        append_audit_log(
            db,
            team_id=team.id,
            lead_id=lead.id,
            assigned_agent_id=lead.assigned_agent_id,
            event_type="automation_decision",
            decision=str(decision["decision"]),
            summary=str(metrics["last_outcome_summary"]),
            payload={
                "draft_id": draft.id,
                "sequence_step": sequence.get("current_step"),
                "mode": decision["mode"],
                "reasons": decision["reasons"],
            },
        )
        if decision["decision"] in {"review_required", "blocked", "paused"}:
            append_automation_event(
                event_type="automation-review-required" if decision["decision"] == "review_required" else "automation-blocked" if decision["decision"] == "blocked" else "automation-paused",
                title="Lead automation held",
                summary=f"{lead.lead_name}: {metrics['last_outcome_summary']}",
                related_entity_type="lead",
                related_entity_id=lead.id,
                action_path=f"/leads/{lead.id}",
                metadata={"reasons": decision["reasons"], "draft_id": draft.id, "mode": decision["mode"]},
                dedupe_key=f"lead-hold-{lead.id}-{decision['decision']}",
                dedupe_minutes=30,
            )

        stages = list(template.stages or [])
        current_index = int(sequence.get("current_step_index", 0))
        next_index = current_index + 1
        sequence["last_executed_at"] = now.isoformat()
        metrics["reply_detected"] = bool(snapshot.unread_count and sequence.get("last_executed_at"))
        if decision["decision"] in {"review_required", "manual_only", "blocked", "paused"}:
            sequence["scheduled_for"] = (now + timedelta(hours=24)).isoformat()
        elif next_index >= len(stages):
            sequence["status"] = "completed"
            sequence["execution_status"] = "completed"
            sequence["scheduled_for"] = None
            completed += 1
            metrics["last_outcome_summary"] = "Sequence completed."
        else:
            next_stage = stages[next_index]
            sequence["current_step_index"] = next_index
            sequence["current_step"] = next_stage.get("label", sequence.get("current_step"))
            sequence["scheduled_for"] = (now + timedelta(hours=int(next_stage.get("delay_hours", 0)))).isoformat()
            if decision["decision"] == "auto_send":
                sequence["status"] = "active"
                sequence["execution_status"] = "sent"

        sequence["metrics"] = metrics
        lead.follow_up_sequence = sequence
        refreshed_snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
        persist_conversion_snapshot(lead, refreshed_snapshot)
        db.commit()
        db.refresh(lead)
        processed += 1

    return {
        "processed_leads": processed,
        "drafts_prepared": drafts_prepared,
        "messages_sent": messages_sent,
        "review_queued": review_queued,
        "blocked_sequences": blocked,
        "paused_sequences": paused,
        "completed_sequences": completed,
        "auto_send_enabled": True,
    }
