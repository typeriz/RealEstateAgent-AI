from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String
from sqlalchemy.sql import func

from .base import Base


class LeadSequenceTemplate(Base):
    __tablename__ = "lead_sequence_templates"

    id = Column(String(64), primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(String(500), nullable=True)
    default_channel = Column(String(16), nullable=False, default="email")
    default_tone = Column(String(32), nullable=False, default="professional")
    pause_on_reply = Column(Boolean, nullable=False, default=True)
    stages = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
