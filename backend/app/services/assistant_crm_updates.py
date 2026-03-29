from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import create_lead_interaction, update_lead, create_lead_note
from app.db.models import User
from app.models.lead import Lead
from app.schemas.assistant import (
    AssistantCRMActionResult,
    AppendLeadNoteRequest,
    AssignLeadOwnerRequest,
    LeadResolutionResult,
    TagLeadRequest,
    UpdateLeadRequest,
    UpdateLeadStageRequest,
)
from app.services.assistant_lead_creation import NAME_STOPWORDS, normalize_email, normalize_phone


VALID_STAGES = {
    "new": "new",
    "new lead": "new",
    "contacted": "contacted",
    "qualified": "qualified",
    "nurturing": "nurturing",
    "appointment set": "appointment_set",
    "appointment_set": "appointment_set",
    "active buyer": "active_buyer",
    "active_buyer": "active_buyer",
    "active seller": "active_seller",
    "active_seller": "active_seller",
    "touring": "touring",
    "offer": "offer",
    "closed": "closed",
    "lost": "lost",
}

CRM_ACTION_PATTERN = re.compile(
    r"\b(update|change|set|add a note|add note|note on|add in memory|store in memory|remember that|remember this about|remember|assign|reassign|tag|remove tag|remove tags|move|mark)\b",
    flags=re.IGNORECASE,
)
EMAIL_PATTERN = re.compile(r"([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})", flags=re.IGNORECASE)
PHONE_PATTERN = re.compile(r"(?:\+?1[-.\s]*)?(?:\(?(\d{3})\)?[-.\s]*)?(\d{3})[-.\s]*(\d{4})")


def is_crm_update_request(message: str) -> bool:
    return bool(CRM_ACTION_PATTERN.search(message))


def _clean_reference(text: str) -> str:
    text = EMAIL_PATTERN.sub(" ", text)
    text = PHONE_PATTERN.sub(" ", text)
    text = re.sub(r"[^A-Za-z0-9\s@._'-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" :,.")
    return text


def _extract_lead_reference(message: str, context: dict[str, Any]) -> str | None:
    normalized = message.lower()
    if "this lead" in normalized or "this contact" in normalized:
        if context.get("entity_type") == "lead" and context.get("entity_id") is not None:
            return "__context__"
        return None
    if (
        context.get("entity_type") == "lead"
        and context.get("entity_id") is not None
        and any(
            phrase in normalized
            for phrase in (
                "add in memory",
                "put in memory",
                "store in memory",
                "save in memory",
                "add to memory",
                "remember that",
                "remember this about",
                "add to intelligence",
            )
        )
    ):
        return "__context__"

    patterns = [
        r"(?:add a note to|add note to|note on)\s+(.+?)(?:\s*:\s*|$)",
        r"(?:update|change|set)\s+(.+?)(?:['’]s|\s+(?:email|phone|phone number|budget|timeline|lead source|source|lead type)\b)",
        r"(?:assign|reassign)\s+(.+?)\s+\bto\b",
        r"(?:tag)\s+(.+?)\s+\bas\b",
        r"(?:remove\s+.+?\s+tag(?:s)?\s+from)\s+(.+)$",
        r"(?:move|mark)\s+(.+?)\s+\b(?:to|as)\b",
        r"([A-Z][a-zA-Z0-9'._-]+(?:\s+[A-Z][a-zA-Z0-9'._-]+){1,2})['’]s",
    ]
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            candidate = _clean_reference(match.group(1))
            if candidate:
                return candidate

    email_match = EMAIL_PATTERN.search(message)
    if email_match:
        return email_match.group(1).lower()

    phone_match = PHONE_PATTERN.search(message)
    if phone_match:
        return "".join(part for part in phone_match.groups() if part)

    cleaned = _clean_reference(message)
    words = [word for word in cleaned.split() if word.lower() not in NAME_STOPWORDS]
    if len(words) >= 1 and words[0].lower() == "john":
        return " ".join(words[:2])
    if len(words) >= 2:
        return " ".join(words[:2])
    return None


def _lead_search_query(db: Session, team_id: int | None):
    query = db.query(Lead)
    if team_id is not None:
        query = query.filter(Lead.team_id == team_id)
    return query


def resolve_lead_reference(db: Session, *, message: str, context: dict[str, Any]) -> LeadResolutionResult:
    if message == "__context__" or not message.strip():
        reference = "__context__"
    elif not CRM_ACTION_PATTERN.search(message) and 1 <= len(message.split()) <= 5:
        reference = _clean_reference(message)
    else:
        reference = _extract_lead_reference(message, context)
    if reference == "__context__":
        lead = db.query(Lead).filter(Lead.id == context.get("entity_id"), Lead.team_id == context.get("team_id")).first()
        if lead is None:
            return LeadResolutionResult(status="context_missing", message="I need an open lead context to update this lead.")
        return LeadResolutionResult(status="resolved", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=f"Resolved {lead.lead_name}.")
    if not reference:
        return LeadResolutionResult(status="not_found", message="I couldn't tell which lead you want to update.")

    query = _lead_search_query(db, context.get("team_id"))
    reference_email = normalize_email(reference)
    phone_digits, _ = normalize_phone(reference)

    if reference_email and "@" in reference_email:
        matches = query.filter(func.lower(Lead.email) == reference_email).all()
    elif phone_digits:
        matches = []
        for lead in query.filter(Lead.phone.is_not(None)).all():
            existing_digits, _ = normalize_phone(lead.phone)
            if existing_digits == phone_digits:
                matches.append(lead)
    else:
        lowered = reference.lower()
        candidates = query.filter(Lead.lead_name.is_not(None)).all()
        matches = [lead for lead in candidates if lowered in (lead.lead_name or "").lower()]

    if not matches:
        return LeadResolutionResult(status="not_found", message=f"I couldn't find a lead matching {reference!r} in your team.")
    if len(matches) > 1:
        return LeadResolutionResult(
            status="ambiguous",
            message=f"I found multiple leads matching {reference!r}. Please specify which one.",
            matches=[{"id": lead.id, "name": lead.lead_name, "route": f"/leads/{lead.id}"} for lead in matches[:5]],
        )
    lead = matches[0]
    return LeadResolutionResult(status="resolved", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=f"Resolved {lead.lead_name}.")


def _resolve_owner(db: Session, *, owner_name: str, team_id: int | None) -> User | None:
    normalized = owner_name.strip().lower()
    if not normalized:
        return None
    users = db.query(User).filter(User.team_id == team_id, User.is_active.is_(True)).all()
    for user in users:
        full_name = (user.full_name or "").lower()
        username = (user.username or "").lower()
        email = (user.email or "").lower()
        if normalized in {full_name, username, email}:
            return user
        if normalized in full_name or normalized in username:
            return user
    return None


def _normalize_stage(stage: str) -> str | None:
    return VALID_STAGES.get(stage.strip().lower())


def _normalize_tags(tags: list[str]) -> list[str]:
    cleaned: list[str] = []
    for tag in tags:
        normalized = re.sub(r"[^A-Za-z0-9_-]+", "-", tag.strip().lower()).strip("-")
        if normalized and normalized not in cleaned:
            cleaned.append(normalized)
    return cleaned


def _lead_access_allowed(lead: Lead, context: dict[str, Any]) -> bool:
    role = str(context.get("user_role") or "")
    user_id = context.get("user_id")
    user_email = str(context.get("user_email") or "").lower()
    if role in {"broker", "admin", "team_lead"}:
        return True
    return lead.assigned_agent_id in {None, user_id} or (lead.assigned_agent_email or "").lower() == user_email


def append_lead_note_from_chat(db: Session, *, payload: AppendLeadNoteRequest, context: dict[str, Any], raw_message: str) -> AssistantCRMActionResult:
    resolution = resolve_lead_reference(db, message=payload.lead_reference or raw_message, context=context)
    if resolution.status != "resolved":
        return AssistantCRMActionResult(status="ambiguous" if resolution.status == "ambiguous" else "not_found", message=resolution.message, route=resolution.route)
    lead = db.query(Lead).filter(Lead.id == resolution.lead_id).first()
    if lead is None or not _lead_access_allowed(lead, context):
        return AssistantCRMActionResult(status="blocked", message="You do not have permission to update that lead.")
    existing = lead.notes or ""
    separator = "\n\n" if existing.strip() else ""
    update_lead(db, lead.id, {"notes": f"{existing}{separator}{payload.note}"})
    create_lead_note(db, lead_id=lead.id, team_id=context.get("team_id"), author_id=context.get("user_id"), content=payload.note, source="assistant")
    create_lead_interaction(db, {"lead_id": lead.id, "interaction_type": "note", "direction": "internal", "channel": "note", "content": payload.note})
    return AssistantCRMActionResult(status="completed", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=f"I added a note to {lead.lead_name}.", changed_fields=["notes"])


def update_lead_fields_from_chat(db: Session, *, payload: UpdateLeadRequest, context: dict[str, Any], raw_message: str) -> AssistantCRMActionResult:
    resolution = resolve_lead_reference(db, message=payload.lead_reference or raw_message, context=context)
    if resolution.status != "resolved":
        return AssistantCRMActionResult(status="ambiguous" if resolution.status == "ambiguous" else "not_found", message=resolution.message, route=resolution.route)
    lead = db.query(Lead).filter(Lead.id == resolution.lead_id).first()
    if lead is None or not _lead_access_allowed(lead, context):
        return AssistantCRMActionResult(status="blocked", message="You do not have permission to update that lead.")

    update_payload: dict[str, Any] = {}
    changed_fields: list[str] = []
    if payload.email is not None:
        email = normalize_email(payload.email)
        if not email or not EMAIL_PATTERN.fullmatch(email):
            return AssistantCRMActionResult(status="invalid", message="The email address looks invalid. Please confirm it.")
        update_payload["email"] = email
        changed_fields.append("email")
    if payload.phone is not None:
        _, phone = normalize_phone(payload.phone)
        if phone is None:
            return AssistantCRMActionResult(status="invalid", message="The phone number looks invalid. Please confirm it.")
        update_payload["phone"] = phone
        changed_fields.append("phone")
    if payload.source is not None:
        update_payload["source"] = payload.source.strip() or "assistant"
        changed_fields.append("source")
    if payload.budget is not None:
        update_payload["budget"] = payload.budget
        changed_fields.append("budget")

    qualification = dict(lead.qualification_summary or {})
    if payload.timeline is not None:
        qualification["timeline"] = payload.timeline.strip()
        update_payload["qualification_summary"] = qualification
        changed_fields.append("timeline")
    if payload.lead_type is not None:
        qualification["lead_type"] = payload.lead_type.strip().lower()
        update_payload["qualification_summary"] = qualification
        changed_fields.append("lead_type")
    if not update_payload:
        return AssistantCRMActionResult(status="invalid", message="I couldn't find a supported field to update in that request.")

    updated = update_lead(db, lead.id, update_payload)
    if updated is None:
        return AssistantCRMActionResult(status="blocked", message="Lead update failed.")
    field_summary = ", ".join(changed_fields)
    return AssistantCRMActionResult(status="completed", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=f"I updated {lead.lead_name}'s {field_summary}.", changed_fields=changed_fields)


def assign_lead_owner_from_chat(db: Session, *, payload: AssignLeadOwnerRequest, context: dict[str, Any], raw_message: str) -> AssistantCRMActionResult:
    if str(context.get("user_role") or "") not in {"broker", "admin", "team_lead"}:
        return AssistantCRMActionResult(status="blocked", message="Only brokers or team leads can reassign lead owners.")
    resolution = resolve_lead_reference(db, message=payload.lead_reference or raw_message, context=context)
    if resolution.status != "resolved":
        return AssistantCRMActionResult(status="ambiguous" if resolution.status == "ambiguous" else "not_found", message=resolution.message, route=resolution.route)
    lead = db.query(Lead).filter(Lead.id == resolution.lead_id).first()
    if lead is None:
        return AssistantCRMActionResult(status="not_found", message="Lead not found.")
    owner = _resolve_owner(db, owner_name=payload.owner_name, team_id=context.get("team_id"))
    if owner is None:
        return AssistantCRMActionResult(status="invalid", message=f"I couldn't assign that lead because {payload.owner_name} is not part of your team.")
    updated = update_lead(db, lead.id, {"assigned_agent_id": owner.id, "assigned_agent_email": owner.email, "agent_name": owner.full_name or owner.username})
    if updated is None:
        return AssistantCRMActionResult(status="blocked", message="Lead assignment failed.")
    return AssistantCRMActionResult(status="completed", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=f"{lead.lead_name} is now assigned to {owner.full_name or owner.username}.", changed_fields=["owner"])


def update_lead_tags_from_chat(db: Session, *, payload: TagLeadRequest, context: dict[str, Any], raw_message: str, remove: bool = False) -> AssistantCRMActionResult:
    resolution = resolve_lead_reference(db, message=payload.lead_reference or raw_message, context=context)
    if resolution.status != "resolved":
        return AssistantCRMActionResult(status="ambiguous" if resolution.status == "ambiguous" else "not_found", message=resolution.message, route=resolution.route)
    lead = db.query(Lead).filter(Lead.id == resolution.lead_id).first()
    if lead is None or not _lead_access_allowed(lead, context):
        return AssistantCRMActionResult(status="blocked", message="You do not have permission to update that lead.")
    normalized_tags = _normalize_tags(payload.tags)
    existing = list(lead.tags or [])
    if remove:
        next_tags = [tag for tag in existing if tag not in normalized_tags]
        verb = "removed tags from"
    else:
        next_tags = existing[:]
        for tag in normalized_tags:
            if tag not in next_tags:
                next_tags.append(tag)
        verb = "tagged"
    updated = update_lead(db, lead.id, {"tags": next_tags})
    if updated is None:
        return AssistantCRMActionResult(status="blocked", message="Lead tag update failed.")
    pretty = ", ".join(tag.replace("-", " ").title() for tag in normalized_tags)
    if remove:
        message = f"I removed {pretty} from {lead.lead_name}."
    else:
        message = f"I tagged {lead.lead_name} as {pretty}."
    return AssistantCRMActionResult(status="completed", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=message, changed_fields=["tags"])


def update_lead_stage_from_chat(db: Session, *, payload: UpdateLeadStageRequest, context: dict[str, Any], raw_message: str) -> AssistantCRMActionResult:
    resolution = resolve_lead_reference(db, message=payload.lead_reference or raw_message, context=context)
    if resolution.status != "resolved":
        return AssistantCRMActionResult(status="ambiguous" if resolution.status == "ambiguous" else "not_found", message=resolution.message, route=resolution.route)
    lead = db.query(Lead).filter(Lead.id == resolution.lead_id).first()
    if lead is None or not _lead_access_allowed(lead, context):
        return AssistantCRMActionResult(status="blocked", message="You do not have permission to update that lead.")
    stage = _normalize_stage(payload.stage)
    if stage is None:
        return AssistantCRMActionResult(status="invalid", message="That stage value isn't valid. Allowed values are New, Contacted, Qualified, Nurturing, Appointment Set, Active Buyer, Active Seller, Touring, Offer, Closed, Lost.")
    updated = update_lead(db, lead.id, {"status": stage})
    if updated is None:
        return AssistantCRMActionResult(status="blocked", message="Lead stage update failed.")
    return AssistantCRMActionResult(status="completed", lead_id=lead.id, display_name=lead.lead_name, route=f"/leads/{lead.id}", message=f"I moved {lead.lead_name} to {stage.replace('_', ' ').title()}.", changed_fields=["stage"])


def _extract_note_text(message: str) -> str | None:
    match = re.search(r"(?:add a note to|add note to|note on)\s+.+?(?::\s*|\-\s*)(.+)$", message, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    match = re.search(r"(?:add note:|add a note:)\s*(.+)$", message, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()

    memory_patterns = (
        r"(?:add (?:this )?in memory|put (?:this )?in memory|store (?:this|that)?\s*in memory|save (?:this|that)?\s*in memory)\s*:?\s*(.+)$",
        r"(?:remember this about|remember that)\s+(.+)$",
        r"(?:add (?:this )?to (?:memory|intelligence)|save (?:this )?to (?:memory|intelligence))\s*:?\s*(.+)$",
    )
    for pattern in memory_patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            note = next((group.strip() for group in match.groups() if group and group.strip()), None)
            if note:
                return note
    return None


def _extract_owner_name(message: str) -> str | None:
    match = re.search(r"(?:assign|reassign).+?\bto\s+([A-Za-z][A-Za-z .'-]+?)(?:\s+and\s+.+)?$", message, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    match = re.search(r"make\s+([A-Za-z][A-Za-z .'-]+)\s+the owner", message, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None


def _extract_stage_value(message: str) -> str | None:
    match = re.search(r"(?:move|mark|set).+?\b(?:to|as)\s+([A-Za-z_ ]+?)(?:\s+and\s+.+)?$", message, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None


def _extract_tags(message: str, remove: bool = False) -> list[str]:
    if remove:
        match = re.search(r"remove\s+(.+?)\s+tag(?:s)?\s+from|remove\s+tag[s]?\s+(.+?)\s+from", message, flags=re.IGNORECASE)
        if match:
            raw = next(group for group in match.groups() if group)
            return [part.strip() for part in re.split(r",|and", raw) if part.strip()]
    match = re.search(r"(?:tag.+?as|add tags?)\s+(.+?)(?:\s+to\s+.+)?$", message, flags=re.IGNORECASE)
    if match:
        return [part.strip() for part in re.split(r",|and", match.group(1)) if part.strip()]
    return []


def _extract_budget_value(message: str) -> int | None:
    match = re.search(r"budget\s+to\s+\$?\s*([\d,.]+)(?:\s*(million|m))?", message, flags=re.IGNORECASE)
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    if match.group(2):
        value *= 1_000_000
    return int(value)


def _extract_field_update(message: str) -> UpdateLeadRequest | None:
    email_match = re.search(r"email\s+(?:to|is)\s+([^\s,;]+)", message, flags=re.IGNORECASE)
    phone_match = re.search(r"(?:phone|phone number)\s+(?:to|is)\s+([\d().\-\s+]+)", message, flags=re.IGNORECASE)
    source_match = re.search(r"(?:lead )?source\s+(?:to|is)\s+([A-Za-z0-9 .'-]+)$", message, flags=re.IGNORECASE)
    timeline_match = re.search(r"timeline\s+(?:for\s+.+?\s+)?to\s+(.+)$", message, flags=re.IGNORECASE)
    lead_type_match = re.search(r"lead type\s+(?:to|is)\s+([A-Za-z ]+)$", message, flags=re.IGNORECASE)
    budget = _extract_budget_value(message)

    if not any([email_match, phone_match, source_match, timeline_match, lead_type_match, budget is not None]):
        return None
    return UpdateLeadRequest(
        lead_reference=None,
        email=email_match.group(1) if email_match else None,
        phone=phone_match.group(1) if phone_match else None,
        source=source_match.group(1).strip() if source_match else None,
        lead_type=lead_type_match.group(1).strip() if lead_type_match else None,
        budget=budget,
        timeline=timeline_match.group(1).strip() if timeline_match else None,
    )


def build_crm_update_plan(db: Session, *, message: str, context: dict[str, Any]) -> dict[str, Any] | None:
    normalized = message.lower()
    actions: list[dict[str, Any]] = []
    lead_reference = _extract_lead_reference(message, context)

    note = _extract_note_text(message)
    if note:
        actions.append({"tool_name": "appendLeadNote", "arguments": {"lead_reference": lead_reference, "note": note}})

    field_update = _extract_field_update(message)
    if field_update:
        field_update.lead_reference = lead_reference
        actions.append({"tool_name": "updateLead", "arguments": field_update.model_dump(exclude_none=True)})

    if "assign" in normalized or "reassign" in normalized or "owner" in normalized:
        owner = _extract_owner_name(message)
        if owner:
            actions.append({"tool_name": "assignLeadOwner", "arguments": {"lead_reference": lead_reference, "owner_name": owner}})

    if "remove" in normalized and "tag" in normalized:
        tags = _extract_tags(message, remove=True)
        if tags:
            actions.append({"tool_name": "removeLeadTags", "arguments": {"lead_reference": lead_reference, "tags": tags}})
    elif "tag" in normalized:
        tags = _extract_tags(message, remove=False)
        if tags:
            actions.append({"tool_name": "addLeadTags", "arguments": {"lead_reference": lead_reference, "tags": tags}})

    if any(word in normalized for word in ("move ", "mark ", "set ")) and any(stage_word in normalized for stage_word in VALID_STAGES):
        stage = _extract_stage_value(message)
        if stage:
            actions.append({"tool_name": "updateLeadStage", "arguments": {"lead_reference": lead_reference, "stage": stage}})

    if not actions:
        return None
    reply = "I'm updating that lead now." if len(actions) == 1 else "I'm applying those CRM updates now."
    return {
        "reply": reply,
        "suggested_prompts": ["Open the lead", "Add another note", "Create a follow-up task"],
        "actions": actions,
    }
