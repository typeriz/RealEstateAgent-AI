from sqlalchemy import Column, DateTime, Integer, JSON, String
from sqlalchemy.sql import func

from .base import Base


class UsageRecord(Base):
    __tablename__ = "usage_records"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    metric_key = Column(String(64), nullable=False, index=True)
    period_start = Column(DateTime(timezone=True), nullable=False, index=True)
    period_end = Column(DateTime(timezone=True), nullable=False, index=True)
    used_count = Column(Integer, nullable=False, default=0)
    soft_limit_reached_at = Column(DateTime(timezone=True), nullable=True)
    hard_limit_reached_at = Column(DateTime(timezone=True), nullable=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
