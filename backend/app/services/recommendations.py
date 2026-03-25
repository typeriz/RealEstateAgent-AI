from __future__ import annotations

from datetime import datetime, timezone

from app.db.automation_log import append_automation_event
from app.schemas.recommendations import RecommendationResponse
from app.services.automation_governance import adjusted_escalation_delay, automation_allowed_now, load_preferences


def build_recommendations(*, leads, tasks, pipeline_items, listings, notifications, mls_watch_events=None) -> list[RecommendationResponse]:
    recommendations: list[RecommendationResponse] = []
    now = datetime.now(timezone.utc)
    preferences = load_preferences()
    escalation_delay = adjusted_escalation_delay(preferences)
    can_escalate = automation_allowed_now(now, preferences)

    for task in tasks:
        if task.status != "completed":
            due = task.due_date if getattr(task, "due_date", None) else None
            task_score = 70.0
            task_title = task.title
            task_reason = "This task is open and affects an active workflow."
            if due:
                due_aware = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
                if due_aware <= now:
                    task_score += 18.0
                    overdue_hours = max(int((now - due_aware).total_seconds() // 3600), 0)
                    if can_escalate and overdue_hours >= escalation_delay:
                        task_score += 18.0
                        task_title = f"Escalate: {task.title}"
                        task_reason = f"This task is overdue by {overdue_hours} hours and now needs escalation."
                        append_automation_event(
                            event_type="recommendation-escalated",
                            title=f"Escalated task: {task.title}",
                            summary=f"Task escalation fired after {overdue_hours} overdue hours with a {escalation_delay}-hour delay threshold.",
                            severity="warning",
                            related_entity_type=_map_entity_type(task.related_entity_type),
                            related_entity_id=task.related_entity_id,
                            action_path=_build_action_path(_map_entity_type(task.related_entity_type), task.related_entity_id),
                            dedupe_key=f"escalate-task-{task.id}",
                            dedupe_minutes=180,
                        )
                    elif overdue_hours >= escalation_delay and not can_escalate:
                        append_automation_event(
                            event_type="recommendation-held",
                            title=f"Held escalation for {task.title}",
                            summary="An overdue task crossed the escalation threshold but was held by quiet hours or weekend governance.",
                            severity="info",
                            related_entity_type=_map_entity_type(task.related_entity_type),
                            related_entity_id=task.related_entity_id,
                            action_path=_build_action_path(_map_entity_type(task.related_entity_type), task.related_entity_id),
                            dedupe_key=f"held-task-{task.id}",
                            dedupe_minutes=180,
                        )
            if task.priority == "high":
                task_score += 12.0
            recommendations.append(
                RecommendationResponse(
                    id=f"task-{task.id}",
                    title=task_title,
                    reason=task_reason,
                    priority="high" if task.priority == "high" else "medium",
                    related_entity_type=_map_entity_type(task.related_entity_type),
                    related_entity_id=task.related_entity_id,
                    cta_label="Open task",
                    action_path=_build_action_path(_map_entity_type(task.related_entity_type), task.related_entity_id),
                    score=task_score,
                )
            )

    for lead in leads:
        if getattr(lead, "computed_heat_score", None) == "hot":
            score = 88.0
            title = f"Call {lead.lead_name}"
            reason = getattr(lead, "computed_next_best_action", "Lead intent is high and should be advanced today.")
            if getattr(lead, "computed_next_best_action", "").startswith("Follow up"):
                score += 4.0
            follow_up_at = getattr(lead, "next_follow_up_at", None)
            if follow_up_at:
                follow_up_aware = follow_up_at if follow_up_at.tzinfo else follow_up_at.replace(tzinfo=timezone.utc)
                if follow_up_aware <= now:
                    overdue_hours = max(int((now - follow_up_aware).total_seconds() // 3600), 0)
                    if can_escalate and overdue_hours >= escalation_delay:
                        score += 16.0
                        title = f"Escalate follow-up for {lead.lead_name}"
                        reason = f"Lead follow-up SLA is overdue by {overdue_hours} hours."
                        append_automation_event(
                            event_type="recommendation-escalated",
                            title=f"Escalated follow-up for {lead.lead_name}",
                            summary=f"Lead follow-up crossed the {escalation_delay}-hour escalation window.",
                            severity="warning",
                            related_entity_type="lead",
                            related_entity_id=lead.id,
                            action_path=f"/leads/{lead.id}",
                            dedupe_key=f"escalate-lead-{lead.id}",
                            dedupe_minutes=180,
                        )
                    elif overdue_hours >= escalation_delay and not can_escalate:
                        append_automation_event(
                            event_type="recommendation-held",
                            title=f"Held follow-up escalation for {lead.lead_name}",
                            summary="Lead follow-up was overdue enough to escalate, but automation governance held it back.",
                            severity="info",
                            related_entity_type="lead",
                            related_entity_id=lead.id,
                            action_path=f"/leads/{lead.id}",
                            dedupe_key=f"held-lead-{lead.id}",
                            dedupe_minutes=180,
                        )
            recommendations.append(
                RecommendationResponse(
                    id=f"lead-{lead.id}",
                    title=title,
                    reason=reason,
                    priority="high",
                    related_entity_type="lead",
                    related_entity_id=lead.id,
                    cta_label="Open lead",
                    action_path=f"/leads/{lead.id}",
                    score=score,
                )
            )

    for item in pipeline_items:
        if getattr(item, "computed_probability", 1.0) < 0.5:
            score = 86.0 + max(0.0, (0.5 - getattr(item, "computed_probability", 0.5)) * 30.0)
            recommendations.append(
                RecommendationResponse(
                    id=f"deal-{item.id}",
                    title=f"Stabilize {item.title}",
                    reason="This deal is at risk and needs a concrete next step.",
                    priority="high",
                    related_entity_type="deal",
                    related_entity_id=item.id,
                    cta_label="Open pipeline",
                    action_path="/pipeline",
                    score=score,
                )
            )

    for listing in listings:
        if getattr(listing, "computed_insights", None):
            insight = listing.computed_insights[0]
            if insight.severity == "opportunity":
                recommendations.append(
                    RecommendationResponse(
                        id=f"listing-{listing.id}",
                        title=f"Review {listing.address}",
                        reason=insight.summary,
                        priority="medium",
                        related_entity_type="property",
                        related_entity_id=listing.id,
                        cta_label="Open listing",
                        action_path=f"/listings/{listing.id}",
                        score=64.0,
                    )
                )

    for notification in notifications:
        if notification.read:
            continue
        recommendations.append(
            RecommendationResponse(
                id=f"notification-{notification.id}",
                title=notification.title,
                reason=notification.message,
                priority=notification.priority,
                related_entity_type=_map_notification_type(notification.related_entity_type),
                related_entity_id=notification.related_entity_id,
                cta_label="Open alert",
                action_path=notification.action_path,
                score=notification.score + (8.0 if notification.priority == "high" else 0.0),
            )
        )

    for event in mls_watch_events or []:
        recommendations.append(
            RecommendationResponse(
                id=f"watch-event-{event['id']}",
                title=event["title"],
                reason=event["summary"],
                priority=event["priority"],
                related_entity_type="lead" if event.get("lead_id") else "property",
                related_entity_id=event.get("lead_id"),
                cta_label="Open activity",
                action_path=event.get("action_path") or "/mls",
                score=93.0 if event["priority"] == "high" else 68.0,
            )
        )

    recommendations.sort(key=lambda item: (-item.score, item.title))
    unique: list[RecommendationResponse] = []
    seen: set[str] = set()
    for item in recommendations:
        if item.id in seen:
            continue
        seen.add(item.id)
        unique.append(item)
    return unique[:6]


def _map_entity_type(value: str | None) -> str | None:
    if value == "listing":
        return "property"
    if value == "pipeline":
        return "deal"
    return value


def _map_notification_type(value: str | None) -> str | None:
    if value == "pipeline":
        return "deal"
    if value == "listing":
        return "property"
    return value


def _build_action_path(entity_type: str | None, entity_id: int | None) -> str | None:
    if entity_type == "lead" and entity_id:
        return f"/leads/{entity_id}"
    if entity_type == "property" and entity_id:
        return f"/listings/{entity_id}"
    if entity_type == "deal":
        return "/pipeline"
    return None
