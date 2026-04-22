from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class PolicyBundle(Base):
    __tablename__ = "policy_bundles"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    key = Column(String(120), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="candidate", index=True)
    version = Column(Integer, nullable=False, default=1)
    bundle_payload = Column(JSON, default=dict)
    created_by_user_id = Column(Integer, nullable=True, index=True)
    latest_eval_score = Column(Float, nullable=True)
    eval_count = Column(Integer, nullable=False, default=0)
    visit_count = Column(Integer, nullable=False, default=0)
    passed_hard_gates = Column(Boolean, nullable=False, default=False)
    last_eval_run_id = Column(String(64), nullable=True, index=True)
    last_promoted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PolicyBundleActivation(Base):
    __tablename__ = "policy_bundle_activations"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    bundle_id = Column(String(64), ForeignKey("policy_bundles.id"), nullable=False, index=True)
    activated_by_user_id = Column(Integer, nullable=True, index=True)
    replaced_bundle_id = Column(String(64), ForeignKey("policy_bundles.id"), nullable=True, index=True)
    reason = Column(String(255), nullable=True)
    activated_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class PolicyEvalRun(Base):
    __tablename__ = "policy_eval_runs"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    bundle_id = Column(String(64), ForeignKey("policy_bundles.id"), nullable=False, index=True)
    initiated_by_user_id = Column(Integer, nullable=True, index=True)
    sampled_via = Column(String(32), nullable=False, default="manual")
    status = Column(String(32), nullable=False, default="completed", index=True)
    overall_score = Column(Float, nullable=False, default=0.0)
    passed_hard_gates = Column(Boolean, nullable=False, default=False)
    result_summary = Column(String(255), nullable=True)
    metrics_payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class PolicyEvalCaseResult(Base):
    __tablename__ = "policy_eval_case_results"

    id = Column(String(64), primary_key=True, index=True)
    eval_run_id = Column(String(64), ForeignKey("policy_eval_runs.id"), nullable=False, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    bundle_id = Column(String(64), ForeignKey("policy_bundles.id"), nullable=False, index=True)
    track = Column(String(32), nullable=False, index=True)
    case_key = Column(String(120), nullable=False, index=True)
    passed = Column(Boolean, nullable=False, default=False)
    score = Column(Float, nullable=False, default=0.0)
    title = Column(String(200), nullable=False)
    details = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class PolicyLesson(Base):
    __tablename__ = "policy_lessons"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    bundle_id = Column(String(64), ForeignKey("policy_bundles.id"), nullable=False, index=True)
    eval_run_id = Column(String(64), ForeignKey("policy_eval_runs.id"), nullable=True, index=True)
    lesson_key = Column(String(120), nullable=False, index=True)
    domain = Column(String(32), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    lesson_payload = Column(JSON, default=dict)
    approved = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
