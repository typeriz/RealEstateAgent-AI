from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantEmailDraft(Base):
    __tablename__ = "assistant_email_drafts"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    to_email = Column(String(255), nullable=True)
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    tone = Column(String(128), nullable=True)
    status = Column(String(32), nullable=False, default="draft")
    related_entity_type = Column(String(64), nullable=True)
    related_entity_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
