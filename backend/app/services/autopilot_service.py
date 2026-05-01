import logging
from datetime import datetime, timedelta, timezone
from typing import Any, List
from sqlalchemy.orm import Session
from collections import defaultdict

from app.models.lead import Lead
from app.models.task import Task
from app.models.pipeline import PipelineItem
from app.db.models import User
from app.db.lead_interactions_dao import get_interactions_for_lead
from app.schemas.assistant_intelligence import (
    OperationalPriority, 
    DailyIntelligenceBrief, 
    PriorityGroup,
    AutopilotSettings
)
from app.services.proactive_assistant import _parse_datetime
from app.services.assistant_learning import apply_learning_to_priority
from app.services.lead_conversion import build_conversion_snapshot
from app.services.policy_lab import get_active_policy_runtime, score_priority_with_policy
from app.services.transaction_coordinator import compute_transaction_coordinator_snapshot

logger = logging.getLogger(__name__)

from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_attachment import AssistantAttachment


_URGENCY_PRIORITY_SCORES = {
    "critical": 96.0,
    "high": 84.0,
    "medium": 68.0,
    "low": 52.0,
}


def _apply_policy_to_priority(priority: OperationalPriority, *, runtime) -> OperationalPriority:
    adjusted_score = score_priority_with_policy(
        base_score=priority.priority_score or _URGENCY_PRIORITY_SCORES.get(priority.urgency, 52.0),
        priority_kind=priority.type,
        supporting_signals=priority.supporting_signals,
        runtime=runtime,
    )
    return priority.model_copy(update={"priority_score": adjusted_score})

def compute_operational_priorities(db: Session, user_id: int | None = None) -> List[OperationalPriority]:
    """
    Scans entire workspace for operational signals and returns prioritized actions.
    """
    now = datetime.now(timezone.utc)
    team_id = None
    if user_id is not None:
        actor = db.query(User).filter(User.id == user_id).first()
        team_id = actor.team_id if actor is not None else None
    runtime_policy = get_active_policy_runtime(db, team_id)
    priorities = []

    # 1. SCAN LEADS
    leads_query = db.query(Lead)
    if team_id is not None:
        leads_query = leads_query.filter(Lead.team_id == team_id)
    leads = leads_query.all()
    for lead in leads:
        interactions = get_interactions_for_lead(db, lead.id)
        snapshot = build_conversion_snapshot(lead, interactions)

        try:
            tc_snapshot = compute_transaction_coordinator_snapshot(db, lead_id=lead.id, team_id=team_id)
        except Exception:
            tc_snapshot = None
        if tc_snapshot is not None and tc_snapshot.active:
            if any(signal == "tc_purchase_agreement" for signal in [risk.signal for risk in tc_snapshot.risks]):
                pass
            if tc_snapshot.health.status in {"red", "yellow"}:
                top_reason = tc_snapshot.health.reasons[0] if tc_snapshot.health.reasons else tc_snapshot.health.summary
                top_action = tc_snapshot.next_actions[0] if tc_snapshot.next_actions else None
                support = [risk.signal for risk in tc_snapshot.risks[:4]]
                if any(
                    concept.concept == "purchase_agreement" and concept.status == "not_found"
                    for concept in tc_snapshot.document_coverage.concepts
                ):
                    support.append("tc_missing_purchase_agreement")
                priorities.append(OperationalPriority(
                    id=f"tc-{lead.id}",
                    type="deal",
                    title=f"Transaction Coordinator: {lead.lead_name}",
                    description=top_reason,
                    urgency="critical" if tc_snapshot.health.status == "red" else "high",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    recommended_action=top_action.title if top_action else "Review transaction",
                    action_prompt=top_action.suggested_prompt if top_action else f"Review the transaction coordinator snapshot for {lead.lead_name}.",
                    tool_name="getTransactionCoordinatorSnapshot",
                    tool_arguments={"lead_id": lead.id},
                    confidence_score=0.92,
                    supporting_signals=support,
                ))

        # Hot lead not replied to
        if snapshot.reply_needed and snapshot.score_category == "hot":
            latest_inbound = next((item for item in reversed(snapshot.conversation_messages) if item["direction"] == "inbound"), None)
            if latest_inbound:
                created_at = _parse_datetime(latest_inbound.get("created_at"))
                if created_at and (now - created_at) > timedelta(hours=2):
                    priorities.append(OperationalPriority(
                        id=f"hot-lead-reply-{lead.id}",
                        type="reply",
                        title=f"Hot Lead: {lead.lead_name} needs a reply",
                        description=f"{lead.lead_name} messaged {int((now - created_at).total_seconds() // 3600)}h ago. Speed-to-lead is critical.",
                        urgency="critical",
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                        recommended_action="Draft Reply",
                        action_prompt=f"Draft a quick, helpful reply to {lead.lead_name}.",
                        tool_name="sendLeadMessage",
                        tool_arguments={
                            "lead_reference": str(lead.id),
                            "body": "Hi, I saw your message and wanted to get back to you right away...",
                            "channel": latest_inbound.get("channel", "sms")
                        },
                        confidence_score=0.95,
                        supporting_signals=["hot_lead", "reply_needed", "stale_since_2h"]
                    ))

        # High intent but no appointment
        if snapshot.appointment_intent.get("ready"):
            priorities.append(OperationalPriority(
                id=f"high-intent-no-appt-{lead.id}",
                type="appointment",
                title=f"Schedule appointment with {lead.lead_name}",
                description=f"{lead.lead_name} is showing high intent signals but no appointment is scheduled.",
                urgency="high",
                related_entity_type="lead",
                related_entity_id=lead.id,
                recommended_action="Propose Times",
                tool_name="proposeAppointmentSlots",
                tool_arguments={
                    "lead_reference": str(lead.id),
                    "appointment_type": "showing"
                },
                confidence_score=0.90,
                supporting_signals=["high_intent_detected", "no_upcoming_appointment"]
            ))

        # Lead going cold (Active leads with no activity > 48h)
        if lead.status in ["qualified", "touring"]:
            last_activity = lead.updated_at or lead.created_at
            if last_activity and (now - last_activity.replace(tzinfo=timezone.utc)) > timedelta(hours=48):
                priorities.append(OperationalPriority(
                    id=f"lead-going-cold-{lead.id}",
                    type="crm",
                    title=f"{lead.lead_name} is going cold",
                    description="No activity logged for this active lead in over 48 hours. Send a check-in.",
                    urgency="medium",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    recommended_action="Send Check-in",
                    tool_name="sendLeadMessage",
                    tool_arguments={
                        "lead_reference": str(lead.id),
                        "body": f"Hi {lead.first_name or lead.lead_name}, just checking in to see if you have any updates on your search!",
                        "channel": "sms"
                    },
                    confidence_score=0.85,
                    supporting_signals=["no_activity_48h", "active_stage"]
                ))
                
    # 2. SCAN APPOINTMENTS (Unconfirmed)
    appointments_query = db.query(AssistantCalendarEvent).filter(
        AssistantCalendarEvent.starts_at > now,
        AssistantCalendarEvent.starts_at < now + timedelta(hours=24),
        AssistantCalendarEvent.status != "confirmed"
    )
    if team_id is not None:
        appointments_query = appointments_query.filter(AssistantCalendarEvent.team_id == team_id)
    appointments = appointments_query.all()
    for appt in appointments:
        priorities.append(OperationalPriority(
            id=f"unconfirmed-appt-{appt.id}",
            type="appointment",
            title=f"Confirm showing: {appt.title}",
            description=f"Showing is scheduled in {int((appt.starts_at.replace(tzinfo=timezone.utc) - now).total_seconds() // 3600)}h but not confirmed yet.",
            urgency="high",
            related_entity_type="calendar",
            related_entity_id=appt.id,
            recommended_action="Send Confirmation",
            tool_name="sendLeadMessage",
            tool_arguments={
                "lead_reference": str(appt.lead_id) if hasattr(appt, 'lead_id') else None,
                "body": f"Hi, just confirming our showing for {appt.title} at {appt.starts_at.strftime('%I:%M %p')} works for you!",
                "channel": "sms"
            },
            confidence_score=0.98,
            supporting_signals=["upcoming_event", "unconfirmed_status"]
        ))

    # 3. SCAN TASKS (Overdue)
    tasks_query = db.query(Task).filter(Task.status != "completed")
    if team_id is not None:
        tasks_query = tasks_query.filter(Task.team_id == team_id)
    tasks = tasks_query.all()
    for task in tasks:
        due = task.due_date if task.due_date.tzinfo else task.due_date.replace(tzinfo=timezone.utc)
        if due < now:
            priorities.append(OperationalPriority(
                id=f"overdue-task-{task.id}",
                type="task",
                title=f"Task Overdue: {task.title}",
                description=f"This task was due {int((now - due).total_seconds() // 3600)}h ago.",
                urgency="critical" if task.priority == "high" else "high",
                related_entity_type=task.related_entity_type,
                related_entity_id=task.related_entity_id,
                recommended_action="Complete or Reschedule",
                tool_name="updateTask",
                tool_arguments={"task_id": task.id, "due_date": (now + timedelta(days=1)).isoformat()},
                confidence_score=0.98,
                supporting_signals=["overdue"]
            ))

    # 4. SCAN PIPELINE (Stalled)
    pipeline_query = db.query(PipelineItem)
    if team_id is not None:
        pipeline_query = pipeline_query.filter(PipelineItem.team_id == team_id)
    pipeline_items = pipeline_query.all()
    for item in pipeline_items:
        last_updated = item.updated_at or item.created_at
        if last_updated and (now - last_updated.replace(tzinfo=timezone.utc)) > timedelta(days=5):
            priorities.append(OperationalPriority(
                id=f"stalled-deal-{item.id}",
                type="pipeline",
                title=f"Deal stalled: {item.title}",
                description="No updates on this deal in over 5 days. Review and add a next action.",
                urgency="medium",
                related_entity_type="pipeline",
                related_entity_id=item.id,
                recommended_action="Open Pipeline",
                tool_name="navigateToRoute",
                tool_arguments={"route": "/pipeline"},
                confidence_score=0.80,
                supporting_signals=["no_update_5d", f"stage_{item.stage}"]
            ))

    # 5. SCAN DOCUMENTS
    recent_docs = db.query(AssistantAttachment).filter(
        AssistantAttachment.created_at > now - timedelta(hours=24),
        AssistantAttachment.file_kind == "pdf"
    ).all()
    for doc in recent_docs:
        # Check if a task exists for this doc (Simplified check)
        priorities.append(OperationalPriority(
            id=f"unreviewed-doc-{doc.id}",
            type="doc",
            title=f"Review document: {doc.original_filename}",
            description="New PDF uploaded recently. Summarize and extract obligations.",
            urgency="medium",
            related_entity_type="document",
            related_entity_id=doc.id,
            recommended_action="Review PDF",
            tool_name="createTask",
            tool_arguments={
                "title": f"Review {doc.original_filename}",
                "related_entity_type": "document",
                "related_entity_id": doc.id,
                "due_date": (now + timedelta(hours=4)).isoformat()
            },
            confidence_score=0.88,
            supporting_signals=["new_pdf_upload"]
        ))

    adjusted = [
        apply_learning_to_priority(
            db,
            _apply_policy_to_priority(item, runtime=runtime_policy),
            team_id=team_id,
            user_id=user_id,
        )
        for item in priorities
    ]
    urgency_map = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    adjusted.sort(
        key=lambda item: (
            -(item.priority_score or _URGENCY_PRIORITY_SCORES.get(item.urgency, 52.0)),
            -float(item.confidence_score or 0.0),
            -urgency_map.get(item.urgency, 0),
            item.title.lower(),
        )
    )
    return adjusted

def build_daily_intelligence_brief(db: Session, user_id: int | None = None) -> DailyIntelligenceBrief:
    """
    Groups priorities and generates a concise summary.
    """
    priorities = compute_operational_priorities(db, user_id)
    now = datetime.now(timezone.utc)
    
    # Ranking
    urgency_map = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    priorities.sort(
        key=lambda p: (
            -(p.priority_score or _URGENCY_PRIORITY_SCORES.get(p.urgency, 52.0)),
            -urgency_map.get(p.urgency, 0),
            -float(p.confidence_score or 0.0),
            p.title.lower(),
        )
    )
    
    # Grouping
    groups = defaultdict(list)
    for p in priorities:
        if p.urgency == "critical":
            groups["Urgent Action Required"].append(p)
        elif p.type == "reply":
            groups["Leads Needing Replies"].append(p)
        elif p.type == "appointment":
            groups["Appointment Opportunities"].append(p)
        else:
            groups["Daily Business Operations"].append(p)
            
    priority_groups = [PriorityGroup(type=name, items=items) for name, items in groups.items()]
    
    # Summary generation
    reply_count = len([p for p in priorities if p.type == "reply"])
    overdue_count = len([p for p in priorities if p.type == "task"])
    appt_count = len([p for p in priorities if p.type == "appointment"])
    risk_count = len([p for p in priorities if p.type == "deal"])
    doc_count = len([p for p in priorities if p.type == "doc"])
    
    summary_parts = []
    if reply_count: summary_parts.append(f"{reply_count} hot lead{'s' if reply_count != 1 else ''} need replies")
    if overdue_count: summary_parts.append(f"{overdue_count} task{'s' if overdue_count != 1 else ''} overdue")
    if appt_count: summary_parts.append(f"{appt_count} showing{'s' if appt_count != 1 else ''} need confirmation")
    
    summary = "Here's what matters right now: " + (", ".join(summary_parts) if summary_parts else "You're all caught up!")
    
    return DailyIntelligenceBrief(
        summary=summary,
        hot_leads_count=reply_count,
        overdue_tasks_count=overdue_count,
        upcoming_events_count=appt_count, # Using appt_count as upcoming events for now
        deals_at_risk_count=risk_count,
        pending_documents_count=doc_count,
        priority_items=priorities[:8], # Top 8
        priority_groups=priority_groups,
        generated_at=now.isoformat()
    )

def evaluate_autopilot_triggers(db: Session, event_type: str, payload: dict):
    """
    Triggered logic for background recomputation.
    """
    logger.info(f"Autopilot evaluating trigger: {event_type} - {payload}")
    # In a real system, this would push a WebSocket notification or re-index signals
    pass
