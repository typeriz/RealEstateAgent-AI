from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func
from .base import Base


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    lead_name = Column(String(200), nullable=False)
    lead_message = Column(Text, nullable=False)
    property_address = Column(String(255), nullable=False, index=True)
    agent_name = Column(String(200), nullable=False)
    team_id = Column(Integer, nullable=True, index=True)
    assigned_agent_id = Column(Integer, nullable=True, index=True)
    assigned_agent_email = Column(String(255), nullable=True, index=True)
    email = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="new")
    source = Column(String(64), nullable=False, default="website")
    budget = Column(Integer, nullable=True)
    phone = Column(String(50), nullable=True)
    preferences = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    heat_score = Column(String(32), nullable=False, default="cold")
    last_contacted_at = Column(DateTime(timezone=True), nullable=True)
    next_follow_up_at = Column(DateTime(timezone=True), nullable=True)
    last_inbound_at = Column(DateTime(timezone=True), nullable=True)

    tags = Column(JSON, default=list)
    qualification_summary = Column(JSON, default=dict)
    ai_summary = Column(Text, nullable=True)
    score_details = Column(JSON, default=dict)
    next_best_actions = Column(JSON, default=list)
    follow_up_sequence = Column(JSON, default=dict)
    appointment_intent = Column(JSON, default=dict)
    unread_count = Column(Integer, nullable=False, default=0)

    # Generated response
    reply = Column(Text, nullable=True)
    followup_drafts = Column(JSON, default=list)
    studio_events = Column(JSON, default=list)

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
