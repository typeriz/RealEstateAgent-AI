from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantCalendarEvent(Base):
    __tablename__ = "assistant_calendar_events"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    related_entity_type = Column(String(64), nullable=True)
    related_entity_id = Column(Integer, nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    location = Column(String(255), nullable=True)
    status = Column(String(24), nullable=False, default="confirmed")  # confirmed, proposed, canceled, completed, no_show
    appointment_type = Column(String(64), nullable=True)  # showing, consultation, call, etc.
    proposal_metadata = Column(JSON, nullable=True)  # { "slots": [{"start": ISO, "end": ISO}], "original_query": str }
    source = Column(String(64), nullable=False, default="assistant-local")
    external_event_id = Column(String(255), nullable=True)
    route = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
