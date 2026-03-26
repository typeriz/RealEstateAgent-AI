from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String
from sqlalchemy.sql import func

from .base import Base


class AutomationPolicy(Base):
    __tablename__ = "automation_policies"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    scope_type = Column(String(24), nullable=False, default="team")
    scope_ref = Column(String(120), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    is_default = Column(Boolean, nullable=False, default=False)
    rules = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
