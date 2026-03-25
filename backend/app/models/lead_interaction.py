from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class LeadInteraction(Base):
    __tablename__ = "lead_interactions"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, nullable=False, index=True)
    interaction_type = Column(String(32), nullable=False, default="note")
    direction = Column(String(16), nullable=False, default="internal")
    channel = Column(String(16), nullable=False, default="note")
    content = Column(Text, nullable=False)
    interaction_metadata = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
