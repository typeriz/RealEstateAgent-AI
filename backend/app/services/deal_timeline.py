
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.models.assistant_attachment import AssistantAttachment
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_session import AssistantSession
from app.models.document import Document
from app.models.lead import Lead
from app.models.lead_interaction import LeadInteraction
from app.models.lead_note import LeadNote
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.services.document_intelligence import (
    DocumentExtractionSummary,
    analyze_document_intelligence,
    document_type_label,
)


TimelineItemType = Literal["deal", "deadline", "task", "event", "document", "note"]
TimelineStatus = Literal["upcoming", "completed", "overdue", "missing"]
ImportanceLevel = Literal["high", "medium", "low"]
RiskSeverity = Literal["high", "medium", "low"]
ActionKind = Literal["task", "calendar", "message", "note"]
MilestoneStatus = Literal["completed", "upcoming", "at_risk"]

_CACHE_TTL = timedelta(minutes=2)
_TIMELINE_CACHE: dict[tuple[int | None, int], tuple[str, datetime, "DealTimelineBundle"]] = {}

_PIPELINE_STAGE_ORDER = {"lead": 1, "showing": 2, "offer": 3, "pending": 4, "closed": 5}
_HIGH_IMPORTANCE_DOCUMENT_TYPES = {
    "purchase_agreement",
    "disclosure_package",
    "inspection_report",
    "loan_estimate",
    "addendum",
    "escrow_title_document",
}


@dataclass(frozen=True)
class DealTimelineItem:
    id: str
    type: TimelineItemType
    title: str
    date: str | None
    status: TimelineStatus
    source: str
    related_entity_type: str | None
    related_entity_id: str | int | None
    importance: ImportanceLevel
    description: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DealMilestone:
    id: str
    label: str
    status: MilestoneStatus
    date: str | None
    source: str
    details: str


@dataclass(frozen=True)
class DealRisk:
    id: str
    severity: RiskSeverity
    title: str
    description: str
    reason: str
    suggested_action: str
    suggested_prompt: str | None
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class MissingAction:
    id: str
    title: str
    description: str
    reason: str
    severity: RiskSeverity
    preferred_action_kind: ActionKind
    suggested_prompt: str
    due_date: str | None = None
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class NextBestAction:
    id: str
    title: str
    rationale: str
    priority: RiskSeverity
    kind: ActionKind
    suggested_prompt: str
    due_date: str | None = None
    source: str = "timeline_intelligence"
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class TimelineSummary:
    lead_id: int
    lead_name: str
    stage: str
    headline: str
    next_up_title: str | None
    next_up_date: str | None
    upcoming_count: int
    overdue_count: int
    risk_count: int
    missing_action_count: int
    last_activity_at: str | None
    document_count: int


@dataclass(frozen=True)
class DealDocumentSnapshot:
    document_id: str
    filename: str
    uploaded_at: str | None
    document_type: str
    document_type_label: str
    summary: str
    deadlines: tuple[dict[str, str | None], ...]
    action_items: tuple[dict[str, str], ...]
    ocr_required: bool


@dataclass(frozen=True)
class DealTimelineBundle:
    lead_id: int
    summary: TimelineSummary
    timeline: tuple[DealTimelineItem, ...]
    milestones: tuple[DealMilestone, ...]
    risks: tuple[DealRisk, ...]
    missing_actions: tuple[MissingAction, ...]
    next_best_actions: tuple[NextBestAction, ...]
    documents: tuple[DealDocumentSnapshot, ...]
    generated_at: str


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_datetime(value: datetime | date | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime.combine(value, time(12, 0), tzinfo=timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        normalized = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y"):
            try:
                parsed_date = datetime.strptime(text, fmt).date()
                return datetime.combine(parsed_date, time(12, 0), tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


def _iso(value: datetime | date | str | None) -> str | None:
    parsed = _ensure_datetime(value)
    return parsed.isoformat().replace("+00:00", "Z") if parsed else None


def _normalize_text(value: str | None) -> str:
    return " ".join((value or "").lower().replace("_", " ").replace("-", " ").split())


def _stage_label(stage: str | None) -> str:
    return (stage or "new").replace("_", " ").title()


def _stage_rank(stage: str | None) -> int:
    return _PIPELINE_STAGE_ORDER.get(stage or "lead", 0)


def _timeline_sort_key(item: DealTimelineItem) -> tuple[datetime, int, str]:
    parsed = _ensure_datetime(item.date) or datetime(1970, 1, 1, tzinfo=timezone.utc)
    status_rank = {"overdue": 0, "upcoming": 1, "completed": 2, "missing": 3}
    return parsed, status_rank.get(item.status, 4), item.title.lower()


def _task_status(task: Task, now: datetime) -> TimelineStatus:
    due = _ensure_datetime(task.due_date)
    if task.status == "completed":
        return "completed"
    if due and due < now:
        return "overdue"
    return "upcoming"


def _event_status(event: AssistantCalendarEvent, now: datetime) -> TimelineStatus:
    if event.status in {"completed", "canceled"}:
        return "completed"
    ends_at = _ensure_datetime(event.ends_at)
    if ends_at and ends_at < now:
        return "completed"
    return "upcoming"


def _deadline_status(deadline: str | None, now: datetime) -> TimelineStatus:
    parsed = _ensure_datetime(deadline)
    if parsed and parsed < now:
        return "overdue"
    return "upcoming"


def _importance_for_document(document_type: str) -> ImportanceLevel:
    return "high" if document_type in _HIGH_IMPORTANCE_DOCUMENT_TYPES else "medium"


def _dedupe_by_id(items: list[Any], get_id) -> list[Any]:
    seen: set[str] = set()
    deduped: list[Any] = []
    for item in items:
        item_id = str(get_id(item))
        if item_id in seen:
            continue
        seen.add(item_id)
        deduped.append(item)
    return deduped


def invalidate_deal_timeline_cache(*, lead_id: int, team_id: int | None = None) -> None:
    if team_id is None:
        cache_keys = [key for key in _TIMELINE_CACHE if key[1] == lead_id]
    else:
        cache_keys = [key for key in _TIMELINE_CACHE if key[1] == lead_id and key[0] in {team_id, None}]
    for key in cache_keys:
        _TIMELINE_CACHE.pop(key, None)


def invalidate_deal_timeline_cache_for_related_entity(
    db: Session,
    *,
    related_entity_type: str | None,
    related_entity_id: int | None,
    team_id: int | None = None,
) -> None:
    if related_entity_id is None:
        return
    normalized = str(related_entity_type or "").lower()
    if normalized == "lead":
        invalidate_deal_timeline_cache(lead_id=related_entity_id, team_id=team_id)
        return
    if normalized == "pipeline":
        pipeline_query = db.query(PipelineItem).filter(PipelineItem.id == related_entity_id)
        if team_id is not None:
            pipeline_query = pipeline_query.filter(PipelineItem.team_id == team_id)
        pipeline_item = pipeline_query.first()
        if pipeline_item and pipeline_item.lead_id:
            invalidate_deal_timeline_cache(lead_id=pipeline_item.lead_id, team_id=team_id)


def _lead_stage(lead: Lead, pipeline_items: list[PipelineItem]) -> str:
    if not pipeline_items:
        return lead.status or "new"
    best_pipeline = max(pipeline_items, key=lambda item: _stage_rank(item.stage))
    return best_pipeline.stage or lead.status or "new"


def _lead_sessions_for_context(db: Session, lead_id: int, team_id: int | None) -> list[AssistantSession]:
    query = db.query(AssistantSession)
    if team_id is not None:
        query = query.filter(AssistantSession.team_id == team_id)
    sessions = query.order_by(AssistantSession.updated_at.desc()).all()
    route_hint = f"/leads/{lead_id}"
    matched: list[AssistantSession] = []
    for session in sessions:
        context = session.entity_context or {}
        if str(context.get("entity_type") or "").lower() == "lead" and str(context.get("entity_id")) == str(lead_id):
            matched.append(session)
            continue
        if route_hint in str(session.route or ""):
            matched.append(session)
    return matched


def _document_fingerprint(text: str | None) -> str:
    normalized = (text or "").strip()
    if not normalized:
        return "empty"
    digest = hashlib.sha1(normalized.encode("utf-8", errors="ignore")).hexdigest()
    return f"{len(normalized)}:{digest[:12]}"


def _deadline_milestone_key(title: str | None) -> str | None:
    normalized = _normalize_text(title)
    if "inspection" in normalized:
        return "inspection_contingency"
    if "loan contingency" in normalized or "loan approval" in normalized:
        return "loan_contingency"
    if "appraisal contingency" in normalized:
        return "appraisal_contingency"
    if "close of escrow" in normalized or "closing" in normalized:
        return "closing_date"
    if "possession" in normalized:
        return "possession_date"
    return None


def _deadline_milestone_label(title: str | None) -> str | None:
    key = _deadline_milestone_key(title)
    labels = {
        "inspection_contingency": "Inspection contingency deadline",
        "loan_contingency": "Loan contingency deadline",
        "appraisal_contingency": "Appraisal contingency deadline",
        "closing_date": "Closing date",
        "possession_date": "Possession date",
    }
    return labels.get(key)


def _deadline_match_terms(title: str) -> tuple[str, ...]:
    normalized = _normalize_text(title)
    terms = [title, f"track {title}", f"review {title}"]
    if "escrow" in normalized:
        terms.append("close of escrow")
    if "closing" in normalized or "escrow" in normalized:
        terms.append("closing date")
    if "inspection" in normalized:
        terms.append("inspection contingency")
    if "loan" in normalized:
        terms.append("loan contingency")
    if "appraisal" in normalized:
        terms.append("appraisal contingency")
    return tuple(term for term in terms if term)


def _document_deadline_priority(item: DealTimelineItem) -> tuple[int, datetime, datetime]:
    document_type = str(item.metadata.get("document_type") or "")
    type_rank = {"addendum": 4, "purchase_agreement": 3, "escrow_title_document": 2}.get(document_type, 1)
    uploaded_at = _ensure_datetime(item.metadata.get("uploaded_at")) or datetime(1970, 1, 1, tzinfo=timezone.utc)
    deadline_date = _ensure_datetime(item.date) or datetime(1970, 1, 1, tzinfo=timezone.utc)
    return type_rank, uploaded_at, deadline_date


def _collapse_superseded_document_deadlines(items: list[DealTimelineItem]) -> list[DealTimelineItem]:
    winners: dict[str, DealTimelineItem] = {}
    for item in items:
        if item.type != "deadline" or item.source != "document":
            continue
        milestone_key = _deadline_milestone_key(item.title)
        if milestone_key is None:
            continue
        current = winners.get(milestone_key)
        if current is None or _document_deadline_priority(item) >= _document_deadline_priority(current):
            winners[milestone_key] = item

    collapsed: list[DealTimelineItem] = []
    for item in items:
        if item.type == "deadline" and item.source == "document":
            milestone_key = _deadline_milestone_key(item.title)
            if milestone_key is not None and winners.get(milestone_key) is not item:
                continue
        collapsed.append(item)
    return collapsed


def _lead_document_records(db: Session, lead: Lead) -> list[tuple[str, str, datetime | None, str]]:
    documents = db.query(Document).filter(Document.lead_id == lead.id).order_by(Document.created_at.asc()).all()
    docs_by_id = {str(doc.id): doc for doc in documents}
    session_ids = [session.id for session in _lead_sessions_for_context(db, lead.id, lead.team_id)]
    attachments: list[AssistantAttachment] = []
    if session_ids:
        attachments = (
            db.query(AssistantAttachment)
            .filter(AssistantAttachment.session_id.in_(session_ids))
            .order_by(AssistantAttachment.created_at.asc())
            .all()
        )

    seen: set[str] = set()
    records: list[tuple[str, str, datetime | None, str]] = []
    for document in documents:
        identifier = str(document.id)
        records.append((identifier, document.filename, _ensure_datetime(document.created_at), _document_fingerprint(document.extracted_text)))
        seen.add(identifier)
    for attachment in attachments:
        if attachment.document_id:
            document = docs_by_id.get(str(attachment.document_id))
            identifier = str(document.id if document else attachment.document_id)
            if identifier in seen:
                continue
            filename = document.filename if document else attachment.original_filename
            created_at = _ensure_datetime(document.created_at if document else attachment.created_at)
            extracted_text = document.extracted_text if document else attachment.extracted_text
            records.append((identifier, str(filename), created_at, _document_fingerprint(extracted_text)))
            seen.add(identifier)
        elif attachment.file_kind == "pdf":
            identifier = str(attachment.id)
            if identifier in seen:
                continue
            records.append((identifier, attachment.original_filename, _ensure_datetime(attachment.created_at), _document_fingerprint(attachment.extracted_text)))
            seen.add(identifier)
    return records


def _document_snapshot(analysis: DocumentExtractionSummary, uploaded_at: datetime | None) -> DealDocumentSnapshot:
    return DealDocumentSnapshot(
        document_id=analysis.document_id,
        filename=analysis.filename,
        uploaded_at=_iso(uploaded_at),
        document_type=analysis.document_type,
        document_type_label=document_type_label(analysis.document_type),
        summary=analysis.summary,
        deadlines=tuple({"title": item.title, "date": item.date, "description": item.description} for item in analysis.deadlines),
        action_items=tuple({"title": item.title, "description": item.description, "priority": item.priority} for item in analysis.action_items),
        ocr_required=analysis.ocr_required,
    )


def _analysis_signature(
    lead: Lead,
    tasks: list[Task],
    events: list[AssistantCalendarEvent],
    notes: list[LeadNote],
    interactions: list[LeadInteraction],
    pipeline_items: list[PipelineItem],
    documents: list[tuple[str, str, datetime | None, str]],
) -> str:
    return "|".join(
        [
            str(lead.id),
            _iso(lead.updated_at) or "",
            lead.status or "",
            str(len(tasks)),
            max((_iso(task.updated_at) or _iso(task.created_at) or "") for task in tasks) if tasks else "",
            str(len(events)),
            max((_iso(event.updated_at) or _iso(event.created_at) or "") for event in events) if events else "",
            str(len(notes)),
            max((_iso(note.updated_at) or _iso(note.created_at) or "") for note in notes) if notes else "",
            str(len(interactions)),
            max((_iso(interaction.created_at) or "") for interaction in interactions) if interactions else "",
            str(len(pipeline_items)),
            max((_iso(item.updated_at) or _iso(item.stage_updated_at) or _iso(item.created_at) or "") for item in pipeline_items) if pipeline_items else "",
            str(len(documents)),
            ",".join(f"{doc_id}:{filename}:{_iso(created_at) or ''}:{fingerprint}" for doc_id, filename, created_at, fingerprint in documents),
        ]
    )


def _task_matches(tasks: list[Task], keywords: tuple[str, ...], *, include_completed: bool = True, created_after: datetime | None = None) -> bool:
    normalized_keywords = tuple(_normalize_text(keyword) for keyword in keywords if keyword)
    for task in tasks:
        if not include_completed and task.status == "completed":
            continue
        updated_at = _ensure_datetime(task.updated_at) or _ensure_datetime(task.created_at)
        if created_after and updated_at and updated_at < created_after:
            continue
        blob = _normalize_text(f"{task.title} {task.notes or ''} {task.origin_title or ''}")
        if any(keyword in blob for keyword in normalized_keywords):
            return True
    return False


def _interaction_after(interactions: list[LeadInteraction], *, after: datetime | None, keywords: tuple[str, ...] | None = None) -> bool:
    normalized_keywords = tuple(_normalize_text(keyword) for keyword in (keywords or tuple()) if keyword)
    for interaction in interactions:
        created_at = _ensure_datetime(interaction.created_at)
        if after and created_at and created_at < after:
            continue
        if not normalized_keywords:
            return True
        blob = _normalize_text(interaction.content)
        if any(keyword in blob for keyword in normalized_keywords):
            return True
    return False
def _build_timeline_items(
    lead: Lead,
    tasks: list[Task],
    events: list[AssistantCalendarEvent],
    notes: list[LeadNote],
    interactions: list[LeadInteraction],
    pipeline_items: list[PipelineItem],
    document_analyses: list[tuple[DealDocumentSnapshot, datetime | None]],
    now: datetime,
) -> list[DealTimelineItem]:
    items: list[DealTimelineItem] = [
        DealTimelineItem(
            id=f"deal-created-{lead.id}",
            type="deal",
            title="Lead created",
            date=_iso(lead.created_at),
            status="completed",
            source="crm",
            related_entity_type="lead",
            related_entity_id=lead.id,
            importance="low",
            description=f"{lead.lead_name} entered the CRM from {lead.source}.",
        )
    ]
    if lead.next_follow_up_at:
        items.append(
            DealTimelineItem(
                id=f"lead-follow-up-{lead.id}",
                type="deadline",
                title="Lead follow-up target",
                date=_iso(lead.next_follow_up_at),
                status=_deadline_status(_iso(lead.next_follow_up_at), now),
                source="crm",
                related_entity_type="lead",
                related_entity_id=lead.id,
                importance="medium",
                description="Next CRM follow-up target from the lead record.",
            )
        )
    for task in tasks:
        items.append(
            DealTimelineItem(
                id=f"task-{task.id}",
                type="task",
                title=task.title,
                date=_iso(task.due_date),
                status=_task_status(task, now),
                source="task",
                related_entity_type=task.related_entity_type,
                related_entity_id=task.related_entity_id or task.id,
                importance="high" if task.priority == "high" else "medium" if task.priority == "medium" else "low",
                description=task.notes or f"{task.priority.title()} priority task.",
                metadata={"priority": task.priority, "task_status": task.status},
            )
        )
    for event in events:
        items.append(
            DealTimelineItem(
                id=f"event-{event.id}",
                type="event",
                title=event.title,
                date=_iso(event.starts_at),
                status=_event_status(event, now),
                source="calendar",
                related_entity_type=event.related_entity_type,
                related_entity_id=event.related_entity_id or event.id,
                importance="high" if (event.appointment_type or "").lower() in {"showing", "inspection", "walkthrough"} else "medium",
                description=event.description or f"{event.appointment_type or 'Appointment'} on the calendar.",
                metadata={"event_status": event.status, "appointment_type": event.appointment_type},
            )
        )
    for item in pipeline_items:
        items.append(
            DealTimelineItem(
                id=f"pipeline-{item.id}",
                type="deal",
                title=f"Pipeline moved to {_stage_label(item.stage)}",
                date=_iso(item.stage_updated_at or item.updated_at or item.created_at),
                status="completed",
                source="pipeline",
                related_entity_type="pipeline",
                related_entity_id=item.id,
                importance="high" if item.stage in {"offer", "pending", "closed"} else "medium",
                description=item.next_action or "Pipeline stage updated.",
                metadata={"stage": item.stage, "deal_value": item.deal_value},
            )
        )
    for note in notes:
        items.append(
            DealTimelineItem(
                id=f"note-{note.id}",
                type="note",
                title="Intelligence note added",
                date=_iso(note.created_at),
                status="completed",
                source="memory",
                related_entity_type="lead_note",
                related_entity_id=note.id,
                importance="low",
                description=note.content,
                metadata={"source": note.source},
            )
        )
    for interaction in interactions:
        items.append(
            DealTimelineItem(
                id=f"interaction-{interaction.id}",
                type="note",
                title=f"{interaction.interaction_type.replace('_', ' ').title()} logged",
                date=_iso(interaction.created_at),
                status="completed",
                source="crm",
                related_entity_type="interaction",
                related_entity_id=interaction.id,
                importance="low",
                description=interaction.content,
                metadata={"channel": interaction.channel, "direction": interaction.direction},
            )
        )
    for snapshot, _ in document_analyses:
        items.append(
            DealTimelineItem(
                id=f"document-{snapshot.document_id}",
                type="document",
                title=f"{snapshot.document_type_label} uploaded",
                date=snapshot.uploaded_at,
                status="completed",
                source="document",
                related_entity_type="document",
                related_entity_id=snapshot.document_id,
                importance=_importance_for_document(snapshot.document_type),
                description=snapshot.summary,
                metadata={"filename": snapshot.filename, "document_type": snapshot.document_type, "uploaded_at": snapshot.uploaded_at},
            )
        )
        for deadline in snapshot.deadlines:
            items.append(
                DealTimelineItem(
                    id=f"document-deadline-{snapshot.document_id}-{_normalize_text(deadline['title'])}",
                    type="deadline",
                    title=deadline["title"] or "Document deadline",
                    date=deadline["date"],
                    status=_deadline_status(deadline["date"], now),
                    source="document",
                    related_entity_type="document",
                    related_entity_id=snapshot.document_id,
                    importance="high",
                    description=deadline["description"] or f"Extracted from {snapshot.filename}.",
                    metadata={"filename": snapshot.filename, "document_type": snapshot.document_type, "uploaded_at": snapshot.uploaded_at},
                )
            )
    return _dedupe_by_id(_collapse_superseded_document_deadlines(items), lambda item: item.id)


def _build_milestones(
    lead: Lead,
    pipeline_items: list[PipelineItem],
    document_analyses: list[tuple[DealDocumentSnapshot, datetime | None]],
    timeline: list[DealTimelineItem],
) -> list[DealMilestone]:
    current_stage = _lead_stage(lead, pipeline_items)
    milestones: list[DealMilestone] = [
        DealMilestone(
            id=f"milestone-stage-{lead.id}",
            label=f"Current stage: {_stage_label(current_stage)}",
            status="completed",
            date=_iso(lead.updated_at or lead.created_at),
            source="crm",
            details="Current lead/deal stage from CRM and pipeline signals.",
        )
    ]
    stage_milestones = {
        "offer": "Offer stage reached",
        "pending": "Under contract / pending",
        "closed": "Closed transaction",
    }
    for stage_name, label in stage_milestones.items():
        matching = [item for item in pipeline_items if (item.stage or "") == stage_name]
        if not matching:
            continue
        latest = max(matching, key=lambda item: _ensure_datetime(item.stage_updated_at or item.updated_at or item.created_at) or datetime(1970, 1, 1, tzinfo=timezone.utc))
        milestones.append(
            DealMilestone(
                id=f"milestone-stage-{stage_name}-{latest.id}",
                label=label,
                status="completed",
                date=_iso(latest.stage_updated_at or latest.updated_at or latest.created_at),
                source="pipeline",
                details=latest.next_action or f"Pipeline indicates the deal reached the {_stage_label(stage_name)} stage.",
            )
        )
    for snapshot, _ in document_analyses:
        if snapshot.document_type == "purchase_agreement":
            milestones.append(
                DealMilestone(
                    id=f"milestone-pa-{snapshot.document_id}",
                    label="Purchase agreement on file",
                    status="completed",
                    date=snapshot.uploaded_at,
                    source="document",
                    details=f"{snapshot.filename} appears to contain the purchase agreement.",
                )
            )
        elif snapshot.document_type == "inspection_report":
            milestones.append(
                DealMilestone(
                    id=f"milestone-inspection-{snapshot.document_id}",
                    label="Inspection report uploaded",
                    status="completed",
                    date=snapshot.uploaded_at,
                    source="document",
                    details=snapshot.summary,
                )
            )
        elif snapshot.document_type == "loan_estimate":
            milestones.append(
                DealMilestone(
                    id=f"milestone-loan-estimate-{snapshot.document_id}",
                    label="Loan estimate received",
                    status="completed",
                    date=snapshot.uploaded_at,
                    source="document",
                    details=snapshot.summary,
                )
            )
        elif snapshot.document_type == "disclosure_package":
            milestones.append(
                DealMilestone(
                    id=f"milestone-disclosure-{snapshot.document_id}",
                    label="Disclosure package uploaded",
                    status="completed",
                    date=snapshot.uploaded_at,
                    source="document",
                    details=snapshot.summary,
                )
            )
        elif snapshot.document_type == "addendum":
            milestones.append(
                DealMilestone(
                    id=f"milestone-addendum-{snapshot.document_id}",
                    label="Addendum on file",
                    status="completed",
                    date=snapshot.uploaded_at,
                    source="document",
                    details=snapshot.summary,
                )
            )
        elif snapshot.document_type == "escrow_title_document":
            milestones.append(
                DealMilestone(
                    id=f"milestone-escrow-title-{snapshot.document_id}",
                    label="Escrow / title packet received",
                    status="completed",
                    date=snapshot.uploaded_at,
                    source="document",
                    details=snapshot.summary,
                )
            )
    for item in timeline:
        if item.type != "deadline":
            continue
        milestone_label = _deadline_milestone_label(item.title)
        if milestone_label is None:
            continue
        status: MilestoneStatus = "upcoming"
        if item.status == "overdue":
            status = "at_risk"
        elif item.status == "completed":
            status = "completed"
        milestones.append(
            DealMilestone(
                id=f"milestone-{item.id}",
                label=milestone_label,
                status=status,
                date=item.date,
                source=item.source,
                details=item.description,
            )
        )
    return _dedupe_by_id(milestones, lambda item: f"{_normalize_text(item.label)}|{item.date or ''}")


def detect_missing_actions(
    lead: Lead,
    tasks: list[Task],
    events: list[AssistantCalendarEvent],
    interactions: list[LeadInteraction],
    pipeline_items: list[PipelineItem],
    document_analyses: list[tuple[DealDocumentSnapshot, datetime | None]],
    timeline: list[DealTimelineItem],
    now: datetime,
) -> tuple[MissingAction, ...]:
    items: list[MissingAction] = []
    stage = _lead_stage(lead, pipeline_items)
    for item in timeline:
        if item.type != "deadline" or item.source != "document":
            continue
        deadline_dt = _ensure_datetime(item.date)
        if deadline_dt is None or _task_matches(tasks, _deadline_match_terms(item.title), include_completed=False):
            continue
        within_days = (deadline_dt - now).total_seconds() / 86400
        if within_days > 7 and item.status != "overdue":
            continue
        severity: RiskSeverity = "high" if item.status == "overdue" or within_days <= 1 else "medium"
        items.append(
            MissingAction(
                id=f"missing-task-{item.id}",
                title=f"Track {item.title}",
                description=f"No open task appears to be tracking {item.title.lower()}.",
                reason=f"The document timeline shows {item.title.lower()} on {item.date or 'an upcoming date'}, but there is no matching task.",
                severity=severity,
                preferred_action_kind="task",
                suggested_prompt=f"Create a {severity}-priority task to track {item.title} for {lead.lead_name} due {item.date or 'soon'}.",
                due_date=item.date,
                related_entity_type="lead",
                related_entity_id=lead.id,
            )
        )
    for snapshot, uploaded_at in document_analyses:
        threshold = uploaded_at or _utcnow()
        if snapshot.document_type == "inspection_report":
            has_followup = _task_matches(tasks, ("inspection", "repair", "contractor", "follow up"), created_after=threshold) or _interaction_after(
                interactions,
                after=threshold,
                keywords=("inspection", "repair", "contractor", "report"),
            )
            if has_followup:
                continue
            items.append(
                MissingAction(
                    id=f"missing-inspection-review-{snapshot.document_id}",
                    title="Review inspection findings",
                    description="An inspection report is on file, but no follow-up task appears to track repairs or next steps.",
                    reason=f"{snapshot.filename} appears to contain inspection issues and follow-up items.",
                    severity="medium",
                    preferred_action_kind="task",
                    suggested_prompt=f"Create a task to review the inspection findings in {snapshot.filename} for {lead.lead_name}.",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
        elif snapshot.document_type == "disclosure_package":
            has_followup = _task_matches(tasks, ("disclosure", "tds", "spq", "nhd", "review"), created_after=threshold) or _interaction_after(
                interactions,
                after=threshold,
                keywords=("disclosure", "tds", "spq", "nhd", "seller property", "natural hazard"),
            )
            if has_followup:
                continue
            items.append(
                MissingAction(
                    id=f"missing-disclosure-review-{snapshot.document_id}",
                    title="Review disclosure package",
                    description="A disclosure packet was uploaded, but no task appears to track review or verification.",
                    reason=f"{snapshot.filename} appears to contain disclosure forms that should be reviewed.",
                    severity="medium",
                    preferred_action_kind="task",
                    suggested_prompt=f"Create a task to review the disclosure package {snapshot.filename} for {lead.lead_name}.",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
        elif snapshot.document_type == "loan_estimate":
            has_followup = _task_matches(tasks, ("loan estimate", "apr", "cash to close", "rate"), created_after=threshold) or _interaction_after(
                interactions,
                after=threshold,
                keywords=("loan estimate", "apr", "rate", "cash to close", "finance"),
            )
            if not has_followup:
                kind: ActionKind = "message" if lead.email or lead.phone else "task"
                items.append(
                    MissingAction(
                        id=f"missing-loan-estimate-followup-{snapshot.document_id}",
                        title="Explain loan estimate",
                        description="A loan estimate is on file, but there is no clear follow-up explaining the key costs or borrower questions.",
                        reason=f"{snapshot.filename} appears to contain rate, APR, and cash-to-close terms without a matching follow-up.",
                        severity="medium",
                        preferred_action_kind=kind,
                        suggested_prompt=(
                            f"Draft an email explaining the recent loan estimate for {lead.lead_name}."
                            if kind == "message"
                            else f"Create a task to review the recent loan estimate with {lead.lead_name}."
                        ),
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                    )
                )
        elif snapshot.document_type == "addendum":
            has_followup = _task_matches(tasks, ("addendum", "amendment", "updated terms", "revised close", "revised price"), created_after=threshold) or _interaction_after(
                interactions,
                after=threshold,
                keywords=("addendum", "amendment", "changed terms", "revised"),
            )
            if has_followup:
                continue
            primary_deadline = next((str(item.get("date")) for item in snapshot.deadlines if item.get("date")), None)
            items.append(
                MissingAction(
                    id=f"missing-addendum-review-{snapshot.document_id}",
                    title="Review addendum changes",
                    description="An addendum is on file, but there is no clear task or note confirming the changed terms were reviewed.",
                    reason=f"{snapshot.filename} appears to revise transaction terms or timing.",
                    severity="medium",
                    preferred_action_kind="task",
                    suggested_prompt=f"Create a task to review the addendum changes in {snapshot.filename} for {lead.lead_name}.",
                    due_date=primary_deadline,
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
        elif snapshot.document_type == "purchase_agreement":
            has_contingency_dates = any("contingency" in _normalize_text(item.get("title") or "") for item in snapshot.deadlines)
            if stage in {"offer", "pending"} and not has_contingency_dates and not _task_matches(
                tasks,
                ("inspection contingency", "loan contingency", "appraisal contingency", "contingency removal", "track contingency", "review contingency"),
                include_completed=False,
            ):
                items.append(
                    MissingAction(
                        id=f"missing-contingency-review-{snapshot.document_id}",
                        title="Confirm contingency timeline",
                        description="A purchase agreement is on file, but the contingency schedule is not clearly tracked yet.",
                        reason=f"{snapshot.filename} does not appear to expose clear contingency dates in the current timeline signals.",
                        severity="medium",
                        preferred_action_kind="task",
                        suggested_prompt=f"Create a task to confirm and track the contingency deadlines in {snapshot.filename} for {lead.lead_name}.",
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                    )
                )
    for event in events:
        starts_at = _ensure_datetime(event.starts_at)
        ends_at = _ensure_datetime(event.ends_at) or starts_at
        if starts_at is None or ends_at is None:
            continue
        blob = _normalize_text(f"{event.title} {event.description or ''} {event.appointment_type or ''}")
        if "showing" in blob and ends_at < now and (now - ends_at) <= timedelta(days=3):
            followup_terms = (event.title, event.appointment_type or "", "showing", "tour", "walkthrough")
            has_followup = _task_matches(tasks, followup_terms, created_after=ends_at) or _interaction_after(
                interactions, after=ends_at, keywords=followup_terms
            )
            if not has_followup:
                kind: ActionKind = "message" if lead.phone or lead.email else "task"
                items.append(
                    MissingAction(
                        id=f"missing-showing-followup-{event.id}",
                        title="Follow up after showing",
                        description="A recent showing appears on the calendar, but there is no follow-up task or interaction logged afterward.",
                        reason=f"{event.title} ended on {_iso(ends_at)}, and the deal record does not show the next step yet.",
                        severity="medium",
                        preferred_action_kind=kind,
                        suggested_prompt=(
                            f"Draft a follow-up message to {lead.lead_name} after the recent showing."
                            if kind == "message"
                            else f"Create a task to follow up with {lead.lead_name} after the recent showing."
                        ),
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                    )
                )
        if starts_at > now and starts_at - now <= timedelta(days=1) and not _task_matches(tasks, ("confirm", "prep", event.title, event.appointment_type or ""), include_completed=False):
            items.append(
                MissingAction(
                    id=f"missing-event-confirmation-{event.id}",
                    title=f"Confirm {event.title}",
                    description="There is a near-term calendar event without a clear prep or confirmation task.",
                    reason=f"{event.title} is coming up on {_iso(starts_at)}, but no matching confirmation task appears in the lead record.",
                    severity="medium",
                    preferred_action_kind="task",
                    suggested_prompt=f"Create a task to confirm and prepare for {event.title} with {lead.lead_name}.",
                    due_date=_iso(starts_at),
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
    if stage in {"offer", "pending"} and not any(snapshot.document_type == "purchase_agreement" for snapshot, _ in document_analyses):
        items.append(
            MissingAction(
                id=f"missing-contract-{lead.id}",
                title="Verify contract packet",
                description="The deal is in an offer or pending stage, but no purchase agreement document is linked yet.",
                reason="Offer-stage deals usually benefit from having the agreement and contingency timeline available in the record.",
                severity="medium",
                preferred_action_kind="task",
                suggested_prompt=f"Create a task to verify the purchase agreement and contingency packet for {lead.lead_name}.",
                related_entity_type="lead",
                related_entity_id=lead.id,
            )
        )
    return tuple(_dedupe_by_id(items, lambda item: item.id)[:8])


def compute_deal_risks(
    lead: Lead,
    tasks: list[Task],
    pipeline_items: list[PipelineItem],
    timeline: list[DealTimelineItem],
    missing_actions: tuple[MissingAction, ...],
    document_analyses: list[tuple[DealDocumentSnapshot, datetime | None]],
    now: datetime,
) -> tuple[DealRisk, ...]:
    risks: list[DealRisk] = []
    stage = _lead_stage(lead, pipeline_items)
    for task in tasks:
        if task.status == "completed":
            continue
        due = _ensure_datetime(task.due_date)
        if due and due < now:
            severity: RiskSeverity = "high" if task.priority == "high" else "medium"
            risks.append(
                DealRisk(
                    id=f"risk-overdue-task-{task.id}",
                    severity=severity,
                    title=f"Overdue task: {task.title}",
                    description=f"{task.title} is overdue and may be blocking deal progress.",
                    reason=f"The task was due on {_iso(due)} and is still marked {task.status}.",
                    suggested_action="Clear or reschedule the overdue task and confirm ownership.",
                    suggested_prompt=f"Update the overdue task '{task.title}' for {lead.lead_name} and move it forward.",
                    related_entity_type="task",
                    related_entity_id=task.id,
                )
            )
    for item in timeline:
        if item.type != "deadline":
            continue
        deadline_dt = _ensure_datetime(item.date)
        if deadline_dt is None:
            continue
        if item.status == "overdue":
            risks.append(
                DealRisk(
                    id=f"risk-deadline-overdue-{item.id}",
                    severity="high",
                    title=f"Deadline passed: {item.title}",
                    description=f"{item.title} appears to have passed based on extracted deal dates.",
                    reason=f"The latest document-backed timeline shows this deadline on {item.date}.",
                    suggested_action="Verify the underlying document date and determine the next corrective step immediately.",
                    suggested_prompt=f"Create a high-priority task to review the passed {item.title} deadline for {lead.lead_name}.",
                    related_entity_type=item.related_entity_type,
                    related_entity_id=item.related_entity_id,
                )
            )
        elif deadline_dt - now <= timedelta(days=2) and not _task_matches(tasks, _deadline_match_terms(item.title), include_completed=False):
            risks.append(
                DealRisk(
                    id=f"risk-near-deadline-{item.id}",
                    severity="medium",
                    title=f"Deadline approaching: {item.title}",
                    description=f"{item.title} is approaching soon and does not appear to have a dedicated task.",
                    reason=f"The deadline is set for {item.date}, which is within the next two days.",
                    suggested_action="Create a tracking task or reminder before the deadline slips.",
                    suggested_prompt=f"Create a task to track the upcoming {item.title} deadline for {lead.lead_name}.",
                    related_entity_type=item.related_entity_type,
                    related_entity_id=item.related_entity_id,
                )
            )
    for missing in missing_actions:
        missing_due = _ensure_datetime(missing.due_date)
        should_escalate = missing.severity == "high" or (missing_due is not None and missing_due - now <= timedelta(days=2))
        if not should_escalate:
            continue
        risks.append(
            DealRisk(
                id=f"risk-{missing.id}",
                severity=missing.severity,
                title=missing.title,
                description=missing.description,
                reason=missing.reason,
                suggested_action="Stage the missing action for review so the deal stays covered.",
                suggested_prompt=missing.suggested_prompt,
                related_entity_type=missing.related_entity_type,
                related_entity_id=missing.related_entity_id,
            )
        )
    if stage in {"offer", "pending"} and not any(snapshot.document_type == "purchase_agreement" for snapshot, _ in document_analyses):
        risks.append(
            DealRisk(
                id=f"risk-contract-packet-{lead.id}",
                severity="high" if stage == "pending" else "medium",
                title="Contract packet not linked",
                description="The deal has reached an active contract stage, but no purchase agreement is linked to the record.",
                reason="Without the agreement on file, contingency dates and closing commitments are harder to track reliably.",
                suggested_action="Link the purchase agreement or create a task to verify the contract packet immediately.",
                suggested_prompt=f"Create a task to verify and link the purchase agreement for {lead.lead_name}.",
                related_entity_type="lead",
                related_entity_id=lead.id,
            )
        )
    purchase_agreements = [snapshot for snapshot, _ in document_analyses if snapshot.document_type == "purchase_agreement"]
    if purchase_agreements and stage in {"offer", "pending"}:
        has_contingency_dates = any("contingency" in _normalize_text(item.get("title") or "") for snapshot in purchase_agreements for item in snapshot.deadlines)
        if not has_contingency_dates:
            risks.append(
                DealRisk(
                    id=f"risk-contingency-coverage-{lead.id}",
                    severity="medium",
                    title="Contingency dates are unclear",
                    description="The purchase agreement is linked, but the contingency timeline is not clearly represented in the extracted deal signals.",
                    reason="That makes it easier to miss inspection, appraisal, or loan milestones without a manual follow-up.",
                    suggested_action="Verify the agreement dates and create dedicated contingency tracking tasks.",
                    suggested_prompt=f"Create a task to confirm the contingency deadlines in the purchase agreement for {lead.lead_name}.",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
    if stage in {"offer", "pending"}:
        recent_activity = [
            _ensure_datetime(item.date)
            for item in timeline
            if item.status == "completed" and item.id != f"deal-created-{lead.id}" and item.source in {"crm", "pipeline", "task", "calendar", "document", "memory"}
        ]
        last_activity = max((item for item in recent_activity if item is not None), default=None)
        if last_activity is None or now - last_activity >= timedelta(days=7):
            risks.append(
                DealRisk(
                    id=f"risk-stale-deal-{lead.id}",
                    severity="medium",
                    title="Deal activity looks stale",
                    description="The active deal does not show much recent movement across tasks, notes, calendar, or document work.",
                    reason="Active contract stages usually benefit from a visible recent touchpoint or progress signal.",
                    suggested_action="Confirm the current owner, next step, and any blocked items so the deal does not drift.",
                    suggested_prompt=f"Create a task to review the current deal status and next owner for {lead.lead_name}.",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
    for snapshot, _ in document_analyses:
        if snapshot.ocr_required:
            risks.append(
                DealRisk(
                    id=f"risk-ocr-{snapshot.document_id}",
                    severity="low",
                    title=f"Low-confidence document extraction: {snapshot.filename}",
                    description="A linked document has little or no extracted text, which limits timeline and risk detection.",
                    reason="OCR may be required before this document can reliably contribute to deal intelligence.",
                    suggested_action="Run OCR or upload a cleaner copy if this document matters to the transaction.",
                    suggested_prompt=None,
                    related_entity_type="document",
                    related_entity_id=snapshot.document_id,
                )
            )
    severity_rank = {"high": 0, "medium": 1, "low": 2}
    ordered = sorted(_dedupe_by_id(risks, lambda item: item.id), key=lambda item: (severity_rank.get(item.severity, 3), item.title.lower()))
    return tuple(ordered[:8])


def compute_next_best_actions(
    lead: Lead,
    risks: tuple[DealRisk, ...],
    missing_actions: tuple[MissingAction, ...],
    timeline: list[DealTimelineItem],
) -> tuple[NextBestAction, ...]:
    actions: list[NextBestAction] = []
    seen: set[str] = set()

    def _action_identity(title: str, prompt: str) -> str:
        normalized_title = _normalize_text(
            title.replace("Overdue task:", "").replace("Deadline passed:", "").replace("Deadline approaching:", "").strip()
        )
        return f"{normalized_title}|{_normalize_text(prompt)}"

    def _kind_from_prompt(prompt: str) -> ActionKind:
        normalized = prompt.lower()
        if "draft" in normalized and any(term in normalized for term in ("message", "email", "text", "sms")):
            return "message"
        if "schedule" in normalized or "calendar" in normalized:
            return "calendar"
        if "note" in normalized:
            return "note"
        return "task"

    for missing in missing_actions:
        identity = _action_identity(missing.title, missing.suggested_prompt)
        if identity in seen:
            continue
        seen.add(identity)
        actions.append(
            NextBestAction(
                id=f"next-{missing.id}",
                title=missing.title,
                rationale=missing.reason,
                priority=missing.severity,
                kind=missing.preferred_action_kind,
                suggested_prompt=missing.suggested_prompt,
                due_date=missing.due_date,
                source="missing_action",
                related_entity_type=missing.related_entity_type,
                related_entity_id=missing.related_entity_id,
            )
        )
    for risk in risks:
        if not risk.suggested_prompt:
            continue
        identity = _action_identity(risk.title, risk.suggested_prompt)
        if identity in seen:
            continue
        seen.add(identity)
        actions.append(
            NextBestAction(
                id=f"next-{risk.id}",
                title=risk.title,
                rationale=risk.description,
                priority=risk.severity,
                kind=_kind_from_prompt(risk.suggested_prompt),
                suggested_prompt=risk.suggested_prompt,
                source="risk",
                related_entity_type=risk.related_entity_type,
                related_entity_id=risk.related_entity_id,
            )
        )
    if not actions:
        upcoming = next((item for item in sorted(timeline, key=_timeline_sort_key) if item.status == "upcoming"), None)
        if upcoming:
            actions.append(
                NextBestAction(
                    id=f"next-upcoming-{upcoming.id}",
                    title=f"Prepare for {upcoming.title}",
                    rationale=f"The next visible deal item is {upcoming.title} on {upcoming.date or 'the upcoming timeline'}.",
                    priority="low",
                    kind="task",
                    suggested_prompt=f"Create a task to prepare for {upcoming.title} for {lead.lead_name}.",
                    due_date=upcoming.date,
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                )
            )
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    ordered = sorted(_dedupe_by_id(actions, lambda item: item.id), key=lambda item: (priority_rank.get(item.priority, 3), item.due_date or "9999", item.title.lower()))
    return tuple(ordered[:5])


def _build_summary(
    lead: Lead,
    pipeline_items: list[PipelineItem],
    timeline: list[DealTimelineItem],
    risks: tuple[DealRisk, ...],
    missing_actions: tuple[MissingAction, ...],
    documents: tuple[DealDocumentSnapshot, ...],
) -> TimelineSummary:
    upcoming = [item for item in timeline if item.status == "upcoming"]
    overdue = [item for item in timeline if item.status == "overdue"]
    next_up = sorted(upcoming, key=_timeline_sort_key)[0] if upcoming else None
    completed_dates = [_ensure_datetime(item.date) for item in timeline if item.status == "completed" and item.date]
    last_activity = max((item for item in completed_dates if item is not None), default=None)
    stage = _lead_stage(lead, pipeline_items)
    headline_parts = [f"{lead.lead_name} is currently in {_stage_label(stage)}."]
    if next_up:
        headline_parts.append(f"Next up: {next_up.title}{f' on {next_up.date}' if next_up.date else ''}.")
    if overdue:
        headline_parts.append(f"{len(overdue)} item{'s' if len(overdue) != 1 else ''} need attention now.")
    if risks:
        headline_parts.append(f"{len(risks)} risk alert{'s' if len(risks) != 1 else ''} detected.")
    return TimelineSummary(
        lead_id=lead.id,
        lead_name=lead.lead_name,
        stage=stage,
        headline=" ".join(headline_parts),
        next_up_title=next_up.title if next_up else None,
        next_up_date=next_up.date if next_up else None,
        upcoming_count=len(upcoming),
        overdue_count=len(overdue),
        risk_count=len(risks),
        missing_action_count=len(missing_actions),
        last_activity_at=_iso(last_activity),
        document_count=len(documents),
    )
def compute_deal_timeline(db: Session, *, lead_id: int, team_id: int | None = None) -> DealTimelineBundle:
    lead_query = db.query(Lead).filter(Lead.id == lead_id)
    if team_id is not None:
        lead_query = lead_query.filter(Lead.team_id == team_id)
    lead = lead_query.first()
    if lead is None:
        raise ValueError("Lead not found.")
    pipeline_query = db.query(PipelineItem).filter(PipelineItem.lead_id == lead.id)
    if team_id is not None:
        pipeline_query = pipeline_query.filter(PipelineItem.team_id == team_id)
    pipeline_items = pipeline_query.order_by(PipelineItem.stage_updated_at.asc()).all()
    pipeline_ids = [item.id for item in pipeline_items]

    tasks = db.query(Task).filter((Task.related_entity_type == "lead") & (Task.related_entity_id == lead.id)).order_by(Task.due_date.asc()).all()
    if pipeline_ids:
        pipeline_tasks = db.query(Task).filter((Task.related_entity_type == "pipeline") & (Task.related_entity_id.in_(pipeline_ids))).all()
        tasks.extend(pipeline_tasks)
    if team_id is not None:
        tasks = [task for task in tasks if task.team_id in {None, team_id}]
    tasks = _dedupe_by_id(tasks, lambda item: item.id)

    events = db.query(AssistantCalendarEvent).filter((AssistantCalendarEvent.related_entity_type == "lead") & (AssistantCalendarEvent.related_entity_id == lead.id)).order_by(AssistantCalendarEvent.starts_at.asc()).all()
    if pipeline_ids:
        pipeline_events = db.query(AssistantCalendarEvent).filter((AssistantCalendarEvent.related_entity_type == "pipeline") & (AssistantCalendarEvent.related_entity_id.in_(pipeline_ids))).all()
        events.extend(pipeline_events)
    if team_id is not None:
        events = [event for event in events if event.team_id in {None, team_id}]
    events = _dedupe_by_id(events, lambda item: item.id)

    notes_query = db.query(LeadNote).filter(LeadNote.lead_id == lead.id)
    if team_id is not None:
        notes_query = notes_query.filter(LeadNote.team_id.in_([team_id, None]))
    notes = notes_query.order_by(LeadNote.created_at.asc()).all()
    interactions = db.query(LeadInteraction).filter(LeadInteraction.lead_id == lead.id).order_by(LeadInteraction.created_at.asc()).all()
    document_records = _lead_document_records(db, lead)

    signature = _analysis_signature(lead, tasks, events, notes, interactions, pipeline_items, document_records)
    cache_key = (team_id, lead.id)
    now = _utcnow()
    cached = _TIMELINE_CACHE.get(cache_key)
    if cached and cached[0] == signature and cached[1] > now:
        return cached[2]

    document_analyses: list[tuple[DealDocumentSnapshot, datetime | None]] = []
    for document_id, _, uploaded_at, _ in document_records:
        try:
            analysis = analyze_document_intelligence(
                db,
                document_id=document_id,
                query="Summarize this document for deal timeline, deadlines, and follow-up tracking.",
                related_entity_type="lead",
                related_entity_id=lead.id,
            )
        except Exception:
            continue
        document_analyses.append((_document_snapshot(analysis, uploaded_at), uploaded_at))

    timeline = sorted(_build_timeline_items(lead, tasks, events, notes, interactions, pipeline_items, document_analyses, now), key=_timeline_sort_key)
    missing_actions = detect_missing_actions(lead, tasks, events, interactions, pipeline_items, document_analyses, timeline, now)
    risks = compute_deal_risks(lead, tasks, pipeline_items, timeline, missing_actions, document_analyses, now)
    next_best_actions = compute_next_best_actions(lead, risks, missing_actions, timeline)
    milestones = tuple(_build_milestones(lead, pipeline_items, document_analyses, timeline))
    documents = tuple(snapshot for snapshot, _ in document_analyses)
    summary = _build_summary(lead, pipeline_items, timeline, risks, missing_actions, documents)
    bundle = DealTimelineBundle(
        lead_id=lead.id,
        summary=summary,
        timeline=tuple(timeline),
        milestones=milestones,
        risks=risks,
        missing_actions=missing_actions,
        next_best_actions=next_best_actions,
        documents=documents,
        generated_at=_iso(now) or "",
    )
    _TIMELINE_CACHE[cache_key] = (signature, now + _CACHE_TTL, bundle)
    return bundle


def serialize_deal_timeline(bundle: DealTimelineBundle) -> dict[str, Any]:
    return {
        "type": "deal_timeline",
        "lead_id": bundle.lead_id,
        "summary": {
            "lead_id": bundle.summary.lead_id,
            "lead_name": bundle.summary.lead_name,
            "stage": bundle.summary.stage,
            "headline": bundle.summary.headline,
            "next_up_title": bundle.summary.next_up_title,
            "next_up_date": bundle.summary.next_up_date,
            "upcoming_count": bundle.summary.upcoming_count,
            "overdue_count": bundle.summary.overdue_count,
            "risk_count": bundle.summary.risk_count,
            "missing_action_count": bundle.summary.missing_action_count,
            "last_activity_at": bundle.summary.last_activity_at,
            "document_count": bundle.summary.document_count,
        },
        "timeline": [
            {
                "id": item.id,
                "type": item.type,
                "title": item.title,
                "date": item.date,
                "status": item.status,
                "source": item.source,
                "related_entity_type": item.related_entity_type,
                "related_entity_id": item.related_entity_id,
                "importance": item.importance,
                "description": item.description,
                "metadata": item.metadata,
            }
            for item in bundle.timeline
        ],
        "milestones": [
            {
                "id": item.id,
                "label": item.label,
                "status": item.status,
                "date": item.date,
                "source": item.source,
                "details": item.details,
            }
            for item in bundle.milestones
        ],
        "risks": [
            {
                "id": item.id,
                "severity": item.severity,
                "title": item.title,
                "description": item.description,
                "reason": item.reason,
                "suggested_action": item.suggested_action,
                "suggested_prompt": item.suggested_prompt,
                "related_entity_type": item.related_entity_type,
                "related_entity_id": item.related_entity_id,
            }
            for item in bundle.risks
        ],
        "missing_actions": [
            {
                "id": item.id,
                "title": item.title,
                "description": item.description,
                "reason": item.reason,
                "severity": item.severity,
                "preferred_action_kind": item.preferred_action_kind,
                "suggested_prompt": item.suggested_prompt,
                "due_date": item.due_date,
                "related_entity_type": item.related_entity_type,
                "related_entity_id": item.related_entity_id,
            }
            for item in bundle.missing_actions
        ],
        "next_best_actions": [
            {
                "id": item.id,
                "title": item.title,
                "rationale": item.rationale,
                "priority": item.priority,
                "kind": item.kind,
                "suggested_prompt": item.suggested_prompt,
                "due_date": item.due_date,
                "source": item.source,
                "related_entity_type": item.related_entity_type,
                "related_entity_id": item.related_entity_id,
            }
            for item in bundle.next_best_actions
        ],
        "documents": [
            {
                "document_id": item.document_id,
                "filename": item.filename,
                "uploaded_at": item.uploaded_at,
                "document_type": item.document_type,
                "document_type_label": item.document_type_label,
                "summary": item.summary,
                "deadlines": list(item.deadlines),
                "action_items": list(item.action_items),
                "ocr_required": item.ocr_required,
            }
            for item in bundle.documents
        ],
        "generated_at": bundle.generated_at,
    }


def build_deal_timeline_answer(bundle: DealTimelineBundle, *, query: str) -> str:
    normalized = query.lower()
    asks_risk = any(term in normalized for term in ("risk", "at risk", "blocked", "problem", "issue"))
    asks_missing = any(term in normalized for term in ("what is missing", "what's missing", "what have i not done yet", "not done yet", "what is untracked"))
    asks_next = any(term in normalized for term in ("what should i do next", "what should we do next", "next step", "next move")) and not asks_missing
    asks_deadlines = any(term in normalized for term in ("coming up", "deadline", "deadlines", "closing", "contingenc", "key dates"))
    lines = [bundle.summary.headline]
    upcoming_deadlines = [
        item for item in bundle.timeline if item.type == "deadline" and item.status in {"upcoming", "overdue"}
    ]
    if asks_risk:
        if bundle.risks:
            lines.append("Top risks right now:")
            for risk in bundle.risks[:3]:
                lines.append(f"- {risk.title}: {risk.description}")
        else:
            lines.append("I do not see a high-signal risk alert right now.")
        if bundle.missing_actions:
            lines.append("Coverage gaps to close:")
            for item in bundle.missing_actions[:3]:
                lines.append(f"- {item.title}: {item.description}")
        if bundle.next_best_actions:
            lines.append("Best next moves:")
            for action in bundle.next_best_actions[:2]:
                lines.append(f"- {action.title}: {action.rationale}")
    elif asks_missing:
        if bundle.missing_actions:
            lines.append("What still looks untracked:")
            for item in bundle.missing_actions[:4]:
                lines.append(f"- {item.title}: {item.description}")
        else:
            lines.append("I do not see an obvious missing action right now.")
        if bundle.next_best_actions:
            lines.append("Best next moves:")
            for action in bundle.next_best_actions[:2]:
                lines.append(f"- {action.title}: {action.rationale}")
    elif asks_next:
        if bundle.summary.next_up_title:
            lines.append(f"Coming up next: {bundle.summary.next_up_title}{f' on {bundle.summary.next_up_date}' if bundle.summary.next_up_date else ''}.")
        if bundle.next_best_actions:
            lines.append("Recommended next moves:")
            for action in bundle.next_best_actions[:3]:
                lines.append(f"- {action.title}: {action.rationale}")
        elif bundle.missing_actions:
            lines.append("What still looks untracked:")
            for item in bundle.missing_actions[:3]:
                lines.append(f"- {item.title}: {item.description}")
    elif asks_deadlines:
        if upcoming_deadlines:
            lines.append("Key upcoming dates:")
            for item in upcoming_deadlines[:4]:
                lines.append(f"- {item.title}: {item.date or 'Date not clear yet'}")
        else:
            lines.append("I do not see a near-term document-backed deadline in the current record.")
        if bundle.milestones:
            lines.append("Milestones in motion:")
            for item in bundle.milestones[:3]:
                lines.append(f"- {item.label}{f' on {item.date}' if item.date else ''}")
    else:
        if bundle.summary.next_up_title:
            lines.append(f"Coming up next: {bundle.summary.next_up_title}{f' on {bundle.summary.next_up_date}' if bundle.summary.next_up_date else ''}.")
        if bundle.risks:
            lines.append("What is at risk:")
            for risk in bundle.risks[:2]:
                lines.append(f"- {risk.title}: {risk.description}")
        if bundle.missing_actions:
            lines.append("What appears to be missing:")
            for item in bundle.missing_actions[:2]:
                lines.append(f"- {item.title}: {item.description}")
        if bundle.next_best_actions:
            lines.append("Recommended next moves:")
            for action in bundle.next_best_actions[:2]:
                lines.append(f"- {action.title}: {action.rationale}")
    if any(term in normalized for term in ("deadline", "contract", "contingenc", "closing")) or bundle.documents:
        lines.append("Verify time-sensitive and contract-related items against the underlying documents. This is operational guidance, not legal advice.")
    return "\n".join(lines)
