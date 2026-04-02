from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class AgentActionOutcome(Base):
    __tablename__ = "agent_action_outcomes"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    lead_id = Column(Integer, nullable=True, index=True)
    session_id = Column(String(64), ForeignKey("assistant_sessions.id"), nullable=True, index=True)
    message_id = Column(String(64), ForeignKey("assistant_messages.id"), nullable=True, index=True)
    action_id = Column(String(64), ForeignKey("assistant_actions.id"), nullable=True, index=True)
    run_id = Column(String(64), ForeignKey("agent_runs.id"), nullable=True, index=True)
    run_step_id = Column(String(64), ForeignKey("agent_run_steps.id"), nullable=True, index=True)
    recommendation_id = Column(String(128), nullable=True, index=True)
    action_type = Column(String(64), nullable=False, index=True)
    channel = Column(String(32), nullable=True, index=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    context_key = Column(String(255), nullable=True, index=True)
    context_snapshot = Column(JSON, default=dict)
    learning_epoch = Column(Integer, nullable=False, default=0)
    observed_resolution_seconds = Column(Integer, nullable=True)
    success_window_ends_at = Column(DateTime(timezone=True), nullable=True, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ActionFeedbackEvent(Base):
    __tablename__ = "action_feedback_events"

    id = Column(String(64), primary_key=True, index=True)
    outcome_id = Column(String(64), ForeignKey("agent_action_outcomes.id"), nullable=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    lead_id = Column(Integer, nullable=True, index=True)
    action_id = Column(String(64), ForeignKey("assistant_actions.id"), nullable=True, index=True)
    run_id = Column(String(64), ForeignKey("agent_runs.id"), nullable=True, index=True)
    run_step_id = Column(String(64), ForeignKey("agent_run_steps.id"), nullable=True, index=True)
    recommendation_id = Column(String(128), nullable=True, index=True)
    action_type = Column(String(64), nullable=False, index=True)
    context_key = Column(String(255), nullable=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    signal = Column(String(64), nullable=False, index=True)
    weight = Column(Float, nullable=False, default=0.0)
    event_metadata = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgentLearningProfile(Base):
    __tablename__ = "agent_learning_profiles"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    learning_epoch = Column(Integer, nullable=False, default=0)
    sample_count = Column(Integer, nullable=False, default=0)
    learning_enabled = Column(Boolean, nullable=False, default=True)
    aggregate_data = Column(JSON, default=dict)
    insights_payload = Column(JSON, default=dict)
    last_reconciled_at = Column(DateTime(timezone=True), nullable=True)
    reset_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LeadInteractionProfile(Base):
    __tablename__ = "lead_interaction_profiles"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    lead_id = Column(Integer, nullable=False, index=True)
    sample_count = Column(Integer, nullable=False, default=0)
    success_count = Column(Integer, nullable=False, default=0)
    neutral_count = Column(Integer, nullable=False, default=0)
    negative_count = Column(Integer, nullable=False, default=0)
    profile_payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class MessagePatternStats(Base):
    __tablename__ = "message_pattern_stats"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    channel = Column(String(32), nullable=True, index=True)
    tone_style = Column(String(64), nullable=True, index=True)
    length_bucket = Column(String(32), nullable=True, index=True)
    delay_bucket = Column(String(32), nullable=True, index=True)
    sample_count = Column(Integer, nullable=False, default=0)
    success_count = Column(Integer, nullable=False, default=0)
    neutral_count = Column(Integer, nullable=False, default=0)
    negative_count = Column(Integer, nullable=False, default=0)
    success_rate = Column(Float, nullable=False, default=0.0)
    explanation = Column(Text, nullable=True)
    last_outcome_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ActionConfidenceScore(Base):
    __tablename__ = "action_confidence_scores"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    action_type = Column(String(64), nullable=False, index=True)
    context_key = Column(String(255), nullable=False, index=True)
    sample_count = Column(Integer, nullable=False, default=0)
    success_count = Column(Integer, nullable=False, default=0)
    neutral_count = Column(Integer, nullable=False, default=0)
    negative_count = Column(Integer, nullable=False, default=0)
    success_rate = Column(Float, nullable=False, default=0.0)
    confidence_score = Column(Float, nullable=False, default=0.0)
    explanation = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
