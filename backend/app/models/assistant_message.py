from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id = Column(String(64), primary_key=True, index=True)
    session_id = Column(String(64), ForeignKey("assistant_sessions.id"), nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    role = Column(String(24), nullable=False)
    content = Column(Text, nullable=False)
    provider = Column(String(64), nullable=True)
    model = Column(String(128), nullable=True)
    suggested_prompts = Column(JSON, default=list)
    message_metadata = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
