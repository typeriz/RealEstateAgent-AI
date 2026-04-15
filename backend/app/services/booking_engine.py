from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from sqlalchemy.orm import Session
from uuid import uuid4

from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.lead import Lead
from app.db import create_lead_interaction, get_lead_by_id, update_lead
from app.schemas.assistant import AppointmentStatus, AppointmentType

logger = logging.getLogger(__name__)

def propose_appointment(
    db: Session,
    *,
    lead_id: int,
    team_id: int | None,
    user_id: int | None,
    appointment_type: AppointmentType,
    title: str,
    slots: list[dict[str, str]],  # [{"start": ISO, "end": ISO}]
    description: str | None = None
) -> AssistantCalendarEvent:
    """
    Creates an appointment in 'proposed' status with multiple time options.
    """
    lead = get_lead_by_id(db, lead_id, team_id=team_id) if team_id is not None else get_lead_by_id(db, lead_id)
    if lead is None:
        raise ValueError("Lead not found for this team.")

    # Use the first slot as a placeholder for the starts_at/ends_at
    # The actual confirmation will narrow it down
    first_slot = slots[0]
    
    # Robust key extraction
    start_key = "start" if "start" in first_slot else "startTime" if "startTime" in first_slot else "starts_at" if "starts_at" in first_slot else "start"
    end_key = "end" if "end" in first_slot else "endTime" if "endTime" in first_slot else "ends_at" if "ends_at" in first_slot else "end"
    
    try:
        starts_at = datetime.fromisoformat(first_slot[start_key].replace("Z", "+00:00"))
        ends_at = datetime.fromisoformat(first_slot[end_key].replace("Z", "+00:00"))
    except (KeyError, ValueError) as e:
        logger.error(f"Failed to parse slot: {first_slot} - Error: {e}")
        # Fallback to tomorrow 10am if parsing fails
        starts_at = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        ends_at = starts_at + timedelta(hours=1)

    event = AssistantCalendarEvent(
        id=uuid4().hex,
        team_id=team_id,
        user_id=user_id,
        related_entity_type="lead",
        related_entity_id=lead.id,
        title=title,
        description=description,
        starts_at=starts_at,
        ends_at=ends_at,
        status="proposed",
        appointment_type=appointment_type,
        proposal_metadata={"slots": slots},
        source="assistant-booking-engine"
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    # Log interaction
    create_lead_interaction(
        db,
        {
            "lead_id": lead.id,
            "interaction_type": "appointment_proposal",
            "content": f"Appointment Proposed: {title} ({appointment_type})",
            "interaction_metadata": {"event_id": event.id, "slots": slots}
        }
    )

    return event

def confirm_appointment(
    db: Session,
    *,
    event_id: str,
    selected_slot_index: int = 0,
    team_id: int | None = None,
) -> AssistantCalendarEvent | None:
    """
    Moves a 'proposed' appointment to 'confirmed' status and updates the lead stage.
    """
    query = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == event_id)
    if team_id is not None:
        query = query.filter(AssistantCalendarEvent.team_id == team_id)
    event = query.first()
    if not event or event.status != "proposed":
        return None

    lead: Lead | None = None
    if event.related_entity_type == "lead" and event.related_entity_id:
        effective_team_id = team_id if team_id is not None else event.team_id
        lead = get_lead_by_id(db, event.related_entity_id, team_id=effective_team_id) if effective_team_id is not None else get_lead_by_id(db, event.related_entity_id)
        if lead is None:
            return None

    # Update slot if needed
    if event.proposal_metadata and "slots" in event.proposal_metadata:
        slots = event.proposal_metadata["slots"]
        if 0 <= selected_slot_index < len(slots):
            slot = slots[selected_slot_index]
            start_key = "start" if "start" in slot else "startTime" if "startTime" in slot else "starts_at" if "starts_at" in slot else "start"
            end_key = "end" if "end" in slot else "endTime" if "endTime" in slot else "ends_at" if "ends_at" in slot else "end"
            try:
                event.starts_at = datetime.fromisoformat(slot[start_key].replace("Z", "+00:00"))
                event.ends_at = datetime.fromisoformat(slot[end_key].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                pass

    event.status = "confirmed"
    db.commit()
    db.refresh(event)

    # Update Lead Stage
    if lead is not None:
        update_lead(db, lead.id, {"status": "appointment_set"})
        create_lead_interaction(
            db,
            {
                "lead_id": lead.id,
                "interaction_type": "appointment_confirmed",
                "content": f"Appointment Booked: {event.title}",
                "interaction_metadata": {"event_id": event.id}
            }
        )

    return event

def cancel_appointment(db: Session, event_id: str) -> bool:
    event = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == event_id).first()
    if not event:
        return False
    
    event.status = "canceled"
    db.commit()
    
    if event.related_entity_type == "lead" and event.related_entity_id:
        create_lead_interaction(
            db,
            {
                "lead_id": event.related_entity_id,
                "interaction_type": "appointment_canceled",
                "content": f"Appointment Canceled: {event.title}"
            }
        )
    return True

def list_upcoming_appointments(db: Session, team_id: int | None = None) -> list[AssistantCalendarEvent]:
    query = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.status == "confirmed")
    if team_id:
        query = query.filter(AssistantCalendarEvent.team_id == team_id)
    return query.filter(AssistantCalendarEvent.starts_at >= datetime.now(timezone.utc)).all()
