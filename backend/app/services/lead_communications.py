from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.services.assistant_crm_updates import resolve_lead_reference
from app.services.mail_integrations import save_email_draft, send_email_draft
from app.services.sms_integrations import sync_sms_timeline


MessageChannel = Literal["sms", "email"]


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
