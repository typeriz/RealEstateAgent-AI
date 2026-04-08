from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.lead_interactions_dao import get_interactions_for_lead
from app.db.leads_dao import get_all_leads


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _performance_status(lead, sequence: dict[str, Any], metrics: dict[str, Any], reply_detected: bool) -> str:
    if not bool(sequence.get("enabled", True)):
        return "Paused"
    if sequence.get("status") == "completed":
        return "Completed"
    if sequence.get("status") == "blocked":
        return "Blocked"
    if sequence.get("status") == "queued_for_review" or bool(sequence.get("review_required")):
        return "Awaiting review"
    if sequence.get("execution_status") == "manual_only" or bool(sequence.get("force_manual")):
        return "Manual"
    if sequence.get("status") in {"paused", "stopped"} or sequence.get("execution_status") == "paused":
        return "Paused"
    if int(metrics.get("delivery_failures", 0)) > 0:
        return "Failed"
    if reply_detected:
        return "Replied"
    if sequence.get("status") in {"reply_needed", "paused_on_reply"}:
        return "Awaiting reply"
    return "Active"


def build_lead_automation_performance(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    limit: int = 100,
    team_id: int | None = None,
) -> list[dict[str, Any]]:
    needle = (search or "").strip().lower()
    rows: list[dict[str, Any]] = []
    for lead in get_all_leads(db, team_id=team_id):
        sequence = dict(lead.follow_up_sequence or {})
        if not sequence.get("template_id") and not sequence.get("last_executed_at"):
            continue

        interactions = get_interactions_for_lead(db, lead.id)
        metrics = dict(sequence.get("metrics") or {})
        reply_detected = bool(
            metrics.get("reply_detected")
            or any((item.direction or "").lower() == "inbound" for item in interactions if item.channel == "text")
        )
        attempted = int(metrics.get("attempted", 0))
        sent = int(metrics.get("sent", 0))
        failures = int(metrics.get("delivery_failures", 0))
        current_status = _performance_status(lead, sequence, metrics, reply_detected)
        if status and current_status.lower() != status.lower():
            continue
        haystack = " ".join(filter(None, [lead.lead_name, lead.source, lead.status, sequence.get("current_step"), current_status])).lower()
        if needle and needle not in haystack:
            continue

        response_rate = round((sent / attempted) * 100, 1) if attempted else 0.0
        rows.append(
            {
                "lead_id": lead.id,
                "lead_name": lead.lead_name,
                "source": lead.source,
                "current_sequence_stage": sequence.get("current_step") or "Not started",
                "sequence_template_id": sequence.get("template_id"),
                "sequence_template_name": sequence.get("template"),
                "automation_enabled": bool(sequence.get("enabled", True)),
                "total_messages_attempted": attempted,
                "total_messages_sent": sent,
                "total_delivery_failures": failures,
                "reply_detected": reply_detected,
                "sequence_completed": sequence.get("status") == "completed",
                "sequence_paused": current_status in {"Paused", "Awaiting reply"},
                "last_automation_run_at": sequence.get("last_executed_at"),
                "next_scheduled_run_at": sequence.get("scheduled_for"),
                "last_outcome_summary": metrics.get("last_outcome_summary") or "No automation result yet.",
                "appointment_booked": lead.status == "appointment_set",
                "performance_status": current_status,
                "response_rate": response_rate,
                "reply_latency_hours": None,
                "message_count_before_reply": attempted if reply_detected else None,
                "conversion_ready": lead.status in {"qualified", "appointment_set", "touring", "offer", "active_buyer"},
                "high_engagement": lead.score_details.get("category") == "hot",
                "action_path": f"/leads/{lead.id}",
                "automation_mode": sequence.get("mode") or "review_before_send",
                "automation_mode_override": sequence.get("mode_override"),
                "review_required_count": sum(1 for draft in (lead.followup_drafts or []) if (draft.get("metadata") or {}).get("approval_state") == "review_required"),
                "blocked_reason": sequence.get("blocked_reason"),
            }
        )

    rows.sort(key=lambda item: (item["performance_status"] != "Active", item["next_scheduled_run_at"] or "", item["lead_name"]))
    return rows[:limit]
