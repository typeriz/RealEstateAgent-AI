from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String
from sqlalchemy.sql import func

from .base import Base


class TeamSequence(Base):
    __tablename__ = "team_sequences"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=False, index=True)
    template_id = Column(String(64), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(String(500), nullable=True)
    enforced = Column(Boolean, nullable=False, default=False)
    assignment_rule = Column(String(120), nullable=True)
    config = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
