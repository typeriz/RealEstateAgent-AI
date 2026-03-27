from sqlalchemy import Column, DateTime, Integer, String, Text, Boolean, ForeignKey, JSON
from sqlalchemy.sql import func
from .base import Base


class LeadNote(Base):
    __tablename__ = "lead_notes"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    author_id = Column(Integer, nullable=True, index=True)
    content = Column(Text, nullable=False)
    source = Column(String(64), nullable=False, default="manual")  # manual, assistant, chat_extraction, document_extraction
    is_pinned = Column(Boolean, default=False)
    tags = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
