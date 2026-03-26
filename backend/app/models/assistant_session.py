from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantSession(Base):
    __tablename__ = "assistant_sessions"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    title = Column(String(255), nullable=True)
    route = Column(String(255), nullable=True)
    entity_context = Column(JSON, default=dict)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
