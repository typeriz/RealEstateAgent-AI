from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AgentRunStep(Base):
    __tablename__ = "agent_run_steps"

    id = Column(String(64), primary_key=True, index=True)
    run_id = Column(String(64), ForeignKey("agent_runs.id"), nullable=False, index=True)
    session_id = Column(String(64), ForeignKey("assistant_sessions.id"), nullable=False, index=True)
    message_id = Column(String(64), ForeignKey("assistant_messages.id"), nullable=True, index=True)
    step_index = Column(Integer, nullable=False, index=True)
    step_type = Column(String(32), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    tool_name = Column(String(64), nullable=True)
    tool_arguments = Column(JSON, default=dict)
    result_payload = Column(JSON, default=dict)
    requires_approval = Column(Boolean, nullable=False, default=False)
    approval_action_id = Column(String(64), nullable=True, index=True)
    execution_mode = Column(String(16), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
