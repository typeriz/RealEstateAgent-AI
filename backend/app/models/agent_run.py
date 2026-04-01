from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(String(64), primary_key=True, index=True)
    session_id = Column(String(64), ForeignKey("assistant_sessions.id"), nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    status = Column(String(32), nullable=False, default="running", index=True)
    goal_type = Column(String(64), nullable=False, index=True)
    goal_text = Column(Text, nullable=False)
    mode = Column(String(16), nullable=False, default="assist")
    current_step_index = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    goal_payload = Column(JSON, default=dict)
    context_payload = Column(JSON, default=dict)
    plan_payload = Column(JSON, default=dict)
    summary_payload = Column(JSON, default=dict)
    pending_decision = Column(JSON, default=dict)
    latest_message_id = Column(String(64), ForeignKey("assistant_messages.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
