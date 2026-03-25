from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.notifications import NotificationResponse


def build_notifications(*, leads, tasks, pipeline_items, mls_opportunities=None, mls_watch_summaries=None, mls_watch_events=None) -> list[NotificationResponse]:
    notifications: list[NotificationResponse] = []
    now = datetime.now(timezone.utc)

    for task in tasks:
        if task.status == "completed":
            continue
        due = task.due_date
        if not due:
            continue
        due_aware = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
        if due_aware < now:
            notifications.append(
                NotificationResponse(
                    id=f"task-overdue-{task.id}",
                    type="task",
                    title="Task overdue",
                    message=f"{task.title} is overdue and needs attention.",
                    priority="high" if task.priority == "high" else "medium",
                    created_at=(task.updated_at or task.created_at or now).isoformat(),
                    read=False,
                    related_entity_type=task.related_entity_type,
                    related_entity_id=task.related_entity_id,
                    action_path=_build_task_action_path(task),
                    score=95.0 if task.priority == "high" else 82.0,
                )
            )

    for lead in leads:
        if lead.next_follow_up_at:
            follow_up = lead.next_follow_up_at if lead.next_follow_up_at.tzinfo else lead.next_follow_up_at.replace(tzinfo=timezone.utc)
            if follow_up <= now:
                notifications.append(
                    NotificationResponse(
                        id=f"lead-followup-{lead.id}",
                        type="lead",
                        title="Lead follow-up due",
                        message=f"{lead.lead_name} is due for follow-up.",
                        priority="high" if lead.status in {"touring", "offer"} else "medium",
                        created_at=(lead.updated_at or lead.created_at or now).isoformat(),
                        read=False,
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                        action_path=f"/leads/{lead.id}",
                        score=92.0 if lead.status in {"touring", "offer"} else 76.0,
                    )
                )

    for item in pipeline_items:
        if item.stage == "offer" and not item.next_action:
            notifications.append(
                NotificationResponse(
                    id=f"deal-offer-{item.id}",
                    type="deal",
                    title="Offer needs action",
                    message=f"{item.title} is in offer stage without a logged next step.",
                    priority="high",
                    created_at=(item.updated_at or item.created_at or now).isoformat(),
                    read=False,
                    related_entity_type="deal",
                    related_entity_id=item.id,
                    action_path="/pipeline",
                    score=90.0,
                )
            )

    for opportunity in mls_opportunities or []:
        previous_list_price = None
        if isinstance(opportunity.source_payload, dict):
            previous_list_price = opportunity.source_payload.get("previous_list_price")
        if previous_list_price and opportunity.list_price and opportunity.list_price < previous_list_price:
            notifications.append(
                NotificationResponse(
                    id=f"mls-price-drop-{opportunity.id}",
                    type="mls",
                    title="MLS price drop detected",
                    message=f"{opportunity.address} moved from ${previous_list_price:,.0f} to ${opportunity.list_price:,.0f}.",
                    priority="high" if opportunity.score >= 75 else "medium",
                    created_at=(opportunity.updated_at or opportunity.created_at or now).isoformat(),
                    read=False,
                    related_entity_type="property",
                    related_entity_id=opportunity.id,
                    action_path="/mls",
                    score=88.0 if opportunity.score >= 75 else 72.0,
                )
            )

        if (opportunity.attached_lead_ids or []) and opportunity.score_label == "high-fit":
            notifications.append(
                NotificationResponse(
                    id=f"mls-match-{opportunity.id}",
                    type="mls",
                    title="High-fit buyer match",
                    message=f"{opportunity.address} is attached to {len(opportunity.attached_lead_ids)} lead(s) with a high-fit score.",
                    priority="high",
                    created_at=(opportunity.updated_at or opportunity.created_at or now).isoformat(),
                    read=False,
                    related_entity_type="property",
                    related_entity_id=opportunity.id,
                    action_path="/mls",
                    score=86.0,
                )
            )

    for watch in mls_watch_summaries or []:
        if watch.high_fit_count <= 0:
            continue
        notifications.append(
            NotificationResponse(
                id=f"mls-watch-{watch.id}",
                type="mls-watch",
                title="MLS watch has buyer matches",
                message=f"{watch.name} surfaced {watch.high_fit_count} high-fit match(es).",
                priority="high" if watch.high_fit_count >= 2 else "medium",
                created_at=now.isoformat(),
                read=False,
                related_entity_type="property",
                related_entity_id=None,
                action_path="/mls",
                score=84.0 if watch.high_fit_count >= 2 else 70.0,
            )
        )

    for event in mls_watch_events or []:
        notifications.append(
            NotificationResponse(
                id=f"mls-event-{event['id']}",
                type="mls-event",
                title=event["title"],
                message=event["summary"],
                priority=event["priority"],
                created_at=event["created_at"],
                read=False,
                related_entity_type="lead" if event.get("lead_id") else "property",
                related_entity_id=event.get("lead_id"),
                action_path=event.get("action_path") or "/mls",
                score=89.0 if event["priority"] == "high" else 74.0,
            )
        )

    notifications.sort(key=lambda notification: (notification.score, notification.created_at), reverse=True)
    return notifications[:8]


def _build_task_action_path(task) -> str:
    if task.related_entity_type == "lead" and task.related_entity_id:
        return f"/leads/{task.related_entity_id}"
    if task.related_entity_type == "listing" and task.related_entity_id:
        return f"/listings/{task.related_entity_id}"
    if task.related_entity_type == "pipeline":
        return "/pipeline"
    return "/tasks"
