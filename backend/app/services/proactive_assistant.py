from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Union

from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.db.lead_interactions_dao import get_interactions_for_lead
from app.models.assistant_attachment import AssistantAttachment
from app.models.lead import Lead
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.schemas.recommendations import RecommendationResponse
from app.services.assistant_learning import apply_learning_to_recommendation
from app.services.lead_conversion import build_conversion_snapshot
from app.services.policy_lab import get_active_policy_runtime, score_priority_with_policy
from app.services.pipeline_scoring import compute_probability


@dataclass
class ProactiveContext:
    lead: Lead | None = None
    lead_snapshot: object | None = None
    pipeline_item: PipelineItem | None = None
    task: Task | None = None
    attachment: AssistantAttachment | None = None


def _lead_salutation_name(lead: Lead) -> str:
    full_name = (lead.lead_name or "").strip()
    if not full_name:
        return "there"
    return full_name.split()[0]


def build_proactive_recommendations(
    db: Session,
    *,
    team_id: int | None = None,
    user_id: int | None = None,
    surface: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    limit: int = 12,
) -> list[RecommendationResponse]:
    now = datetime.now(timezone.utc)
    runtime_policy = get_active_policy_runtime(db, team_id)
    lead_query = db.query(Lead)
    if team_id is not None:
        lead_query = lead_query.filter(Lead.team_id == team_id)
    leads = lead_query.order_by(Lead.updated_at.desc(), Lead.created_at.desc()).all()
    lead_ids = [lead.id for lead in leads]

    task_query = db.query(Task)
    if team_id is not None:
        team_filters = [Task.team_id == team_id]
        if lead_ids:
            team_filters.append(
                (Task.related_entity_type == "lead") & Task.related_entity_id.in_(lead_ids)
            )
        task_query = task_query.filter(or_(*team_filters))
    elif user_id is not None:
        task_query = task_query.filter(Task.owner_user_id == user_id)
    tasks = task_query.order_by(Task.due_date.asc(), Task.created_at.desc()).all()

    pipeline_query = db.query(PipelineItem)
    if team_id is not None:
        pipeline_query = pipeline_query.filter(PipelineItem.team_id == team_id)
    if lead_ids:
        pipeline_query = pipeline_query.filter(PipelineItem.lead_id.in_(lead_ids))
    else:
        pipeline_query = pipeline_query.filter(PipelineItem.id == -1)
    pipeline_items = pipeline_query.order_by(PipelineItem.updated_at.desc(), PipelineItem.created_at.desc()).all()

    attachment_query = db.query(AssistantAttachment)
    if user_id is not None:
        attachment_query = attachment_query.filter(AssistantAttachment.user_id == user_id)
    attachments = (
        attachment_query
        .order_by(AssistantAttachment.created_at.desc())
        .limit(12)
        .all()
    )

    open_tasks_by_lead: dict[int, list[Task]] = defaultdict(list)
    for task in tasks:
        if task.status != "completed" and task.related_entity_type == "lead" and task.related_entity_id:
            open_tasks_by_lead[int(task.related_entity_id)].append(task)

    recommendations: list[RecommendationResponse] = []

    for lead in leads:
        interactions = get_interactions_for_lead(db, lead.id)
        snapshot = build_conversion_snapshot(lead, interactions)
        lead_stage = lead.status or "new"
        latest_message = snapshot.conversation_messages[-1] if snapshot.conversation_messages else None
        latest_inbound = next((item for item in reversed(snapshot.conversation_messages) if item["direction"] == "inbound"), None)
        lead_tasks = open_tasks_by_lead.get(lead.id, [])

        if snapshot.reply_needed and latest_inbound:
            created_at = _parse_datetime(latest_inbound.get("created_at"))
            hours_waiting = max(int((now - created_at).total_seconds() // 3600), 0) if created_at else 0
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-lead-reply-needed-{lead.id}",
                    recommendation_type="lead_follow_up",
                    title=f"Follow up with {lead.lead_name}",
                    reason=f"No reply has gone out for {hours_waiting} hour{'s' if hours_waiting != 1 else ''}. Keep speed-to-lead momentum.",
                    priority="critical" if snapshot.score_category == "hot" or snapshot.unread_count > 1 else "high",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    entity_label=lead.lead_name,
                    cta_label="Open lead",
                    action_path=f"/leads/{lead.id}",
                    suggested_prompt=f"Draft a concise follow-up for {lead.lead_name} based on the latest inbound message.",
                    score=98.0 if snapshot.score_category == "hot" else 90.0,
                    surface_targets=["dashboard", "leads", "command_center"],
                    source_signals=[
                        f"{snapshot.unread_count} unread" if snapshot.unread_count else "reply needed",
                        f"heat {snapshot.score_category}",
                        latest_inbound.get("channel", "conversation"),
                    ],
                    confidence=0.94,
                    tool_name="sendLeadMessage",
                    tool_arguments={
                        "lead_reference": str(lead.id),
                        "body": snapshot.appointment_intent.get("suggested_message") or f"Hi {_lead_salutation_name(lead)}, I saw your message. How can I help?",
                        "channel": latest_inbound.get("channel", "sms")
                    },
                    priority_score=98.0 if snapshot.score_category == "hot" else 90.0,
                )
            )

        financing_status = (snapshot.qualification.get("financing_status") or "").strip().lower()
        if lead_stage in {"new", "contacted", "qualified", "touring"} and snapshot.score_category in {"hot", "warm"} and not financing_status:
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-lead-financing-gap-{lead.id}",
                    recommendation_type="qualification_gap",
                    title=f"Ask {lead.lead_name} about financing",
                    reason="Financing readiness is still missing. Confirming pre-approval status will improve qualification and next-step timing.",
                    priority="medium",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    entity_label=lead.lead_name,
                    cta_label="Open lead",
                    action_path=f"/leads/{lead.id}",
                    suggested_prompt=f"Draft a friendly financing-status follow-up for {lead.lead_name}.",
                    score=74.0 if snapshot.score_category == "warm" else 81.0,
                    surface_targets=["dashboard", "leads", "command_center"],
                    source_signals=["missing financing status", f"heat {snapshot.score_category}"],
                    confidence=0.88,
                    tool_name="sendLeadMessage",
                    tool_arguments={
                        "lead_reference": str(lead.id),
                        "body": f"Hi {_lead_salutation_name(lead)}, just checking in on your search. Have you already started the pre-approval process, or would you like a recommendation for a lender?",
                        "channel": "sms"
                    },
                    priority_score=81.0,
                )
            )

        timeline = (snapshot.qualification.get("timeline") or "").strip().lower()
        if lead_stage in {"new", "contacted", "qualified"} and snapshot.score_category in {"hot", "warm"} and not timeline:
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-lead-timeline-gap-{lead.id}",
                    recommendation_type="qualification_gap",
                    title=f"Clarify {lead.lead_name}'s timeline",
                    reason="Timeline is still unclear. Pinning down move timing will improve urgency scoring and follow-up sequencing.",
                    priority="medium",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    entity_label=lead.lead_name,
                    cta_label="Open lead",
                    action_path=f"/leads/{lead.id}",
                    suggested_prompt=f"Write a natural text asking {lead.lead_name} when they want to move.",
                    score=70.0,
                    surface_targets=["dashboard", "leads", "command_center"],
                    source_signals=["missing timeline", f"stage {lead_stage}"],
                    confidence=0.84,
                    tool_name="sendLeadMessage",
                    tool_arguments={
                        "lead_reference": str(lead.id),
                        "body": f"Hi {_lead_salutation_name(lead)}, I was reviewing your preferences. Are you looking to move in the next 30-60 days, or is your timeline more flexible?",
                        "channel": "sms"
                    },
                    priority_score=70.0,
                )
            )

        if snapshot.score_category == "hot" and not lead_tasks:
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-lead-hot-no-task-{lead.id}",
                    recommendation_type="task_gap",
                    title=f"Create a follow-up task for {lead.lead_name}",
                    reason="This lead is marked hot but no active follow-up task is attached. Add a concrete next step so nothing slips.",
                    priority="high",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    entity_label=lead.lead_name,
                    cta_label="Open lead",
                    action_path=f"/leads/{lead.id}",
                    suggested_prompt=f"Create the next best task for {lead.lead_name} based on their current buying intent.",
                    score=89.0,
                    surface_targets=["dashboard", "leads"],
                    source_signals=["hot lead", "no active task"],
                    confidence=0.92,
                    tool_name="createTask",
                    tool_arguments={
                        "title": f"Follow up with {lead.lead_name}",
                        "related_entity_type": "lead",
                        "related_entity_id": lead.id,
                        "priority": "high",
                        "due_date": (now + timedelta(days=1)).isoformat()
                    },
                    priority_score=89.0,
                )
            )

        if snapshot.appointment_intent.get("ready"):
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-lead-appointment-ready-{lead.id}",
                    recommendation_type="appointment_ready",
                    title=f"{lead.lead_name} looks ready to book",
                    reason=snapshot.appointment_intent.get("suggested_message") or "Qualification signals point to an appointment-ready lead. Move to a showing, call, or consultation.",
                    priority="high",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    entity_label=lead.lead_name,
                    cta_label="Open lead",
                    action_path=f"/leads/{lead.id}",
                    suggested_prompt=f"Draft an appointment-setting message for {lead.lead_name}.",
                    score=91.0,
                    surface_targets=["dashboard", "leads", "command_center"],
                    source_signals=["appointment ready", snapshot.appointment_intent.get("confidence", "medium")],
                    confidence=0.9,
                    tool_name="proposeAppointmentSlots",
                    tool_arguments={
                        "lead_reference": str(lead.id),
                        "appointment_type": "showing",
                        "num_slots": 3,
                        "extra_instructions": snapshot.appointment_intent.get("suggested_message") or f"Hi {_lead_salutation_name(lead)}, would you like to schedule a showing?"
                    },
                    priority_score=91.0,
                )
            )

        if latest_message and latest_message["direction"] == "inbound":
            latest_text = (latest_message.get("content") or "").lower()
            if any(term in latest_text for term in ["afford", "payment", "monthly", "pre-approval", "pre approval", "financing", "rate"]):
                recommendations.append(
                    _recommendation(
                        recommendation_id=f"proactive-lead-finance-question-{lead.id}",
                        recommendation_type="finance_question",
                        title=f"Offer a financing breakdown to {lead.lead_name}",
                        reason="The latest inbound message sounds financing-related. A quick affordability breakdown or lender-status question would move the conversation forward.",
                        priority="medium",
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                        entity_label=lead.lead_name,
                        cta_label="Open lead",
                        action_path=f"/leads/{lead.id}",
                        suggested_prompt=f"Draft a short financing overview and follow-up question for {lead.lead_name}.",
                        score=76.0,
                        surface_targets=["dashboard", "leads", "command_center"],
                        source_signals=["financing question detected", latest_message.get("channel", "message")],
                        confidence=0.82,
                        tool_name="sendLeadMessage",
                        tool_arguments={
                            "lead_reference": str(lead.id),
                            "body": f"Hi {_lead_salutation_name(lead)}, I saw you had some questions about financing. Would you like a quick breakdown of current rates and estimated monthly payments for your price point?",
                            "channel": "sms",
                        },
                        priority_score=76.0,
                    )
                )

        if lead_stage == "nurturing":
            stale_reference = _parse_datetime(lead.last_contacted_at.isoformat() if lead.last_contacted_at else None)
            if stale_reference and now - stale_reference >= timedelta(hours=72):
                hours_stale = int((now - stale_reference).total_seconds() // 3600)
                recommendations.append(
                    _recommendation(
                        recommendation_id=f"proactive-lead-nurture-stale-{lead.id}",
                        recommendation_type="nurture_stale",
                        title=f"Re-engage {lead.lead_name}",
                        reason=f"This nurture lead has been quiet for {hours_stale} hours. A calm check-in could restart momentum.",
                        priority="low",
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                        entity_label=lead.lead_name,
                        cta_label="Open lead",
                        action_path=f"/leads/{lead.id}",
                        suggested_prompt=f"Write a light re-engagement text for {lead.lead_name}.",
                        score=54.0,
                        surface_targets=["dashboard", "leads", "command_center"],
                        source_signals=["nurture stage", "stale conversation"],
                        confidence=0.72,
                        tool_name="sendLeadMessage",
                        tool_arguments={
                            "lead_reference": str(lead.id),
                            "body": f"Hi {_lead_salutation_name(lead)}, just checking in! I haven't heard from you in a bit and wanted to see if there's anything I can help with regarding your real estate search.",
                            "channel": "sms",
                        },
                        priority_score=54.0,
                    )
                )

    for task in tasks:
        if task.status == "completed" or not task.due_date:
            continue
        due = task.due_date if task.due_date.tzinfo else task.due_date.replace(tzinfo=timezone.utc)
        if due > now:
            continue
        overdue_hours = max(int((now - due).total_seconds() // 3600), 0)
        related_type, related_id, action_path = _task_target(task)
        recommendations.append(
            _recommendation(
                recommendation_id=f"proactive-task-overdue-{task.id}",
                recommendation_type="task_overdue",
                title=f"{task.title} is overdue",
                reason=f"This {task.priority} priority task is overdue by {overdue_hours} hour{'s' if overdue_hours != 1 else ''}. Clear it or move it forward now.",
                priority="critical" if task.priority == "high" else "high",
                related_entity_type=related_type,
                related_entity_id=related_id,
                entity_label=task.title,
                cta_label="Open task",
                action_path=action_path,
                score=96.0 if task.priority == "high" else 84.0,
                surface_targets=["dashboard"],
                source_signals=["overdue task", task.priority],
                confidence=0.98,
                tool_name="updateTask",
                tool_arguments={
                    "task_id": task.id,
                    "due_date": (now + timedelta(days=1)).isoformat(),
                    "notes": f"Rescheduling overdue task: {task.title}"
                },
                priority_score=96.0 if task.priority == "high" else 84.0,
            )
        )

    for item in pipeline_items:
        stage_reference = item.stage_updated_at or item.updated_at or item.created_at or now
        stage_reference = stage_reference if stage_reference.tzinfo else stage_reference.replace(tzinfo=timezone.utc)
        days_in_stage = max((now - stage_reference).days, 0)
        probability = compute_probability(
            stage=item.stage,
            days_in_stage=days_in_stage,
            has_next_action=bool(item.next_action),
            lead_heat_score=None,
            current_probability=item.probability,
        )

        if item.stage == "offer" and not item.next_action:
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-deal-offer-gap-{item.id}",
                    recommendation_type="deal_next_action_gap",
                    title=f"Offer stage is missing a next step for {item.client_name or item.title}",
                    reason="Offer-stage deals should always have a concrete follow-up. Add the next move before momentum slips.",
                    priority="high",
                    related_entity_type="deal",
                    related_entity_id=item.id,
                    entity_label=item.client_name or item.title,
                    cta_label="Open pipeline",
                    action_path="/pipeline",
                    score=88.0,
                    surface_targets=["dashboard", "pipeline"],
                    source_signals=["offer stage", "no next action"],
                    confidence=0.93,
                    tool_name="createTask",
                    tool_arguments={
                        "title": f"Plan next move for {item.client_name or item.title} (Offer Stage)",
                        "related_entity_type": "pipeline",
                        "related_entity_id": item.id,
                        "priority": "high",
                        "due_date": (now + timedelta(hours=2)).isoformat(),
                        "notes": "Offer-stage deals should always have a concrete follow-up."
                    },
                    priority_score=88.0,
                )
            )

        if item.stage == "showing" and days_in_stage >= 1 and not item.next_action:
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-deal-showing-recap-{item.id}",
                    recommendation_type="showing_follow_up",
                    title=f"Send a recap after the showing for {item.client_name or item.title}",
                    reason="A showing already happened, but no recap or next step is logged yet. Capture feedback and keep the conversation moving.",
                    priority="medium",
                    related_entity_type="deal",
                    related_entity_id=item.id,
                    entity_label=item.client_name or item.title,
                    cta_label="Open pipeline",
                    action_path="/pipeline",
                    score=73.0,
                    surface_targets=["dashboard", "pipeline"],
                    source_signals=["showing stage", f"{days_in_stage} day in stage"],
                    confidence=0.83,
                    tool_name="sendLeadMessage",
                    tool_arguments={
                        "lead_reference": str(item.lead_id) if hasattr(item, 'lead_id') else None,
                        "body": f"Hi {item.client_name or 'there'}, I hope the showing went well! Do you have any feedback or next steps you'd like to discuss?",
                        "channel": "sms",
                    },
                    priority_score=73.0,
                )
            )

        if item.stage == "pending" and (probability < 0.5 or days_in_stage >= 10):
            recommendations.append(
                _recommendation(
                    recommendation_id=f"proactive-deal-pending-risk-{item.id}",
                    recommendation_type="deal_risk",
                    title=f"Review risk on {item.client_name or item.title}",
                    reason="This pending deal is showing elevated risk signals. Check contingencies, lender milestones, and the next protective action.",
                    priority="critical" if probability < 0.4 else "high",
                    related_entity_type="deal",
                    related_entity_id=item.id,
                    entity_label=item.client_name or item.title,
                    cta_label="Open pipeline",
                    action_path="/pipeline",
                    score=97.0 if probability < 0.4 else 86.0,
                    surface_targets=["dashboard", "pipeline"],
                    source_signals=["pending stage", f"probability {int(probability * 100)}%"],
                    confidence=0.9,
                )
            )

    for attachment in attachments:
        created_at = _parse_datetime(attachment.created_at.isoformat() if attachment.created_at else None)
        if not created_at or now - created_at > timedelta(hours=30):
            continue
        if attachment.file_kind != "pdf":
            continue
        recommendations.append(
            _recommendation(
                recommendation_id=f"proactive-document-review-{attachment.id}",
                recommendation_type="document_review",
                title=f"Review {attachment.original_filename}",
                reason=attachment.caption or "A document was uploaded recently and likely contains dates, obligations, or follow-up work that should be extracted.",
                priority="medium",
                related_entity_type="document",
                related_entity_id=None,
                entity_label=attachment.original_filename,
                cta_label="Open Command Center",
                action_path="/command-center",
                suggested_prompt=f"Review the uploaded PDF {attachment.original_filename}, summarize it, and extract the next actions.",
                score=68.0,
                surface_targets=["dashboard", "command_center"],
                source_signals=["recent PDF upload", "document review pending"],
                confidence=0.79,
                tool_name="createTask",
                tool_arguments={
                    "title": f"Review document: {attachment.original_filename}",
                    "related_entity_type": "document",
                    "related_entity_id": attachment.id,
                    "priority": "medium",
                    "due_date": (now + timedelta(hours=4)).isoformat(),
                    "notes": "Extract key dates and obligations."
                },
                priority_score=68.0,
            )
        )

    filtered = _filter_recommendations(
        recommendations,
        surface=surface,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    filtered = [
        _apply_policy_to_recommendation(item, runtime=runtime_policy)
        for item in filtered
    ]
    filtered = [
        apply_learning_to_recommendation(
            db,
            item,
            team_id=team_id,
            user_id=user_id,
        )
        for item in filtered
    ]
    filtered.sort(key=lambda item: (-item.score, item.title))
    return _cap_per_entity(filtered, limit=limit)


def _filter_recommendations(
    recommendations: Iterable[RecommendationResponse],
    *,
    surface: str | None,
    entity_type: str | None,
    entity_id: int | None,
) -> list[RecommendationResponse]:
    items: list[RecommendationResponse] = []
    for recommendation in recommendations:
        if surface and recommendation.surface_targets and surface not in recommendation.surface_targets:
            continue
        if entity_type:
            if recommendation.related_entity_type == entity_type and (entity_id is None or recommendation.related_entity_id == entity_id):
                items.append(recommendation)
                continue
            if entity_type == "lead" and recommendation.action_path == f"/leads/{entity_id}":
                items.append(recommendation)
                continue
            if entity_type == "deal" and recommendation.action_path == "/pipeline" and recommendation.related_entity_id == entity_id:
                items.append(recommendation)
                continue
            continue
        items.append(recommendation)
    return items


def _cap_per_entity(recommendations: list[RecommendationResponse], *, limit: int) -> list[RecommendationResponse]:
    unique: list[RecommendationResponse] = []
    seen: set[str] = set()
    entity_counts: dict[str, int] = defaultdict(int)
    for item in recommendations:
        if item.id in seen:
            continue
        seen.add(item.id)
        entity_key = f"{item.related_entity_type}:{item.related_entity_id}" if item.related_entity_type and item.related_entity_id else item.recommendation_type or item.id
        if entity_counts[entity_key] >= 2:
            continue
        entity_counts[entity_key] += 1
        unique.append(item)
        if len(unique) >= limit:
            break
    return unique


def _task_target(task: Task) -> tuple[str | None, int | None, str]:
    if task.related_entity_type == "lead" and task.related_entity_id:
        return "lead", int(task.related_entity_id), f"/leads/{task.related_entity_id}"
    if task.related_entity_type == "listing" and task.related_entity_id:
        return "property", int(task.related_entity_id), f"/listings/{task.related_entity_id}"
    if task.related_entity_type == "pipeline" and task.related_entity_id:
        return "deal", int(task.related_entity_id), "/pipeline"
    return "task", task.id, "/tasks"


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _recommendation(
    *,
    recommendation_id: str,
    recommendation_type: str,
    title: str,
    reason: str,
    priority: str,
    related_entity_type: str | None,
    related_entity_id: int | None,
    entity_label: str | None,
    cta_label: str | None,
    action_path: str | None,
    score: float,
    surface_targets: list[str],
    source_signals: list[str],
    suggested_prompt: str | None = None,
    confidence: float | None = None,
    tool_name: str | None = None,
    tool_arguments: dict[str, Any] | None = None,
    priority_score: float = 0.0,
) -> RecommendationResponse:
    # We extend the schema dynamically here if needed or just use the extra fields
    return RecommendationResponse(
        id=recommendation_id,
        recommendation_type=recommendation_type,
        title=title,
        reason=reason,
        priority=priority,  # type: ignore[arg-type]
        related_entity_type=related_entity_type,  # type: ignore[arg-type]
        related_entity_id=related_entity_id,
        entity_label=entity_label,
        cta_label=cta_label,
        action_path=action_path,
        score=score,
        surface_targets=surface_targets,
        source_signals=source_signals,
        suggested_prompt=suggested_prompt,
        confidence=confidence,
        tool_name=tool_name,
        tool_arguments=tool_arguments,
        priority_score=priority_score,
    )


def _apply_policy_to_recommendation(
    recommendation: RecommendationResponse,
    *,
    runtime,
) -> RecommendationResponse:
    adjusted_score = score_priority_with_policy(
        base_score=recommendation.priority_score or recommendation.score or 0.0,
        priority_kind=recommendation.recommendation_type or recommendation.tool_name,
        supporting_signals=recommendation.source_signals,
        runtime=runtime,
    )
    return recommendation.model_copy(update={"priority_score": adjusted_score, "score": adjusted_score or recommendation.score})
