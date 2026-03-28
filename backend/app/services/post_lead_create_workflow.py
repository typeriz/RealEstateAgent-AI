from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db import create_lead_interaction, create_task, get_interactions_for_lead
from app.models.lead import Lead
from app.models.task import Task
from app.schemas.leads import LeadReplyRequest
from app.services.generator import generate_lead_reply
from app.services.automation_governance import automation_allowed_now, load_preferences
from app.services.lead_conversion import build_conversion_snapshot, persist_conversion_snapshot
from app.services.lead_sequences import build_sequence_state, get_sequence_template
from app.services.mail_integrations import save_email_draft


def _existing_open_task(db: Session, *, lead_id: int, team_id: int | None) -> Task | None:
    query = db.query(Task).filter(Task.related_entity_type == "lead", Task.related_entity_id == lead_id, Task.status != "completed")
    if team_id is not None:
        query = query.filter(Task.team_id == team_id)
    return query.order_by(Task.created_at.desc()).first()


def run_post_lead_create_workflow(
    db: Session,
    *,
    lead: Lead,
    actor_context: dict[str, Any],
    ensure_sequence: bool = True,
    ensure_first_response_draft: bool = True,
) -> dict[str, Any]:
    created_task_id: int | None = None
    draft_id: str | None = None
    sequence_started = False
    summary_bits: list[str] = []
    preferences = load_preferences()
    automation_open = automation_allowed_now(datetime.now(timezone.utc), preferences)

    if _existing_open_task(db, lead_id=lead.id, team_id=lead.team_id) is None and automation_open:
        task = create_task(
            db,
            {
                "team_id": lead.team_id,
                "owner_user_id": actor_context.get("user_id"),
                "title": f"Follow up with {lead.lead_name}",
                "due_date": datetime.now(timezone.utc) + timedelta(minutes=15),
                "priority": "high" if lead.status == "new" else "medium",
                "status": "open",
                "review_state": "new",
                "recurring_rule": "none",
                "related_entity_type": "lead",
                "related_entity_id": lead.id,
                "origin_type": "lead_created_workflow",
                "origin_id": str(lead.id),
                "origin_title": "Lead create workflow",
                "origin_action_path": f"/leads/{lead.id}",
                "notes": "Auto-created after lead creation to preserve speed-to-lead follow-up.",
            },
        )
        created_task_id = task.id
        summary_bits.append("follow-up task created")
    elif not automation_open:
        summary_bits.append("follow-up task held for automation quiet hours")

    if ensure_first_response_draft and not list(lead.followup_drafts or []):
        lead_message = (lead.lead_message or "").strip()
        if len(lead_message) < 4:
            lead_message = "New lead created."
        body = generate_lead_reply(
            LeadReplyRequest(
                lead_name=lead.lead_name,
                lead_message=lead_message,
                property_address=lead.property_address or "the property",
                agent_name=lead.agent_name or actor_context.get("user_name") or "Agent",
                email=lead.email,
                source=lead.source,
                status=lead.status,
                budget=lead.budget,
                phone=lead.phone,
                preferences=lead.preferences,
                notes=lead.notes,
                next_follow_up_at=lead.next_follow_up_at,
            )
        )
        draft = save_email_draft(
            db,
            draft_id=None,
            user_id=actor_context.get("user_id"),
            to_email=lead.email,
            subject=f"Follow-up for {lead.lead_name}",
            body=body,
            tone="professional and concise",
            related_entity_type="lead",
            related_entity_id=lead.id,
        )
        lead.followup_drafts = [
            {
                "id": draft["id"],
                "type": "email",
                "subject": draft["subject"],
                "body": draft["body"],
                "tone": draft.get("tone"),
                "channel": "email",
                "template": "first_response",
                "status": "draft",
            }
        ]
        draft_id = draft["id"]
        summary_bits.append("first-response draft prepared")

    if ensure_sequence and not lead.follow_up_sequence:
        template = get_sequence_template(db, "new-lead-speed-to-lead")
        if template is not None:
            lead.follow_up_sequence = build_sequence_state(template, scheduled_for=datetime.now(timezone.utc))
            sequence_started = True
            summary_bits.append("speed-to-lead sequence started")

    if summary_bits:
        create_lead_interaction(
            db,
            {
                "lead_id": lead.id,
                "interaction_type": "note",
                "direction": "internal",
                "channel": "note",
                "content": f"Post-create workflow: {', '.join(summary_bits)}.",
                "interaction_metadata": {
                    "origin": "lead_created_workflow",
                    "task_id": created_task_id,
                    "draft_id": draft_id,
                    "sequence_started": sequence_started,
                },
            },
        )

    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    return {
        "task_id": created_task_id,
        "draft_id": draft_id,
        "sequence_started": sequence_started,
        "summary": summary_bits,
    }
