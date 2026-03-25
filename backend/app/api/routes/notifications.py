from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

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
def list_notifications(db: Session = Depends(get_db)):
    leads = db.query(Lead).all()
    tasks = db.query(Task).all()
    pipeline_items = db.query(PipelineItem).all()
    mls_opportunities = db.query(MlsOpportunity).all()
    mls_watch_summaries = evaluate_mls_watches(leads=leads)
    mls_watch_events = list_watch_history()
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
def mark_notification_read_route(notification_id: str, db: Session = Depends(get_db)):
    notifications = list_notifications(db)
    notification = next((item for item in notifications if item.id == notification_id), None)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    mark_notification_read(notification_id, True)
    notification.read = True
    return notification


@router.post("/{notification_id}/dismiss")
def dismiss_notification_route(notification_id: str, db: Session = Depends(get_db)):
    notifications = list_notifications(db)
    notification = next((item for item in notifications if item.id == notification_id), None)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    dismiss_notification(notification_id, True)
    return {"ok": True}
