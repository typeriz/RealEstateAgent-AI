from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AuditLogEntry(Base):
    __tablename__ = "audit_log_entries"

    id = Column(String(80), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    lead_id = Column(Integer, nullable=True, index=True)
    assigned_agent_id = Column(Integer, nullable=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    decision = Column(String(32), nullable=True)
    summary = Column(Text, nullable=False)
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
