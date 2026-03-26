from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.lead_interactions_dao import create_lead_interaction, get_interactions_for_lead
from app.db.leads_dao import create_lead
from app.models.lead import Lead
from app.services.lead_conversion import build_conversion_snapshot, generate_conversion_draft, persist_conversion_snapshot
from app.services.lead_sequences import build_sequence_state, get_sequence_template
from app.services.post_lead_create_workflow import run_post_lead_create_workflow


SOURCE_LABELS = {
    "zillow": "Zillow",
    "realtor": "Realtor.com",
    "facebook": "Facebook Lead Ads",
    "website": "Website Lead",
    "manual": "Manual entry",
}


def list_lead_sources() -> list[dict[str, Any]]:
    return [
        {
            "id": source_id,
            "label": label,
            "description": (
                "Inbound lead adapter ready for normalization and auto-response."
                if source_id != "manual"
                else "Manual lead intake with the same conversion workflow."
            ),
        }
        for source_id, label in SOURCE_LABELS.items()
    ]


def _string(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip() or default


def normalize_inbound_payload(source: str, payload: dict[str, Any]) -> dict[str, Any]:
    if source == "zillow":
        name = _string(payload.get("full_name") or payload.get("name"), "New Zillow Lead")
        return {
            "lead_name": name,
            "lead_message": _string(payload.get("message"), "New Zillow inquiry."),
            "property_address": _string(payload.get("property_address")),
            "agent_name": _string(payload.get("agent_name"), "Agent"),
            "email": _string(payload.get("email")) or None,
            "status": "new",
            "source": source,
            "budget": payload.get("budget"),
            "phone": _string(payload.get("phone")) or None,
            "preferences": _string(payload.get("preferences")),
            "notes": _string(payload.get("notes")),
            "last_inbound_at": datetime.now(timezone.utc),
            "unread_count": 1,
        }
    if source == "facebook":
        location = _string(payload.get("location_preference"))
        return {
            "lead_name": _string(payload.get("name"), "New Facebook Lead"),
            "lead_message": _string(payload.get("message"), f"Interested in homes around {location or 'the market'}."),
            "property_address": _string(payload.get("property_address")),
            "agent_name": _string(payload.get("agent_name"), "Agent"),
            "email": _string(payload.get("email")) or None,
            "status": "new",
            "source": source,
            "budget": payload.get("budget"),
            "phone": _string(payload.get("phone")) or None,
            "preferences": ", ".join(filter(None, [location, _string(payload.get('property_type_interest'))])),
            "notes": _string(payload.get("notes")),
            "last_inbound_at": datetime.now(timezone.utc),
            "unread_count": 1,
        }
    if source == "website":
        return {
            "lead_name": _string(payload.get("name"), "New Website Lead"),
            "lead_message": _string(payload.get("message"), "New website inquiry."),
            "property_address": _string(payload.get("property_address")),
            "agent_name": _string(payload.get("agent_name"), "Agent"),
            "email": _string(payload.get("email")) or None,
            "status": "new",
            "source": source,
            "budget": payload.get("budget"),
            "phone": _string(payload.get("phone")) or None,
            "preferences": _string(payload.get("preferences")),
            "notes": _string(payload.get("notes")),
            "last_inbound_at": datetime.now(timezone.utc),
            "unread_count": 1,
        }
    return {
        "lead_name": _string(payload.get("name"), "Manual Lead"),
        "lead_message": _string(payload.get("lead_message"), "New manual lead entry."),
        "property_address": _string(payload.get("property_address")),
        "agent_name": _string(payload.get("agent_name"), "Agent"),
        "email": _string(payload.get("email")) or None,
        "status": _string(payload.get("status"), "new"),
        "source": source or "manual",
        "budget": payload.get("budget"),
        "phone": _string(payload.get("phone")) or None,
        "preferences": _string(payload.get("preferences")),
        "notes": _string(payload.get("notes")),
        "last_inbound_at": datetime.now(timezone.utc),
        "unread_count": 1,
    }


def ingest_inbound_lead(
    db: Session,
    *,
    source: str,
    payload: dict[str, Any],
    sequence_template_id: str | None,
) -> Lead:
    normalized = normalize_inbound_payload(source, payload)
    lead = create_lead(db, normalized)
    create_lead_interaction(
        db,
        {
            "lead_id": lead.id,
            "interaction_type": "email" if lead.email else "note",
            "direction": "inbound",
            "channel": "email" if lead.email else "text",
            "content": lead.lead_message or "Inbound lead created.",
            "interaction_metadata": {"source": source},
        },
    )
    interactions = get_interactions_for_lead(db, lead.id)
    snapshot = build_conversion_snapshot(lead, interactions)
    if sequence_template_id:
        template = get_sequence_template(db, sequence_template_id)
        if template:
            snapshot.follow_up_sequence = build_sequence_state(template, scheduled_for=datetime.now(timezone.utc))
    persist_conversion_snapshot(lead, snapshot)
    template = get_sequence_template(db, sequence_template_id) if sequence_template_id else None
    draft = generate_conversion_draft(
        lead=lead,
        snapshot=snapshot,
        channel=(template.default_channel if template else "email"),
        tone=(template.default_tone if template else "professional"),
        draft_kind="first_response",
    )
    lead.followup_drafts = [draft.model_dump()]
    db.commit()
    db.refresh(lead)
    run_post_lead_create_workflow(
        db,
        lead=lead,
        actor_context={"team_id": lead.team_id},
        ensure_sequence=False,
        ensure_first_response_draft=False,
    )
    return lead
