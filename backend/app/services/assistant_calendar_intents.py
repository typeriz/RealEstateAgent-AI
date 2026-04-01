from __future__ import annotations

CALENDAR_CREATE_TERMS = (
    "meeting",
    "consultation",
    "appointment",
    "call",
    "showing",
    "walkthrough",
    "tour",
)

CALENDAR_LOOKUP_TERMS = (
    "calendar",
    "meeting",
    "meetings",
    "consultation",
    "consultations",
    "event",
    "events",
    "appointment",
    "appointments",
    "call",
    "calls",
    "showing",
    "showings",
    "scheduled",
)

CALENDAR_CREATE_PHRASES = (
    "create a calendar event",
    "create calendar event",
    "create an event",
    "add to calendar",
    "put on my calendar",
    "book a meeting",
    "book meeting",
    "set up a meeting",
    "set up meeting",
    "book a consultation",
    "book consultation",
    "set up a consultation",
    "set up consultation",
)

CALENDAR_CREATE_TERM_PATTERN = r"meeting|consultation|call|showing|appointment|walkthrough|tour"
CALENDAR_LOOKUP_TERM_PATTERN = r"meeting|meetings|consultation|consultations|event|events|appointment|appointments|call|calls|showing|showings|walkthrough|walkthroughs|tour|tours"


def infer_calendar_event_kind(normalized_message: str) -> str:
    if "showing" in normalized_message:
        return "showing"
    if "consultation" in normalized_message:
        return "consultation"
    if "call" in normalized_message:
        return "call"
    if "meeting" in normalized_message:
        return "meeting"
    if "walkthrough" in normalized_message:
        return "walkthrough"
    if "tour" in normalized_message:
        return "tour"
    return "appointment"


def calendar_event_label(normalized_message: str) -> str:
    kind = infer_calendar_event_kind(normalized_message)
    if kind == "consultation":
        return "Buyer consultation"
    return {
        "showing": "Showing",
        "call": "Call",
        "meeting": "Meeting",
        "walkthrough": "Walkthrough",
        "tour": "Tour",
        "appointment": "Appointment",
    }[kind]


def calendar_event_title(normalized_message: str, lead_reference: str | None) -> str:
    label = calendar_event_label(normalized_message)
    if lead_reference and lead_reference != "__context__":
        return f"{label} with {lead_reference}"
    return label
