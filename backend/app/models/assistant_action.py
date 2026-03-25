from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantAction(Base):
    __tablename__ = "assistant_actions"

    id = Column(String(64), primary_key=True, index=True)
    session_id = Column(String(64), ForeignKey("assistant_sessions.id"), nullable=False, index=True)
    message_id = Column(String(64), ForeignKey("assistant_messages.id"), nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    tool_name = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(24), nullable=False, default="completed")
    requires_confirmation = Column(Boolean, nullable=False, default=False)
    route = Column(String(255), nullable=True)
    entity_type = Column(String(64), nullable=True)
    entity_id = Column(String(64), nullable=True)
    input_payload = Column(JSON, default=dict)
    result_payload = Column(JSON, default=dict)
    error_message = Column(Text, nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
