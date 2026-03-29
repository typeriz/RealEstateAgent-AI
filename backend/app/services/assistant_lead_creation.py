from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import create_lead, create_lead_note
from app.db.models import User
from app.models.lead import Lead
from app.schemas.assistant import CreateLeadResult, LeadCreateActionPayload, LeadDuplicateCheckResult
from app.services.orchestration_service import handle_lead_created


EMAIL_PATTERN = re.compile(r"([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})", flags=re.IGNORECASE)
PHONE_PATTERN = re.compile(r"(?:\+?1[-.\s]*)?(?:\(?(\d{3})\)?[-.\s]*)?(\d{3})[-.\s]*(\d{4})")
LEAD_INTENT_PATTERN = re.compile(
    r"\b(create|add|new|save)\b.*\b(lead|contact|prospect|buyer lead|seller lead)\b|\badd this contact to crm\b|\bsave this prospect\b",
    flags=re.IGNORECASE,
)

COMMON_SOURCES = (
    "zillow",
    "facebook lead ads",
    "facebook",
    "website",
    "referral",
    "google ads",
    "instagram",
    "open house",
    "realtor.com",
)
NAME_STOPWORDS = {
    "a",
    "an",
    "and",
    "contact",
    "crm",
    "for",
    "from",
    "lead",
    "new",
    "phone",
    "number",
    "prospect",
    "save",
    "seller",
    "source",
    "this",
    "to",
    "buyer",
    "with",
    "email",
}


def is_lead_creation_request(message: str) -> bool:
    normalized = message.strip().lower()
    if any(
        phrase in normalized
        for phrase in (
            "add a note",
            "add note",
            "note on",
            "update ",
            "change ",
            "assign ",
            "reassign ",
            "tag ",
            "remove tag",
            "remove tags",
            "move ",
            "mark ",
        )
    ):
        return False
    return bool(LEAD_INTENT_PATTERN.search(normalized))


def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    normalized = email.strip().lower()
    return normalized or None


def normalize_phone(phone: str | None) -> tuple[str | None, str | None]:
    if not phone:
        return None, None
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return None, None
    return digits, f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def _extract_email(message: str) -> str | None:
    match = EMAIL_PATTERN.search(message)
    return normalize_email(match.group(1)) if match else None


def _extract_phone(message: str) -> str | None:
    match = PHONE_PATTERN.search(message)
    if not match:
        return None
    digits = "".join(part for part in match.groups() if part)
    _, formatted = normalize_phone(digits)
    return formatted


def _extract_source(message: str) -> str | None:
    normalized = message.lower()
    from_match = re.search(r"\bfrom\s+([a-z0-9 .'-]+)", normalized)
    if from_match:
        candidate = from_match.group(1).strip(" .,")
        candidate = re.split(r"\b(email|phone|number|named|with|lead|buyer|seller|investor)\b", candidate, maxsplit=1)[0].strip(" ,.")
        if candidate:
            return candidate.title()
    for source in COMMON_SOURCES:
        if source in normalized:
            return source.title()
    return None


def _extract_lead_type(message: str) -> str | None:
    normalized = message.lower()
    if "buyer" in normalized:
        return "buyer"
    if "seller" in normalized:
        return "seller"
    if "investor" in normalized:
        return "investor"
    return None


def _strip_noise_for_name(message: str) -> str:
    cleaned = EMAIL_PATTERN.sub(" ", message)
    cleaned = PHONE_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(r"\b(create|add|new|save|lead|contact|prospect|crm|buyer|seller|investor|phone|number|email|is|from|source|named)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^A-Za-z\s'-]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _extract_name(message: str) -> str | None:
    explicit_patterns = [
        r"\bfor\s+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+){0,2})",
        r"\bnamed\s+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+){0,2})",
        r"\blead[:\s]+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+){0,2})",
    ]
    for pattern in explicit_patterns:
        match = re.search(pattern, message)
        if match:
            return match.group(1).strip()

    lowered = message.lower()
    lead_markers = ["new lead", "create a new lead for", "create lead for", "create lead", "add lead", "buyer lead for", "seller lead for"]
    for marker in lead_markers:
        if marker in lowered:
            start = lowered.index(marker) + len(marker)
            tail = message[start:]
            tail = re.split(r"\b(phone|number|email|from|source|notes?)\b", tail, maxsplit=1, flags=re.IGNORECASE)[0]
            tail = re.sub(r"[^A-Za-z\s'-]", " ", tail)
            tail = re.sub(r"\s+", " ", tail).strip(" ,.")
            if tail and tail.lower() not in NAME_STOPWORDS:
                return tail.title()

    fallback = _strip_noise_for_name(message)
    words = [word for word in fallback.split() if len(word) > 1 and word.lower() not in NAME_STOPWORDS]
    if len(words) >= 2:
        return " ".join(words[:3]).title()
    return None


def _split_name(full_name: str) -> tuple[str | None, str | None]:
    parts = [part for part in full_name.split() if part]
    if not parts:
        return None, None
    if len(parts) == 1:
        return parts[0], None
    return parts[0], " ".join(parts[1:])


def _extract_budget(message: str) -> int | None:
    patterns = (
        r"\$?\s*([\d,.]+)\s*(million|m)?\s*(?:budget|max)",
        r"(?:budget|max)\s*(?:is|of|around|about|to)?\s*\$?\s*([\d,.]+)\s*(million|m)?",
    )
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if not match:
            continue
        try:
            value = float(match.group(1).replace(",", ""))
        except ValueError:
            continue
        if match.group(2):
            value *= 1_000_000
        return int(value)
    return None


def _extract_timeline(message: str) -> str | None:
    match = re.search(r"\b(?:timeline|move|moving|buying|selling)\b[^.!\n]*", message, flags=re.IGNORECASE)
    return match.group(0).strip() if match else None


def extract_lead_payload(message: str) -> LeadCreateActionPayload:
    email = _extract_email(message)
    phone = _extract_phone(message)
    full_name = _extract_name(message) or ""
    first_name, last_name = _split_name(full_name)
    notes = message.strip()
    tags: list[str] = []
    lead_type = _extract_lead_type(message)
    if lead_type:
        tags.append(lead_type)
    return LeadCreateActionPayload(
        full_name=full_name or "Unknown Lead",
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone=phone,
        source=_extract_source(message),
        lead_type=lead_type,
        notes=notes,
        tags=tags,
        preferred_contact_method="email" if email and not phone else "phone" if phone and not email else None,
        timeline=_extract_timeline(message),
        budget=_extract_budget(message),
    )


def validate_lead_payload(payload: LeadCreateActionPayload) -> str | None:
    if not payload.full_name or len(payload.full_name.strip()) < 2 or payload.full_name == "Unknown Lead":
        return "I can create the lead, but I need at least a name."
    if payload.email and not EMAIL_PATTERN.fullmatch(payload.email):
        return "The email address looks invalid. Please confirm it."
    if payload.phone:
        _, normalized_phone = normalize_phone(payload.phone)
        if normalized_phone is None:
            return "The phone number looks invalid. Please confirm it."
    return None


def check_for_duplicate_lead(db: Session, *, team_id: int | None, email: str | None, phone: str | None) -> LeadDuplicateCheckResult:
    query = db.query(Lead)
    if team_id is not None:
        query = query.filter(Lead.team_id == team_id)

    email_value = normalize_email(email)
    if email_value:
        lead = query.filter(func.lower(Lead.email) == email_value).order_by(Lead.created_at.desc()).first()
        if lead:
            return LeadDuplicateCheckResult(
                status="duplicate_email",
                lead_id=lead.id,
                display_name=lead.lead_name,
                route=f"/leads/{lead.id}",
                reason="A lead with that email already exists.",
            )

    phone_digits, _ = normalize_phone(phone)
    if phone_digits:
        leads = query.filter(Lead.phone.is_not(None)).all()
        for lead in leads:
            existing_digits, _ = normalize_phone(lead.phone)
            if existing_digits and existing_digits == phone_digits:
                return LeadDuplicateCheckResult(
                    status="duplicate_phone",
                    lead_id=lead.id,
                    display_name=lead.lead_name,
                    route=f"/leads/{lead.id}",
                    reason="A lead with that phone number already exists.",
                )

    return LeadDuplicateCheckResult(status="clear")


def build_lead_creation_plan(db: Session, *, message: str, context: dict[str, Any]) -> dict[str, Any]:
    extracted = extract_lead_payload(message)
    validation_error = validate_lead_payload(extracted)
    if validation_error:
        return {
            "reply": validation_error,
            "suggested_prompts": [
                "Create a new lead for John Carpenter, phone 510-344-1899, email john@example.com",
                "Add lead Sarah Lee from Zillow",
                "Save this prospect with name, phone, and email",
            ],
            "actions": [],
        }

    duplicate = check_for_duplicate_lead(
        db,
        team_id=context.get("team_id"),
        email=extracted.email,
        phone=extracted.phone,
    )
    if duplicate.status != "clear":
        return {
            "reply": f"{duplicate.reason} I can open {duplicate.display_name} instead.",
            "suggested_prompts": [
                "Open that lead",
                "Add a note to the existing lead",
                "Create a follow-up task for this lead",
            ],
            "actions": [
                {
                    "tool_name": "navigateToRoute",
                    "arguments": {
                        "route": duplicate.route or "/leads",
                        "label": f"Open {duplicate.display_name or 'existing lead'}",
                    },
                }
            ],
        }

    contact_bits = [bit for bit in [extracted.phone, extracted.email] if bit]
    reply = f"I added {extracted.full_name} to your CRM."
    if contact_bits:
        reply = f"{reply} {' | '.join(contact_bits)}"
    return {
        "reply": reply,
        "suggested_prompts": [
            "Open the new lead",
            "Create a follow-up task",
            "Draft a first response",
        ],
        "actions": [
            {
                "tool_name": "createLead",
                "arguments": extracted.model_dump(),
            }
        ],
    }


def create_lead_from_assistant_action(db: Session, *, payload: LeadCreateActionPayload, context: dict[str, Any]) -> CreateLeadResult:
    validation_error = validate_lead_payload(payload)
    if validation_error:
        return CreateLeadResult(status="invalid", message=validation_error)

    email = normalize_email(payload.email)
    _, formatted_phone = normalize_phone(payload.phone)
    duplicate = check_for_duplicate_lead(
        db,
        team_id=context.get("team_id"),
        email=email,
        phone=formatted_phone,
    )
    if duplicate.status != "clear":
        return CreateLeadResult(
            status="duplicate_found",
            display_name=duplicate.display_name,
            route=duplicate.route,
            duplicate=duplicate,
            message=duplicate.reason or "A duplicate lead was found.",
        )

    actor = db.query(User).filter(User.id == context.get("user_id")).first() if context.get("user_id") else None
    lead = create_lead(
        db,
        {
            "lead_name": payload.full_name.strip(),
            "lead_message": payload.notes or "Lead created from assistant chat.",
            "property_address": "",
            "agent_name": (actor.full_name or actor.username) if actor is not None else "Agent",
            "team_id": context.get("team_id"),
            "assigned_agent_id": actor.id if actor is not None and actor.role == "agent" else None,
            "assigned_agent_email": actor.email if actor is not None and actor.role == "agent" else None,
            "email": email,
            "status": "new",
            "source": payload.source or "assistant",
            "budget": payload.budget,
            "phone": formatted_phone,
            "preferences": payload.lead_type,
            "notes": payload.notes,
            "reply": None,
        },
    )
    if payload.notes:
        create_lead_note(db, lead_id=lead.id, team_id=context.get("team_id"), author_id=context.get("user_id"), content=payload.notes, source="assistant")
    workflow = handle_lead_created(
        db,
        lead=lead,
        actor_context=context,
    )
    return CreateLeadResult(
        status="created",
        lead_id=lead.id,
        display_name=lead.lead_name,
        email=lead.email,
        phone=lead.phone,
        source=lead.source,
        lead_type=payload.lead_type,
        route=f"/leads/{lead.id}",
        message=f"Lead created: {lead.lead_name}",
        workflow_summary=list(workflow.get("summary") or []),
    )
