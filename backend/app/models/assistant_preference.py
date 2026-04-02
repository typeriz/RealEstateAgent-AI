from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.sql import func

from .base import Base


class AssistantPreference(Base):
    __tablename__ = "assistant_preferences"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    preferred_provider = Column(String(64), nullable=True)
    preferred_model = Column(String(128), nullable=True)
    preferred_ollama_model = Column(String(128), nullable=True)
    assistant_name = Column(String(128), nullable=False, default="Ziza")
    tone_style = Column(String(128), nullable=False, default="executive, warm, concise")
    confirm_high_risk_actions = Column(Boolean, nullable=False, default=True)
    assistant_auto_mode = Column(String(16), nullable=False, default="assist")
    learning_enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
