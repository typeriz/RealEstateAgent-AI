from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy.orm import Session

from app.models.lead_interaction import LeadInteraction
from app.models.task import Task


DocumentFindingType = Literal["deadline", "action_item", "comparison_gap", "document_sync_deadline", "document_sync_action_item"]


class DocumentTaskPersistenceError(ValueError):
    pass


_WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class DocumentTaskOrigin:
    document_id: str
    filename: str
    finding_type: DocumentFindingType
    finding_key: str
    require_due_date: bool = False


def normalize_due_date(
    due_date: datetime | None,
    *,
    require_due_date: bool,
    default_when_missing: bool,
) -> datetime:
    if due_date is None:
        if require_due_date:
            raise DocumentTaskPersistenceError("This document finding does not have a usable due date, so no task was created.")
        if default_when_missing:
            return datetime.now(timezone.utc) + timedelta(hours=24)
        raise DocumentTaskPersistenceError("A due date is required for this task.")
    if due_date.tzinfo is None:
        return due_date.replace(tzinfo=timezone.utc)
    return due_date.astimezone(timezone.utc)


def build_document_origin_id(origin: DocumentTaskOrigin) -> str:
    canonical = "::".join(
        (
            str(origin.document_id or "").strip().lower(),
            origin.finding_type,
            _WHITESPACE_RE.sub(" ", str(origin.finding_key or "").strip()).lower(),
        )
    )
    return f"docfind_{hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:40]}"


def find_existing_document_task(db: Session, *, team_id: int | None, origin: DocumentTaskOrigin) -> Task | None:
    query = db.query(Task).filter(
        Task.origin_type == "document_finding",
        Task.origin_id == build_document_origin_id(origin),
    )
    if team_id is not None:
        query = query.filter(Task.team_id == team_id)
    return query.order_by(Task.id.asc()).first()


def persist_document_task(
    db: Session,
    *,
    team_id: int | None,
    owner_user_id: int | None,
    title: str,
    due_date: datetime | None,
    priority: str,
    notes: str | None,
    related_entity_type: str,
    related_entity_id: int | None,
    origin: DocumentTaskOrigin,
    origin_action_path: str = "/command-center",
    default_when_missing_due_date: bool = True,
    log_lead_interaction: bool = True,
) -> tuple[Task, bool]:
    existing = find_existing_document_task(db, team_id=team_id, origin=origin)
    if existing is not None:
        return existing, False

    normalized_due_date = normalize_due_date(
        due_date,
        require_due_date=origin.require_due_date,
        default_when_missing=default_when_missing_due_date,
    )
    task = Task(
        team_id=team_id,
        owner_user_id=owner_user_id,
        title=title,
        due_date=normalized_due_date,
        priority=priority,
        status="open",
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        notes=notes,
        origin_type="document_finding",
        origin_id=build_document_origin_id(origin),
        origin_title=f"{origin.filename}: {title}",
        origin_action_path=origin_action_path,
    )
    db.add(task)
    db.flush()

    if log_lead_interaction and related_entity_type == "lead" and related_entity_id is not None:
        db.add(
            LeadInteraction(
                lead_id=related_entity_id,
                interaction_type="note",
                direction="internal",
                channel="note",
                content=f"Task created from document finding: {task.title}",
                interaction_metadata={
                    "task_id": task.id,
                    "due_date": task.due_date.isoformat(),
                    "priority": task.priority,
                    "document_id": origin.document_id,
                    "document_filename": origin.filename,
                    "finding_type": origin.finding_type,
                    "finding_key": origin.finding_key,
                },
            )
        )
        db.flush()

    return task, True
