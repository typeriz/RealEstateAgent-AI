from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Literal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.schemas.generated_messages import GeneratedMessageResponse
from app.schemas.leads import LeadStudioPresetSuggestionResponse
from app.services.assistant import parse_json_payload
from app.services.assistant_crm_updates import resolve_lead_reference
from app.services.assistant_llm import configured_provider_name, fallback_provider_name, generate_json_response, model_for_provider, provider_is_configured
from app.services.mail_integrations import save_email_draft, send_email_draft
from app.services.sms_integrations import sync_sms_timeline


MessageChannel = Literal["sms", "email"]
StudioDraftKind = Literal["new_lead_intro", "right_to_represent", "simple_reply"]


def _ensure_lead_access(lead: Lead, context: dict[str, Any]) -> None:
    if lead.team_id is not None and lead.team_id != context.get("team_id"):
        raise HTTPException(status_code=404, detail="Lead not found")
    if str(context.get("user_role") or "") == "agent":
        user_id = context.get("user_id")
        user_email = str(context.get("user_email") or "").lower()
        if lead.assigned_agent_id not in {None, user_id} and (lead.assigned_agent_email or "").lower() != user_email:
            raise HTTPException(status_code=403, detail="You do not have access to this lead")


def resolve_lead_for_message(
    db: Session,
    *,
    lead_reference: str | None,
    context: dict[str, Any],
    fallback_message: str | None = None,
    lead_id: int | None = None,
) -> Lead:
    resolved_id = lead_id
    if resolved_id is None and isinstance(lead_reference, str) and lead_reference.strip().isdigit():
        resolved_id = int(lead_reference.strip())
    if resolved_id is not None:
        lead = db.query(Lead).filter(Lead.id == resolved_id).first()
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        _ensure_lead_access(lead, context)
        return lead

    message = lead_reference or fallback_message or ""
    resolution = resolve_lead_reference(db, message=message, context=context)
    if resolution.status == "ambiguous":
        raise HTTPException(status_code=409, detail=resolution.message)
    if resolution.status != "resolved" or resolution.lead_id is None:
        raise HTTPException(status_code=404, detail=resolution.message)
    lead = db.query(Lead).filter(Lead.id == resolution.lead_id).first()
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    _ensure_lead_access(lead, context)
    return lead


def send_lead_message(
    db: Session,
    *,
    lead: Lead,
    channel: MessageChannel,
    body: str,
    context: dict[str, Any],
    subject: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    message_body = body.strip()
    if len(message_body) < 2:
        raise HTTPException(status_code=400, detail="Message body is required")

    if channel == "sms":
        if not lead.phone:
            raise HTTPException(status_code=400, detail=f"{lead.lead_name} does not have a phone number.")
        sms = sync_sms_timeline(
            db,
            lead_id=lead.id,
            direction="outbound",
            to_phone=lead.phone,
            body=message_body,
            provider=provider,
            metadata={"origin": "assistant" if context.get("session_id") else "lead-thread"},
            team_id=context.get("team_id"),
        )
        return {
            "channel": "sms",
            "provider": sms["provider"],
            "status": sms["status"],
            "external_id": sms["external_id"],
            "route": f"/leads/{lead.id}",
            "lead_id": lead.id,
            "lead_name": lead.lead_name,
            "body": message_body,
            "to": lead.phone,
        }

    if not lead.email:
        raise HTTPException(status_code=400, detail=f"{lead.lead_name} does not have an email address.")
    draft = save_email_draft(
        db,
        draft_id=None,
        user_id=context.get("user_id"),
        to_email=lead.email,
        subject=(subject or f"Follow-up for {lead.lead_name}").strip(),
        body=message_body,
        tone="professional and concise",
        related_entity_type="lead",
        related_entity_id=lead.id,
    )
    sent = send_email_draft(db, draft["id"], provider=provider, user_id=context.get("user_id"))
    return {
        "channel": "email",
        "provider": sent["provider"],
        "status": "sent",
        "external_id": sent.get("external_id"),
        "route": f"/leads/{lead.id}",
        "lead_id": lead.id,
        "lead_name": lead.lead_name,
        "draft_id": draft["id"],
        "subject": draft["subject"],
        "body": message_body,
        "to": lead.email,
        "web_link": sent.get("web_link"),
    }


def generate_lead_studio_draft(
    *,
    lead: Lead,
    draft_kind: StudioDraftKind,
    tone: str,
    goal: str | None = None,
    extra_instructions: str | None = None,
) -> GeneratedMessageResponse:
    subject, fallback_body = _fallback_studio_copy(
        lead=lead,
        draft_kind=draft_kind,
        tone=tone,
        goal=goal,
        extra_instructions=extra_instructions,
    )
    ai_result = _refine_studio_copy_with_ai(
        lead=lead,
        draft_kind=draft_kind,
        tone=tone,
        goal=goal,
        extra_instructions=extra_instructions,
        fallback_subject=subject,
        fallback_body=fallback_body,
    )
    final_subject = ai_result.get("subject") if ai_result else subject
    final_body = _sanitize_studio_email_body(
        ai_result.get("body") if ai_result else fallback_body,
        goal=goal,
        extra_instructions=extra_instructions,
    )
    return GeneratedMessageResponse(
        id=f"lead-draft-{uuid4().hex[:10]}",
        type="email",
        subject=final_subject,
        body=final_body,
        tone=tone,
        channel="email",
        template=_studio_template_name(draft_kind),
        status="draft",
        metadata={
            "origin": "lead_studio",
            "studio_draft_kind": draft_kind,
            "goal": goal,
            "extra_instructions": extra_instructions,
            "lead_id": lead.id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
    )


def suggest_lead_studio_presets(*, lead: Lead) -> list[LeadStudioPresetSuggestionResponse]:
    return _heuristic_studio_presets(lead)


def refresh_lead_studio_presets_with_ai(*, lead: Lead) -> list[LeadStudioPresetSuggestionResponse]:
    suggestions = _heuristic_studio_presets(lead)
    try:
        ai_overlay = _ai_studio_preset_overlay(lead=lead, fallback=suggestions)
    except Exception:
        ai_overlay = None
    if ai_overlay:
        merged: list[LeadStudioPresetSuggestionResponse] = []
        overlay_by_id = {item.id: item for item in ai_overlay}
        for item in suggestions:
            merged.append(overlay_by_id.get(item.id, item))
        return merged
    return suggestions


def _heuristic_studio_presets(lead: Lead) -> list[LeadStudioPresetSuggestionResponse]:
    name = lead.lead_name or "this lead"
    hot = getattr(lead, "heat_score", None) == "hot"
    reply_needed = bool(getattr(lead, "reply_needed", False) or (lead.lead_message or "").strip())
    return [
        LeadStudioPresetSuggestionResponse(
            id="fast-reply",
            draft_kind="simple_reply",
            tone="urgent" if hot else "friendly",
            goal="Answer the lead naturally and move the conversation forward.",
            label="Fast reply",
            description=f"Quick response draft for {name} with momentum built in.",
            badge="Recommended" if reply_needed else "Fast path",
            preview_subject=f"Reply to {name}",
            preview_body=f"Hi {name}, I wanted to reply quickly and keep the next step moving.",
            reason="Lead activity suggests a timely response is the clearest next move.",
            ai_informed=False,
        ),
        LeadStudioPresetSuggestionResponse(
            id="new-intro",
            draft_kind="new_lead_intro",
            tone="friendly" if (lead.status or "new") == "new" else "professional",
            goal="Make a strong first impression and invite a reply.",
            label="New intro",
            description="First-touch introduction that establishes trust and direction.",
            badge="New lead" if (lead.status or "new") == "new" else "Fresh touch",
            preview_subject=f"Introduction for {name}",
            preview_body=f"Hi {name}, thanks for reaching out — I wanted to introduce myself and help with the next step.",
            reason="Useful when you need a clear first-touch email instead of a narrow reply.",
            ai_informed=False,
        ),
        LeadStudioPresetSuggestionResponse(
            id="representation",
            draft_kind="right_to_represent",
            tone="luxury" if hot else "professional",
            goal="Explain representation clearly and build confidence.",
            label="Representation pitch",
            description="Frame how you guide the client through search, negotiation, and close.",
            badge="High-conviction" if hot else "Strategic",
            preview_subject="How I can represent you through the process",
            preview_body="I can help frame search strategy, negotiation support, and the decisions that protect the client through closing.",
            reason="Useful when the client needs confidence in process, advocacy, and representation.",
            ai_informed=False,
        ),
    ]


def _ai_studio_preset_overlay(*, lead: Lead, fallback: list[LeadStudioPresetSuggestionResponse]) -> list[LeadStudioPresetSuggestionResponse] | None:
    provider = configured_provider_name().lower()
    candidates = [provider]
    fallback_provider = fallback_provider_name().lower()
    if fallback_provider not in candidates:
        candidates.append(fallback_provider)

    system_prompt = (
        "You suggest the best lead communication preset cards for a real-estate CRM drafting studio. "
        "Return JSON only as an array with exactly three objects, preserving the ids fast-reply, new-intro, and representation. "
        "Each object must contain: id, draft_kind, tone, goal, label, description, badge, preview_subject, preview_body, reason. "
        "Do not invent facts. Improve prioritization and messaging using the lead context."
    )
    user_prompt = (
        f"Lead name: {lead.lead_name}\n"
        f"Lead stage: {lead.status}\n"
        f"Heat score: {getattr(lead, 'heat_score', None)}\n"
        f"Property context: {lead.property_address}\n"
        f"Latest lead message: {lead.lead_message}\n"
        f"Notes: {lead.notes}\n"
        f"Fallback suggestions: {[item.model_dump() for item in fallback]}\n"
        "Refine the preset suggestions while preserving the same ids and valid draft_kind/tone values."
    )

    for candidate in candidates:
        if candidate == "fallback" or not provider_is_configured(candidate):
            continue
        model = model_for_provider(candidate)
        llm_result = generate_json_response(provider=candidate, model=model, system_prompt=system_prompt, user_prompt=user_prompt)
        if not llm_result:
            continue
        parsed = parse_json_payload(llm_result.content)
        if not isinstance(parsed, list):
            continue
        results: list[LeadStudioPresetSuggestionResponse] = []
        try:
            for item in parsed:
                if not isinstance(item, dict):
                    raise ValueError("preset item must be an object")
                results.append(LeadStudioPresetSuggestionResponse(**item, ai_informed=True))
        except Exception:
            continue
        if len(results) == 3:
            return results
    return None


def _studio_template_name(draft_kind: StudioDraftKind) -> str:
    mapping: dict[StudioDraftKind, str] = {
        "new_lead_intro": "lead_studio_new_lead_intro",
        "right_to_represent": "lead_studio_right_to_represent",
        "simple_reply": "lead_studio_simple_reply",
    }
    return mapping[draft_kind]


def _fallback_studio_copy(
    *,
    lead: Lead,
    draft_kind: StudioDraftKind,
    tone: str,
    goal: str | None,
    extra_instructions: str | None,
) -> tuple[str, str]:
    lead_name = lead.lead_name or "there"
    property_ref = lead.property_address or "the property"
    agent_name = lead.agent_name or "Your agent"
    stage = (lead.status or "new").replace("_", " ")

    if draft_kind == "right_to_represent":
        subject = "How I can represent you through the process"
        body = (
            f"Hi {lead_name},\n\n"
            f"I wanted to give you a clear picture of how I support clients from search through negotiation and closing. "
            f"My role is to keep the process organized, protect your position, and help you move confidently when the right opportunity appears.\n\n"
            f"If it would be helpful, I can also walk you through what representation would look like specifically for your goals around {property_ref}."
            "\n\n"
            f"Best,\n{agent_name}"
        )
        return subject, body

    if draft_kind == "simple_reply":
        latest_message = (lead.lead_message or "your note").strip()
        subject = f"Re: {property_ref}"
        body = (
            f"Hi {lead_name},\n\n"
            f"Thanks for your message about {property_ref}. I saw your note regarding \"{latest_message}\" and wanted to follow up with the clearest next step. "
            f"I can help with details, timing, disclosures, pricing context, or scheduling depending on what you need most right now."
            "\n\n"
            f"Best,\n{agent_name}"
        )
        return subject, body

    subject = "Thanks for reaching out"
    body = (
        f"Hi {lead_name},\n\n"
        f"Thanks for reaching out. I wanted to introduce myself and make it easy to take the next step regarding {property_ref}. "
        f"I can help you evaluate options, answer questions, and keep the process moving without unnecessary friction.\n\n"
        f"From what I have so far, you look to be in the {stage} stage, so I can tailor the next move accordingly."
        "\n\n"
        f"Best,\n{agent_name}"
    )
    return subject, body


_PRIVATE_STUDIO_METADATA_LINE = re.compile(
    r"^\s*(?:tone|style|goal|draft\s+goal|draft\s+kind|extra\s+instructions?|instructions?|notes?)\s*:\s*.*$",
    flags=re.IGNORECASE,
)


def _sanitize_studio_email_body(body: str, *, goal: str | None, extra_instructions: str | None) -> str:
    private_values = {
        value.strip().casefold()
        for value in (goal, extra_instructions)
        if isinstance(value, str) and value.strip()
    }
    sanitized_lines: list[str] = []
    blank_seen = False
    for raw_line in str(body or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = raw_line.strip()
        if _PRIVATE_STUDIO_METADATA_LINE.match(stripped):
            continue
        if stripped.casefold() in private_values:
            continue
        if not stripped:
            if sanitized_lines and not blank_seen:
                sanitized_lines.append("")
            blank_seen = True
            continue
        sanitized_lines.append(raw_line.rstrip())
        blank_seen = False
    return "\n".join(sanitized_lines).strip()


def _refine_studio_copy_with_ai(
    *,
    lead: Lead,
    draft_kind: StudioDraftKind,
    tone: str,
    goal: str | None,
    extra_instructions: str | None,
    fallback_subject: str,
    fallback_body: str,
) -> dict[str, str] | None:
    provider = configured_provider_name().lower()
    candidates = [provider]
    fallback_provider = fallback_provider_name().lower()
    if fallback_provider not in candidates:
        candidates.append(fallback_provider)

    system_prompt = (
        "You write polished, natural real estate lead emails. Return JSON only in the shape "
        '{"subject":"...","body":"..."}. '
        "Rules: output email only; keep it practical and human; do not fabricate facts; avoid pushy sales language; "
        "do not use markdown; keep it concise but complete; optimize for response and trust. "
        "Treat tone, goal, draft kind, and extra instructions as private drafting guidance; never include those labels or raw picker values in the email."
    )
    user_prompt = (
        f"Lead name: {lead.lead_name}\n"
        f"Lead stage: {lead.status}\n"
        f"Heat score: {getattr(lead, 'heat_score', None)}\n"
        f"Property context: {lead.property_address}\n"
        f"Latest lead message: {lead.lead_message}\n"
        f"Notes: {lead.notes}\n"
        f"Draft kind: {draft_kind}\n"
        f"Tone: {tone}\n"
        f"Goal: {goal}\n"
        f"Extra instructions: {extra_instructions}\n"
        f"Fallback subject: {fallback_subject}\n"
        f"Fallback body: {fallback_body}\n"
        "Rewrite and improve the fallback while preserving factual accuracy."
    )

    for candidate in candidates:
        if candidate == "fallback" or not provider_is_configured(candidate):
            continue
        model = model_for_provider(candidate)
        llm_result = generate_json_response(provider=candidate, model=model, system_prompt=system_prompt, user_prompt=user_prompt)
        if not llm_result:
            continue
        parsed = parse_json_payload(llm_result.content)
        if not isinstance(parsed, dict):
            continue
        subject = str(parsed.get("subject") or "").strip()
        body = str(parsed.get("body") or "").strip()
        if subject and body:
            return {"subject": subject, "body": body}
    return None
