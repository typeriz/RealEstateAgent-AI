from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    owner_user_id = Column(Integer, nullable=True, index=True)
    title = Column(String(255), nullable=False)
    due_date = Column(DateTime(timezone=True), nullable=False)
    priority = Column(String(16), nullable=False, default="medium")
    status = Column(String(24), nullable=False, default="open")
    review_state = Column(String(24), nullable=False, default="new")
    recurring_rule = Column(String(24), nullable=False, default="none")
    related_entity_type = Column(String(32), nullable=False)
    related_entity_id = Column(Integer, nullable=True)
    origin_type = Column(String(32), nullable=True)
    origin_id = Column(String(64), nullable=True)
    origin_title = Column(String(255), nullable=True)
    origin_action_path = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
