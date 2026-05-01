from datetime import datetime, time, timedelta, timezone
import logging
from typing import Any
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc

from app.models.lead import Lead
from app.models.task import Task
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.db.models import User
from app.models.pipeline import PipelineItem
from app.schemas.assistant_intelligence import AssistantOperationalContext

logger = logging.getLogger(__name__)

def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def get_global_assistant_context(
    db: Session,
    user_id: int | None = None,
    team_id: int | None = None,
    client_local_time: str | None = None,
) -> AssistantOperationalContext:
    """
    Builds the 'System Brain' operational context, so the LLM is fully 
    aware of what is going on across the application without querying blindly.
    """
    now = datetime.now(timezone.utc)
    eod = now + timedelta(days=1)

    # 1. Base User Context
    active_user_name = None
    active_user_role = None
    if user_id:
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            active_user_name = user.full_name or user.username
            active_user_role = user.role

    # 2. Gather Task Intelligence
    task_query = db.query(Task).filter(Task.status != "completed")
    if team_id is not None:
        task_query = task_query.filter(Task.team_id == team_id)
    open_tasks = task_query.order_by(Task.due_date.asc()).all()
    
    total_tasks_overdue = 0
    urgent_tasks = []
    for t in open_tasks:
        due_date = _as_utc(t.due_date)
        if due_date and due_date <= now:
            total_tasks_overdue += 1
            if len(urgent_tasks) < 5:
                urgent_tasks.append({
                    "id": t.id,
                    "title": t.title,
                    "priority": t.priority,
                    "overdue": True,
                    "related_entity_type": t.related_entity_type,
                    "related_entity_id": t.related_entity_id
                })
        elif due_date and due_date <= eod and len(urgent_tasks) < 5:
            urgent_tasks.append({
                "id": t.id,
                "title": t.title,
                "priority": t.priority,
                "overdue": False,
                "due": "today",
                "related_entity_type": t.related_entity_type,
                "related_entity_id": t.related_entity_id
            })

    # 3. Gather Lead Intelligence (Hottest / Unread)
    lead_query = db.query(Lead)
    if team_id is not None:
        lead_query = lead_query.filter(Lead.team_id == team_id)
        
    all_leads = lead_query.all()
    total_leads_waiting = 0
    attention_leads = []
    
    for lead in all_leads:
        # Avoid crashing if the database column wasn't added yet or if null
        heat = getattr(lead, 'heat_score', 'cold') or 'cold'
        if heat in ('hot', 'warm') and lead.status not in ('closed', 'lost'):
            total_leads_waiting += 1
            if len(attention_leads) < 5:
                attention_leads.append({
                    "id": lead.id,
                    "name": lead.lead_name,
                    "heat_score": heat,
                    "stage": lead.status,
                    "address": lead.property_address
                })

    # 4. Gather Calendar Intelligence
    cal_query = db.query(AssistantCalendarEvent).filter(
        AssistantCalendarEvent.starts_at >= now - timedelta(hours=1),
        AssistantCalendarEvent.starts_at <= eod
    )
    if team_id is not None:
        cal_query = cal_query.filter(AssistantCalendarEvent.team_id == team_id)
    events_today = cal_query.order_by(AssistantCalendarEvent.starts_at.asc()).limit(5).all()
    
    calendar_today = []
    for e in events_today:
        starts_at = _as_utc(e.starts_at)
        calendar_today.append({
            "id": e.id,
            "title": e.title,
            "starts_at": starts_at.isoformat() if starts_at else None,
            "related_entity_id": e.related_entity_id,
            "related_entity_type": e.related_entity_type
        })

    # 5. Gather Deal / Pipeline State
    deal_query = db.query(PipelineItem).filter(PipelineItem.stage.in_(["pending", "offer"]))
    if team_id is not None:
        deal_query = deal_query.filter(PipelineItem.team_id == team_id)
    deals = deal_query.limit(3).all()
    active_deals = [{"id": d.id, "title": d.title, "stage": d.stage, "amount": getattr(d, 'deal_value', 0), "probability": d.probability} for d in deals]

    # Combine into operational context
    return AssistantOperationalContext(
        timestamp_utc=now.isoformat(),
        local_time_str=client_local_time or now.strftime("%A, %B %d, %Y %I:%M %p"),
        active_user_name=active_user_name,
        active_user_role=active_user_role,
        total_leads_waiting=total_leads_waiting,
        total_tasks_overdue=total_tasks_overdue,
        total_messages_unread=0,  # Hook into communications/inbox later when implemented
        events_today=len(events_today),
        urgent_tasks=urgent_tasks,
        attention_leads=attention_leads,
        calendar_today=calendar_today,
        active_deals=active_deals,
        system_insight=f"You have {total_tasks_overdue} overdue tasks and {len(events_today)} events coming up today."
    )

