from sqlalchemy import Column, DateTime, Float, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class PipelineItem(Base):
    __tablename__ = "pipeline_items"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    title = Column(String(255), nullable=False)
    stage = Column(String(24), nullable=False, default="lead")
    deal_value = Column(Integer, nullable=False, default=0)
    probability = Column(Float, nullable=True)
    lead_id = Column(Integer, nullable=True)
    listing_id = Column(Integer, nullable=True)
    client_name = Column(String(200), nullable=True)
    next_action = Column(Text, nullable=True)
    stage_updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
