from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantProposalSheet(Base):
    __tablename__ = "assistant_proposal_sheets"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    draft_id = Column(String(64), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    client_name = Column(String(255), nullable=True)
    recipient_email = Column(String(255), nullable=True)
    file_name = Column(String(255), nullable=False)
    summary = Column(Text, nullable=True)
    csv_content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
