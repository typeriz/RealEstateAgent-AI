from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db import create_task, delete_task, get_all_tasks, get_task_by_id, update_task
from app.db.notification_state import dismiss_notification, mark_notification_read
from app.db.recommendation_state import update_recommendation_state
from app.models.lead import Lead
from app.schemas.tasks import TaskBatchUpdateRequest, TaskCreateRequest, TaskResponse, TaskUpdateRequest
from app.services.deal_timeline import invalidate_deal_timeline_cache_for_related_entity
from app.services.task_automation import ensure_lead_sla_tasks, spawn_recurring_successor


router = APIRouter(prefix="/tasks", tags=["tasks"])


def _serialize_task(task) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        title=task.title,
        due_date=task.due_date,
        priority=task.priority,
        status=task.status,
        review_state=task.review_state,
        recurring_rule=task.recurring_rule,
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        origin_type=task.origin_type,
        origin_id=task.origin_id,
        origin_title=task.origin_title,
        origin_action_path=task.origin_action_path,
        notes=task.notes,
        created_at=task.created_at.isoformat() if task.created_at else datetime.now(timezone.utc).isoformat(),
        updated_at=task.updated_at.isoformat() if task.updated_at else None,
    )


def _due_aware(task) -> datetime | None:
    due = getattr(task, "due_date", None)
    if due is None:
        return None
    return due if due.tzinfo else due.replace(tzinfo=timezone.utc)


def _sync_task_origin_state(task, *, reopen: bool = False) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    if task.origin_type == "recommendation" and task.origin_id:
        due = _due_aware(task)
        is_overdue = bool(due and due <= datetime.now(timezone.utc))
        if task.status == "completed":
            update_recommendation_state(
                task.origin_id,
                {
                    "status": "done",
                    "title": task.origin_title,
                    "reason": task.notes,
                    "related_entity_type": "deal" if task.related_entity_type == "pipeline" else task.related_entity_type,
                    "related_entity_id": str(task.related_entity_id) if task.related_entity_id is not None else None,
                    "action_path": task.origin_action_path,
                    "resolved_task_id": str(task.id),
                    "resolved_task_title": task.title,
                    "resolution_path": "/tasks",
                    "last_action": "done",
                    "updated_at": now_iso,
                },
            )
        elif reopen or is_overdue:
            update_recommendation_state(
                task.origin_id,
                {
                    "status": "open",
                    "title": task.origin_title,
                    "reason": task.notes,
                    "related_entity_type": "deal" if task.related_entity_type == "pipeline" else task.related_entity_type,
                    "related_entity_id": str(task.related_entity_id) if task.related_entity_id is not None else None,
                    "action_path": task.origin_action_path,
                    "resolved_task_id": None,
                    "resolved_task_title": None,
                    "resolution_path": None,
                    "last_action": "open",
                    "updated_at": now_iso,
                },
            )
    if task.origin_type == "notification" and task.origin_id:
        if task.status == "completed":
            mark_notification_read(task.origin_id, True)
            dismiss_notification(task.origin_id, True)
        elif reopen:
            mark_notification_read(task.origin_id, False)
            dismiss_notification(task.origin_id, False)


@router.get("/", response_model=list[TaskResponse])
def list_tasks(
    due_today: bool = Query(default=False),
    status: str | None = Query(default=None),
    related_entity_type: str | None = Query(default=None),
    related_entity_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    leads = db.query(Lead).filter(Lead.team_id == current_user.team_id).order_by(Lead.created_at.desc()).all()
    task_owner_filter = current_user.id if current_user.role == "agent" else None
    tasks = get_all_tasks(db, team_id=current_user.team_id, owner_user_id=task_owner_filter)
    ensure_lead_sla_tasks(db=db, leads=leads, tasks=tasks)
    tasks = get_all_tasks(db, team_id=current_user.team_id, owner_user_id=task_owner_filter)
    now = datetime.now()
    filtered = []
    for task in tasks:
        if task.status != "completed":
            _sync_task_origin_state(task, reopen=False)
        if due_today and task.due_date.date() != now.date():
            continue
        if status and task.status != status:
            continue
        if related_entity_type and task.related_entity_type != related_entity_type:
            continue
        if related_entity_id is not None and task.related_entity_id != related_entity_id:
            continue
        filtered.append(task)
    return [_serialize_task(task) for task in filtered]


@router.post("/", response_model=TaskResponse)
def create_task_route(request: TaskCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    payload = request.model_dump()
    payload["team_id"] = current_user.team_id
    payload["owner_user_id"] = payload.get("owner_user_id") or current_user.id
    task = create_task(db, payload)
    invalidate_deal_timeline_cache_for_related_entity(
        db,
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        team_id=current_user.team_id,
    )
    return _serialize_task(task)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task_route(task_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    task = get_task_by_id(db, task_id, team_id=current_user.team_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if current_user.role == "agent" and task.owner_user_id not in {None, current_user.id}:
        raise HTTPException(status_code=403, detail="Task not found")
    if task.status != "completed":
        _sync_task_origin_state(task, reopen=False)
    return _serialize_task(task)


@router.put("/{task_id}", response_model=TaskResponse)
def update_task_route(task_id: int, request: TaskUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    existing_task = get_task_by_id(db, task_id, team_id=current_user.team_id)
    if existing_task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if current_user.role == "agent" and existing_task.owner_user_id not in {None, current_user.id}:
        raise HTTPException(status_code=403, detail="Task not found")
    previous_status = existing_task.status

    task = update_task(db, task_id, request.model_dump(exclude_none=True))
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    _sync_task_origin_state(task, reopen=previous_status == "completed" and task.status != "completed")
    if previous_status != "completed" and task.status == "completed":
        spawn_recurring_successor(db=db, task=task)
    invalidate_deal_timeline_cache_for_related_entity(
        db,
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        team_id=current_user.team_id,
    )
    return _serialize_task(task)


@router.post("/batch-update", response_model=list[TaskResponse])
def batch_update_tasks_route(request: TaskBatchUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    updated = []
    for task_id in request.task_ids:
        existing = get_task_by_id(db, task_id, team_id=current_user.team_id)
        if existing is None:
            continue
        if current_user.role == "agent" and existing.owner_user_id not in {None, current_user.id}:
            continue
        previous_status = existing.status
        update_data: dict[str, object] = {}
        if request.status is not None:
            update_data["status"] = request.status
        if request.review_state is not None:
            update_data["review_state"] = request.review_state
        if request.snooze_hours is not None:
            due = _due_aware(existing) or datetime.now(timezone.utc)
            update_data["due_date"] = due + timedelta(hours=request.snooze_hours)
            if request.review_state is None:
                update_data["review_state"] = "waiting"
        task = update_task(db, task_id, update_data)
        if task is None:
            continue
        _sync_task_origin_state(task, reopen=previous_status == "completed" and task.status != "completed")
        if previous_status != "completed" and task.status == "completed":
            spawn_recurring_successor(db=db, task=task)
        invalidate_deal_timeline_cache_for_related_entity(
            db,
            related_entity_type=task.related_entity_type,
            related_entity_id=task.related_entity_id,
            team_id=current_user.team_id,
        )
        updated.append(_serialize_task(task))
    return updated


@router.delete("/{task_id}")
def delete_task_route(task_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    task = get_task_by_id(db, task_id, team_id=current_user.team_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if current_user.role == "agent" and task.owner_user_id not in {None, current_user.id}:
        raise HTTPException(status_code=403, detail="Task not found")
    related_entity_type = task.related_entity_type
    related_entity_id = task.related_entity_id
    if not delete_task(db, task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    invalidate_deal_timeline_cache_for_related_entity(
        db,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        team_id=current_user.team_id,
    )
    return {"ok": True}
