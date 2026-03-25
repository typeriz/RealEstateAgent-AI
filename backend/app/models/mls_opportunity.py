from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func

from .base import Base


class MlsOpportunity(Base):
    __tablename__ = "mls_opportunities"

    id = Column(Integer, primary_key=True, index=True)
    mls_id = Column(String(64), nullable=False, unique=True, index=True)
    address = Column(String(255), nullable=False)
    city = Column(String(120), nullable=True)
    state = Column(String(64), nullable=True)
    status = Column(String(64), nullable=True)
    property_type = Column(String(64), nullable=True)
    list_price = Column(Integer, nullable=True)
    bedrooms = Column(Integer, nullable=True)
    bathrooms = Column(Integer, nullable=True)
    sqft = Column(Integer, nullable=True)
    photo = Column(String(500), nullable=True)
    source_url = Column(String(500), nullable=True)
    score = Column(Integer, nullable=False, default=0)
    score_label = Column(String(32), nullable=False, default="watch")
    priority = Column(String(16), nullable=False, default="medium")
    summary = Column(Text, nullable=True)
    source_payload = Column(JSON, nullable=False, default=dict)
    attached_lead_ids = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
