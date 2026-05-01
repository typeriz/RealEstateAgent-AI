from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db.notification_state import dismiss_notification, get_notification_state, mark_notification_read
from app.models.lead import Lead
from app.models.mls_opportunity import MlsOpportunity
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.schemas.notifications import NotificationResponse
from app.services.mls_matching import evaluate_mls_watches, list_watch_history
from app.services.notifications import build_notifications


router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/", response_model=list[NotificationResponse])
def list_notifications(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    leads = db.query(Lead).filter(Lead.team_id == current_user.team_id).all()
    tasks = db.query(Task).filter(Task.team_id == current_user.team_id).all()
    pipeline_items = db.query(PipelineItem).filter(PipelineItem.team_id == current_user.team_id).all()
    mls_opportunities = db.query(MlsOpportunity).filter(MlsOpportunity.team_id == current_user.team_id).all()
    mls_watch_summaries = evaluate_mls_watches(leads=leads, db=db, tasks=tasks)
    team_lead_ids = {lead.id for lead in leads}
    mls_watch_events = []
    for event in list_watch_history():
        lead_id = event.get("lead_id")
        if lead_id is None:
            mls_watch_events.append(event)
            continue
        try:
            if int(lead_id) in team_lead_ids:
                mls_watch_events.append(event)
        except (TypeError, ValueError):
            continue
    state = get_notification_state()
    notifications = []
    for notification in build_notifications(
        leads=leads,
        tasks=tasks,
        pipeline_items=pipeline_items,
        mls_opportunities=mls_opportunities,
        mls_watch_summaries=mls_watch_summaries,
        mls_watch_events=mls_watch_events[:8],
    ):
        notification_state = state.get(notification.id, {})
        if notification_state.get("dismissed"):
            continue
        notification.read = bool(notification_state.get("read", False))
        notifications.append(notification)
    return notifications


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read_route(notification_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    notifications = list_notifications(db, current_user)
    notification = next((item for item in notifications if item.id == notification_id), None)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    mark_notification_read(notification_id, True)
    notification.read = True
    return notification


@router.post("/{notification_id}/dismiss")
def dismiss_notification_route(notification_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    notifications = list_notifications(db, current_user)
    notification = next((item for item in notifications if item.id == notification_id), None)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    dismiss_notification(notification_id, True)
    return {"ok": True}
