from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.services.assistant_calendar_intents import calendar_event_title


try:
    LOCAL_TZ = ZoneInfo("America/Los_Angeles")
except ZoneInfoNotFoundError:
    LOCAL_TZ = timezone.utc
WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

OPS_PATTERN = re.compile(
    r"\b(task|tasks|remind|reschedul(?:e|ing)|complete(?:\s+the)?\s+.*task|book a call|send .*text|send .*sms|(?:send|draft|create|prepare|write) .*email|email this lead|text this lead)\b",
    flags=re.IGNORECASE,
)
EMAIL_MESSAGE_STOP_PATTERN = re.compile(
    r"\b(?:subject|re|body|about|saying|regarding|with\s+subject|with\s+message)\b",
    flags=re.IGNORECASE,
)


def _is_agenda_request(normalized: str) -> bool:
    explicit_phrases = (
        "what's on my agenda",
        "what is on my agenda",
        "agenda for today",
        "agenda today",
        "show my agenda",
        "what do i have going on",
        "what do i have this week",
        "what have i got this week",
        "what's going on this week",
        "whats going on this week",
        "what is going on this week",
        "what do i have coming up",
    )
    return any(phrase in normalized for phrase in explicit_phrases)


def _is_priority_brief_request(normalized: str) -> bool:
    explicit_phrases = (
        "what's urgent",
        "whats urgent",
        "what is urgent",
        "anything urgent",
        "urgent coming up",
        "urgent items",
        "priority items",
        "top priorities",
        "what needs attention",
        "what needs my attention",
        "what should i handle first",
        "what should i focus on",
        "what's due soon",
        "whats due soon",
        "what is due soon",
        "what's overdue",
        "whats overdue",
        "what is overdue",
        "do i owe anyone anything",
        "what's waiting on me",
        "whats waiting on me",
        "what is waiting on me",
        "what should i not miss",
    )
    if any(phrase in normalized for phrase in explicit_phrases):
        return True
    has_priority_signal = any(term in normalized for term in ("urgent", "priority", "priorities", "high priority", "overdue", "owe", "waiting"))
    has_time_or_attention_signal = any(term in normalized for term in ("coming up", "due", "today", "soon", "next", "attention", "not miss"))
    return has_priority_signal and has_time_or_attention_signal


def _today_window() -> tuple[datetime, datetime]:
    start = datetime.now(LOCAL_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


def _agenda_window(normalized: str) -> tuple[str, datetime, datetime, dict[str, Any]]:
    if "this week" in normalized or "week" in normalized:
        now = datetime.now(LOCAL_TZ)
        start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7)
        return "this week", start, end, {"due_since": start.isoformat(), "due_before": end.isoformat()}
    start, end = _today_window()
    return "today", start, end, {"due_today": True}


def is_daily_ops_request(message: str) -> bool:
    normalized = message.lower()
    return bool(
        OPS_PATTERN.search(normalized)
        or "what's on my calendar" in normalized
        or "show my tasks" in normalized
        or _is_agenda_request(normalized)
        or _is_priority_brief_request(normalized)
    )


def _extract_lead_reference(message: str) -> str | None:
    normalized = message.lower()
    if "this lead" in normalized:
        return "__context__"
    patterns = [
        r"\bsend\s+(.+?)\s+(?:a\s+)?(?:text|sms|email)\s*:",
        r"\bsend\s+(.+?)\s+(?:to|via)\s+(?:sms|email)\b",
        r"\b(?:for|with|to)\s+([A-Z][A-Za-z0-9'._-]+(?:\s+[A-Za-z0-9'._-]+){0,3})",
        r"\b(?:assign|reassign|call|text|email|meeting with|consultation with|appointment with|showing with|walkthrough with|tour with)\s+([A-Z][A-Za-z0-9'._-]+(?:\s+[A-Za-z0-9'._-]+){0,3})",
    ]
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            candidate = match.group(1).strip(" .,:-")
            candidate = re.sub(
                r"\b(today|tomorrow|morning|afternoon|evening|next week|next monday|next tuesday|next wednesday|next thursday|next friday|next saturday|next sunday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b.*$",
                "",
                candidate,
                flags=re.IGNORECASE,
            ).strip(" .,:-")
            if candidate:
                return candidate
    return None


def _extract_email_command_lead_reference(message: str) -> str | None:
    patterns = [
        rf"\b(?:send|draft|create|prepare|write)\s+(?:an?\s+)?email\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bsend\s+(?:an?\s+)?email\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bdraft\s+(?:an?\s+)?email\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bcreate\s+(?:an?\s+)?email\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bprepare\s+(?:an?\s+)?email\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bwrite\s+(?:an?\s+)?email\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bemail\s+(?:to|for)\s+(.+?)(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\b(?:send|draft|create|prepare|write)\s+(.+?)\s+(?:an?\s+)?email\b(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
        rf"\bsend\s+(.+?)\s+(?:an?\s+)?email\b(?=\s+{EMAIL_MESSAGE_STOP_PATTERN.pattern}|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if not match:
            continue
        candidate = match.group(1).strip(" .,:-")
        if candidate:
            return candidate
    return None


def _prefer_context_lead_reference(message: str, lead_reference: str | None, context: dict[str, Any]) -> str | None:
    if str(context.get("entity_type") or "") != "lead" or not context.get("entity_id"):
        return lead_reference
    normalized_message = message.lower()
    normalized_reference = (lead_reference or "").strip().lower()
    if any(re.search(rf"\b{token}\b", normalized_message) for token in ("him", "her", "them")):
        return "__context__"
    if normalized_reference in {
        "",
        "lead",
        "the lead",
        "this lead",
        "current lead",
        "contact",
        "the contact",
        "this contact",
        "current contact",
    }:
        return "__context__"
    if any(token in normalized_reference.split() for token in {"can", "you", "send", "text", "sms", "email", "message"}):
        return "__context__"
    return lead_reference


def _next_weekday(target: int, *, now: datetime, force_next: bool = False) -> datetime:
    delta = (target - now.weekday()) % 7
    if delta == 0 and force_next:
        delta = 7
    return now + timedelta(days=delta)


def _parse_time(normalized: str, *, default_hour: int = 9) -> tuple[int, int]:
    if "morning" in normalized:
        default_hour = 9
    elif "afternoon" in normalized:
        default_hour = 14
    elif "evening" in normalized:
        default_hour = 18
    match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", normalized)
    if not match:
        return default_hour, 0
    hour = int(match.group(1)) % 12
    minute = int(match.group(2) or 0)
    if match.group(3) == "pm":
        hour += 12
    return hour, minute


def parse_datetime_hint(message: str, *, default_hour: int = 9) -> datetime | None:
    normalized = message.lower()
    now = datetime.now(LOCAL_TZ)
    base: datetime | None = None
    if "tomorrow" in normalized:
        base = now + timedelta(days=1)
    elif "next week" in normalized:
        base = now + timedelta(days=7)
    elif "today" in normalized:
        base = now
    else:
        for name, index in WEEKDAYS.items():
            if f"next {name}" in normalized:
                base = _next_weekday(index, now=now, force_next=True)
                break
            if name in normalized:
                base = _next_weekday(index, now=now, force_next=False)
                break
    if base is None:
        return None
    hour, minute = _parse_time(normalized, default_hour=default_hour)
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _task_title(message: str, lead_reference: str | None) -> str:
    normalized = message.lower()
    if normalized.startswith("remind me to"):
        title = re.sub(r"^remind me to\s*", "", message, flags=re.IGNORECASE)
    elif "create a task to" in normalized:
        title = re.sub(r"^.*?create a task to\s*", "", message, flags=re.IGNORECASE)
    elif "create a follow-up task" in normalized:
        title = "Follow up" + (f" with {lead_reference}" if lead_reference and lead_reference != "__context__" else "")
    elif "add a task for this lead" in normalized or "add a task for" in normalized:
        title = re.split(r":", message, maxsplit=1)[-1] if ":" in message else message
    else:
        title = message
    title = re.split(r"\b(today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next week|next monday|next tuesday|next wednesday|next thursday|next friday|next saturday|next sunday)\b", title, maxsplit=1, flags=re.IGNORECASE)[0]
    return title.strip(" .:-")[:255] or "Follow-up task"


def _event_title(message: str, lead_reference: str | None) -> str:
    normalized = message.lower()
    if "open house" in normalized:
        return "Open house reminder"
    if "call" in normalized:
        return f"Call with {lead_reference}" if lead_reference and lead_reference != "__context__" else "Client call"
    if "showing" in normalized and (not lead_reference or lead_reference == "__context__"):
        return "Property showing"
    return calendar_event_title(normalized, lead_reference)


def _message_body(message: str, lead_reference: str | None, *, channel: str) -> tuple[str | None, str]:
    if ":" in message:
        prefix, body = message.split(":", 1)
        subject = f"Follow-up for {lead_reference}" if channel == "email" and lead_reference and lead_reference != "__context__" else None
        return subject, body.strip()
    if channel == "sms":
        body = re.sub(r"^send\s+.+?\s+(?:a\s+)?(?:text|sms)\s*:? ?", "", message, flags=re.IGNORECASE).strip()
        return None, body or "Quick follow-up from your real estate agent."
    subject_match = re.search(
        r"\b(?:subject|re)\b\s*[:\-]?\s*(.+?)(?=\s+\bbody\b|$)",
        message,
        flags=re.IGNORECASE,
    )
    subject = subject_match.group(1).strip(" .,:-") if subject_match else None
    body_match = re.search(r"\bbody\b\s*(?:[:\-]\s*)?(.+)$", message, flags=re.IGNORECASE)
    if not body_match:
        body_match = re.search(r"\b(?:with message|saying|about|regarding)\s+(.+)$", message, flags=re.IGNORECASE)
    body = body_match.group(1).strip() if body_match else re.sub(r"^send\s+.+?\s+email\s*", "", message, flags=re.IGNORECASE).strip()
    subject = subject or (f"Follow-up for {lead_reference}" if lead_reference and lead_reference != "__context__" else "RealEstateAgent AI follow-up")
    if not body:
        body = "I wanted to follow up and share the details we discussed."
    return subject, body


def build_lead_message_action_arguments(message: str, context: dict[str, Any], *, channel: str) -> dict[str, Any]:
    lead_reference = _extract_lead_reference(message)
    if channel == "email":
        email_lead_reference = _extract_email_command_lead_reference(message)
        if email_lead_reference:
            lead_reference = email_lead_reference
    if lead_reference == "__context__" and context.get("entity_type") != "lead":
        lead_reference = None
    lead_reference = _prefer_context_lead_reference(message, lead_reference, context)
    subject, body = _message_body(message, lead_reference, channel=channel)
    arguments: dict[str, Any] = {
        "lead_reference": lead_reference,
        "channel": channel,
        "body": body,
    }
    if channel == "email":
        arguments["subject"] = subject
    return arguments


def build_daily_ops_plan(message: str, context: dict[str, Any]) -> dict[str, Any] | None:
    normalized = message.lower()
    lead_reference = _extract_lead_reference(message)
    if lead_reference == "__context__" and context.get("entity_type") != "lead":
        lead_reference = None
    lead_reference = _prefer_context_lead_reference(message, lead_reference, context)

    if _is_priority_brief_request(normalized):
        return {
            "reply": "I checked your urgent and coming up priorities across the daily brief.",
            "suggested_prompts": ["Show my tasks for today", "What is on my calendar today?", "What should I handle first?"],
            "actions": [{"tool_name": "getDailyIntelligenceBrief", "arguments": {}}],
        }

    if _is_agenda_request(normalized):
        label, start_at, end_at, task_arguments = _agenda_window(normalized)
        return {
            "reply": f"Here is what you have going on {label}.",
            "suggested_prompts": ["Show my tasks for today", "What is on my calendar today?", "Any new leads?"],
            "actions": [
                {
                    "tool_name": "searchCalendarEvents",
                    "arguments": {
                        "limit": 10,
                        "start_at": start_at.isoformat(),
                        "end_at": end_at.isoformat(),
                    },
                },
                {
                    "tool_name": "listTasks",
                    "arguments": task_arguments,
                },
            ],
        }

    if "show my tasks" in normalized or "tasks for today" in normalized:
        return {
            "reply": "Here are your tasks for today.",
            "suggested_prompts": ["Mark a task complete", "Create a follow-up task", "What is on my calendar today?"],
            "actions": [{"tool_name": "listTasks", "arguments": {"due_today": True}}],
        }

    if "what's on my calendar" in normalized or "what is on my calendar" in normalized or "calendar today" in normalized:
        return {
            "reply": "Here is your calendar snapshot.",
            "suggested_prompts": ["Schedule a showing", "Move an event", "Create a reminder task"],
            "actions": [{"tool_name": "listCalendarEvents", "arguments": {}}],
        }

    if "complete" in normalized and "task" in normalized:
        task_title = "follow" if "follow-up" in normalized or "follow up" in normalized else _task_title(message, lead_reference)
        return {
            "reply": "I'm marking that task complete.",
            "suggested_prompts": ["Show my tasks for today", "Create another task"],
            "actions": [{"tool_name": "completeLeadTask", "arguments": {"lead_reference": lead_reference, "task_title": task_title}}],
        }

    if "move " in normalized and any(term in normalized for term in ("showing", "event", "call with", "meeting", "consultation", "appointment", "walkthrough", "tour")):
        starts_at = parse_datetime_hint(message, default_hour=16)
        if starts_at is None:
            return None
        return {
            "reply": "I'm updating that calendar event now.",
            "suggested_prompts": ["Open calendar", "What is on my calendar today?"],
            "actions": [{"tool_name": "rescheduleLeadEvent", "arguments": {"lead_reference": lead_reference, "title": _event_title(message, lead_reference), "starts_at": starts_at.isoformat()}}],
        }

    if "reschedule" in normalized and any(term in normalized for term in ("showing", "event", "call", "meeting", "consultation", "appointment", "walkthrough", "tour")):
        starts_at = parse_datetime_hint(message, default_hour=16)
        if starts_at is None:
            return None
        return {
            "reply": "I'm rescheduling that event now.",
            "suggested_prompts": ["Open calendar", "What is on my calendar today?"],
            "actions": [{"tool_name": "rescheduleLeadEvent", "arguments": {"lead_reference": lead_reference, "title": _event_title(message, lead_reference), "starts_at": starts_at.isoformat()}}],
        }

    if any(term in normalized for term in ("schedule", "calendar event", "showing", "book a call", "consultation", "open house")) and "reschedule" not in normalized:
        starts_at = parse_datetime_hint(message, default_hour=15 if "showing" in normalized else 10)
        if starts_at is None:
            return None
        return {
            "reply": "I'm scheduling that event now.",
            "suggested_prompts": ["Open calendar", "Create a follow-up task", "Send a text confirmation"],
            "actions": [{
                "tool_name": "createCalendarEvent",
                "arguments": {
                    "title": _event_title(message, lead_reference),
                    "starts_at": starts_at.isoformat(),
                    "ends_at": (starts_at + timedelta(hours=1)).isoformat(),
                    "description": message.strip(),
                    "lead_reference": lead_reference,
                    "related_entity_type": "lead" if lead_reference else None,
                },
            }],
        }

    if any(term in normalized for term in ("create a follow-up task", "create a task", "add a task", "remind me to")):
        due_at = parse_datetime_hint(message, default_hour=10) or (datetime.now(LOCAL_TZ) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        return {
            "reply": "I'm creating that task now.",
            "suggested_prompts": ["Open tasks", "Schedule it on the calendar", "Send a message to this lead"],
            "actions": [{
                "tool_name": "createReminder" if "remind" in normalized else "createTask",
                "arguments": {
                    "title": _task_title(message, lead_reference),
                    "due_date": due_at.isoformat(),
                    "priority": "high" if "follow-up" in normalized else "medium",
                    "notes": message.strip(),
                    "lead_reference": lead_reference,
                    "related_entity_type": "lead" if lead_reference else None,
                },
            }],
        }

    if "send" in normalized and ("text" in normalized or "sms" in normalized):
        arguments = build_lead_message_action_arguments(message, context, channel="sms")
        return {
            "reply": "I prepared that text message.",
            "suggested_prompts": ["Confirm send", "Open the lead", "Draft an email instead"],
            "actions": [{"tool_name": "sendLeadMessage", "arguments": arguments}],
        }

    email_request = (
        "proposal" not in normalized
        and "sms" not in normalized
        and "text" not in normalized
        and (
            "email this lead" in normalized
            or ("send" in normalized and "email" in normalized)
            or "draft an email" in normalized
            or "draft a email" in normalized
            or "create an email" in normalized
            or "create a email" in normalized
            or "prepare an email" in normalized
            or "prepare a email" in normalized
            or "write an email" in normalized
            or "write a email" in normalized
            or normalized.startswith("email ")
        )
    )
    if email_request:
        arguments = build_lead_message_action_arguments(message, context, channel="email")
        return {
            "reply": "I prepared that email.",
            "suggested_prompts": ["Confirm send", "Open the lead", "Schedule a follow-up"],
            "actions": [{"tool_name": "sendLeadMessage", "arguments": arguments}],
        }

    return None
