from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db import create_task
from app.db.automation_log import append_automation_event
from app.services.automation_governance import adjusted_sla_hours, automation_allowed_now, load_preferences, next_automation_window


SLA_RULES: dict[str, dict[str, object]] = {
    "new": {"hours": 4, "title": "Make first contact with {name}", "notes": "New lead SLA: confirm needs, timeline, and financing readiness.", "priority": "high"},
    "contacted": {"hours": 24, "title": "Follow up with {name}", "notes": "Contacted lead SLA: keep momentum and lock the next concrete step.", "priority": "medium"},
    "touring": {"hours": 12, "title": "Send showing recap to {name}", "notes": "Touring lead SLA: capture feedback and line up the next showing.", "priority": "high"},
    "offer": {"hours": 8, "title": "Check offer status for {name}", "notes": "Offer-stage SLA: verify negotiation status and financing readiness.", "priority": "high"},
    "pending": {"hours": 24, "title": "Confirm pending milestone for {name}", "notes": "Pending-stage SLA: review inspection, escrow, and financing milestones.", "priority": "medium"},
}


def ensure_lead_sla_tasks(*, db: Session, leads, tasks) -> list:
    now = datetime.now(timezone.utc)
    preferences = load_preferences()
    if not preferences.get("sla_enabled", True):
        append_automation_event(
            event_type="sla-hold",
            title="SLA automation disabled",
            summary="Lead-stage SLA task generation is currently turned off in automation rules.",
            severity="info",
            dedupe_key="sla-disabled",
            dedupe_minutes=120,
        )
        return []
    if not automation_allowed_now(now, preferences):
        append_automation_event(
            event_type="sla-hold",
            title="SLA automation held",
            summary="New SLA tasks were held because the current time is inside quiet hours or a blocked automation window.",
            severity="info",
            dedupe_key=f"sla-hold-{now.strftime('%Y%m%d%H')}",
            dedupe_minutes=60,
        )
        return []
    existing_keys = {
        (getattr(task, "origin_type", None), getattr(task, "origin_id", None))
        for task in tasks
        if getattr(task, "status", "open") != "completed"
    }
    created = []
    for lead in leads:
        rule = SLA_RULES.get(getattr(lead, "status", ""))
        if not rule:
            continue
        origin_id = f"lead-sla-{lead.id}-{lead.status}"
        if ("sla", origin_id) in existing_keys:
            continue

        due_date = _lead_due_date(lead=lead, hours=adjusted_sla_hours(getattr(lead, "status", ""), preferences), now=now)
        if due_date > now + timedelta(days=2):
            continue
        due_date = next_automation_window(due_date, preferences)

        task = create_task(
            db,
            {
                "team_id": getattr(lead, "team_id", None),
                "owner_user_id": getattr(lead, "assigned_agent_id", None),
                "title": str(rule["title"]).format(name=lead.lead_name),
                "due_date": due_date,
                "priority": rule["priority"],
                "status": "open",
                "review_state": "new",
                "recurring_rule": "sla_followup",
                "related_entity_type": "lead",
                "related_entity_id": lead.id,
                "origin_type": "sla",
                "origin_id": origin_id,
                "origin_title": f"{lead.status.title()} lead SLA",
                "origin_action_path": f"/leads/{lead.id}",
                "notes": rule["notes"],
            },
        )
        append_automation_event(
            event_type="sla-task-created",
            title=f"SLA task created for {lead.lead_name}",
            summary=f"{task.title} was generated with a due window of {adjusted_sla_hours(getattr(lead, 'status', ''), preferences)} hours.",
            severity="info",
            related_entity_type="lead",
            related_entity_id=lead.id,
            action_path=f"/leads/{lead.id}",
            dedupe_key=f"sla-task-{origin_id}",
            dedupe_minutes=720,
        )
        created.append(task)
        existing_keys.add(("sla", origin_id))
    return created


def spawn_recurring_successor(*, db: Session, task):
    rule = getattr(task, "recurring_rule", "none") or "none"
    if rule not in {"daily", "weekly", "monthly", "sla_followup"}:
        return None
    preferences = load_preferences()
    if not preferences.get("recurring_task_generation_enabled", True):
        append_automation_event(
            event_type="recommendation-held",
            title="Recurring task generation paused",
            summary=f"Recurring successor for '{task.title}' was skipped because recurring automation is disabled.",
            severity="info",
            related_entity_type=task.related_entity_type,
            related_entity_id=task.related_entity_id,
            action_path=task.origin_action_path,
            dedupe_key=f"recurring-disabled-{task.id}",
            dedupe_minutes=180,
        )
        return None
    if rule == "sla_followup" and not preferences.get("sla_enabled", True):
        return None

    due = _aware(getattr(task, "due_date", None)) or datetime.now(timezone.utc)
    next_due = next_automation_window(due + _rule_delta(rule), preferences)
    successor = create_task(
        db,
        {
            "team_id": getattr(task, "team_id", None),
            "owner_user_id": getattr(task, "owner_user_id", None),
            "title": task.title,
            "due_date": next_due,
            "priority": task.priority,
            "status": "open",
            "review_state": "new",
            "recurring_rule": rule,
            "related_entity_type": task.related_entity_type,
            "related_entity_id": task.related_entity_id,
            "origin_type": task.origin_type,
            "origin_id": task.origin_id,
            "origin_title": task.origin_title,
            "origin_action_path": task.origin_action_path,
            "notes": task.notes,
        },
    )
    append_automation_event(
        event_type="recurring-successor",
        title="Recurring task created",
        summary=f"A new {rule.replace('_', ' ')} successor was created for '{task.title}'.",
        severity="info",
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        action_path=task.origin_action_path or "/tasks",
        dedupe_key=f"recurring-{task.id}-{rule}",
        dedupe_minutes=120,
    )
    return successor


def _lead_due_date(*, lead, hours: int, now: datetime) -> datetime:
    follow_up_at = _aware(getattr(lead, "next_follow_up_at", None))
    if follow_up_at:
        return follow_up_at
    last_contacted = _aware(getattr(lead, "last_contacted_at", None))
    if last_contacted:
        return last_contacted + timedelta(hours=hours)
    created_at = _aware(getattr(lead, "created_at", None)) or now
    return created_at + timedelta(hours=hours)


def _rule_delta(rule: str) -> timedelta:
    if rule == "daily":
        return timedelta(days=1)
    if rule == "weekly":
        return timedelta(days=7)
    if rule == "monthly":
        return timedelta(days=30)
    return timedelta(days=1)


def _aware(value):
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
