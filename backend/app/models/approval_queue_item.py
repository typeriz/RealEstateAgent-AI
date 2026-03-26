from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class ApprovalQueueItem(Base):
    __tablename__ = "approval_queue_items"

    id = Column(String(80), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    lead_id = Column(Integer, nullable=False, index=True)
    draft_id = Column(String(80), nullable=False, index=True)
    assigned_agent_id = Column(Integer, nullable=True, index=True)
    status = Column(String(24), nullable=False, default="pending")
    priority = Column(String(16), nullable=False, default="medium")
    review_reason = Column(Text, nullable=False)
    message_preview = Column(Text, nullable=False)
    resolver_name = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)
