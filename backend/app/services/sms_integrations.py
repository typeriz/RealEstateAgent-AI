from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.lead_interactions_dao import create_lead_interaction, get_interaction_by_external_id, get_interactions_for_lead, update_interaction_metadata
from app.db.leads_dao import get_all_leads, get_lead_by_id
from app.services.lead_conversion import build_conversion_snapshot, persist_conversion_snapshot


def sms_provider_status() -> dict[str, Any]:
    configured = bool(settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number)
    selected = (settings.sms_provider or "local").lower()
    return {
        "selected_provider": selected,
        "providers": [
            {
                "id": "local",
                "label": "Local preview",
                "configured": True,
                "can_send": False,
            },
            {
                "id": "twilio",
                "label": "Twilio",
                "configured": configured,
                "can_send": configured,
            },
        ],
        "message": "Use local preview by default, or configure Twilio for real SMS delivery.",
    }


def send_sms_message(*, to_phone: str, body: str, provider: str | None = None) -> dict[str, Any]:
    selected = (provider or settings.sms_provider or "local").lower()
    if selected == "twilio":
        if not settings.twilio_account_sid or not settings.twilio_auth_token or not settings.twilio_phone_number:
            raise HTTPException(status_code=409, detail="Twilio is not configured on the backend.")
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
            data={
                "To": to_phone,
                "From": settings.twilio_phone_number,
                "Body": body,
            },
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=20.0,
        )
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="Twilio could not send the SMS right now.")
        payload = response.json()
        return {
            "provider": "twilio",
            "status": payload.get("status", "queued"),
            "external_id": payload.get("sid"),
            "to_phone": to_phone,
            "body": body,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    return {
        "provider": "local",
        "status": "review_required",
        "external_id": f"local-sms-{uuid4().hex[:10]}",
        "to_phone": to_phone,
        "body": body,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def _normalize_phone(phone: str | None) -> str:
    raw = "".join(character for character in str(phone or "") if character.isdigit())
    if len(raw) > 10 and raw.startswith("1"):
        raw = raw[-10:]
    return raw


def find_lead_by_phone(db: Session, phone: str | None, *, team_id: int | None = None):
    needle = _normalize_phone(phone)
    if not needle:
        return None
    for lead in get_all_leads(db, team_id=team_id):
        if _normalize_phone(lead.phone) == needle:
            return lead
    return None


def sync_sms_timeline(
    db: Session,
    *,
    lead_id: int | None = None,
    direction: str,
    body: str,
    to_phone: str | None = None,
    from_phone: str | None = None,
    provider: str | None = None,
    external_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    team_id: int | None = None,
) -> dict[str, Any]:
    lead = get_lead_by_id(db, lead_id, team_id=team_id) if lead_id else find_lead_by_phone(db, from_phone or to_phone, team_id=team_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="No lead found for the provided phone number.")

    if direction == "outbound":
        sms_payload = send_sms_message(to_phone=to_phone or lead.phone or "", body=body, provider=provider)
        external_id = sms_payload.get("external_id")
        provider = sms_payload.get("provider")
    else:
        sms_payload = {
            "provider": provider or "webhook",
            "status": "received",
            "external_id": external_id or f"inbound-sms-{uuid4().hex[:10]}",
            "to_phone": to_phone or "",
            "body": body,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    create_lead_interaction(
        db,
        {
            "lead_id": lead.id,
            "interaction_type": "note",
            "direction": direction,
            "channel": "text",
            "content": body,
            "interaction_metadata": {
                "provider": provider or sms_payload.get("provider"),
                "external_id": external_id or sms_payload.get("external_id"),
                "delivery_status": "received" if direction == "inbound" else sms_payload.get("status"),
                "from_phone": from_phone,
                "to_phone": to_phone,
                **(metadata or {}),
            },
        },
    )

    if direction == "inbound":
        lead.last_inbound_at = datetime.now(timezone.utc)
    else:
        lead.last_contacted_at = datetime.now(timezone.utc)

    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    sms_payload["lead_id"] = lead.id
    return sms_payload


def sync_sms_status(
    db: Session,
    *,
    to_phone: str | None,
    status: str,
    provider: str | None = None,
    external_id: str | None = None,
    error_message: str | None = None,
) -> dict[str, Any]:
    lead = find_lead_by_phone(db, to_phone)
    if lead is None:
        raise HTTPException(status_code=404, detail="No lead found for the provided phone number.")

    status_label = status.replace("_", " ")
    content = f"SMS status update: {status_label}."
    if error_message:
        content += f" {error_message}"

    updated_interaction_id: int | None = None
    if external_id:
        interaction = get_interaction_by_external_id(db, external_id)
        if interaction is not None:
            updated = update_interaction_metadata(
                db,
                interaction.id,
                {
                    "delivery_status": status,
                    "delivery_updated_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": error_message,
                },
            )
            updated_interaction_id = updated.id if updated else None

    create_lead_interaction(
        db,
        {
            "lead_id": lead.id,
            "interaction_type": "note",
            "direction": "internal",
            "channel": "note",
            "content": content,
            "interaction_metadata": {
                "provider": provider or "twilio",
                "external_id": external_id,
                "status": status,
                "delivery_status": status,
                "error_message": error_message,
                "to_phone": to_phone,
                "related_interaction_id": updated_interaction_id,
            },
        },
    )
    sequence = dict(lead.follow_up_sequence or {})
    metrics = dict(sequence.get("metrics") or {})
    if status.lower() in {"failed", "undelivered"}:
        metrics["delivery_failures"] = int(metrics.get("delivery_failures", 0)) + 1
        metrics["last_outcome_summary"] = f"SMS delivery {status.lower()}."
    elif status.lower() in {"delivered", "sent"}:
        metrics["last_outcome_summary"] = f"SMS marked {status.lower()} by provider."
    if metrics:
        sequence["metrics"] = metrics
        lead.follow_up_sequence = sequence
    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    return {
        "lead_id": lead.id,
        "provider": provider or "twilio",
        "status": status,
        "external_id": external_id or f"sms-status-{uuid4().hex[:10]}",
        "to_phone": to_phone or "",
        "body": content,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
