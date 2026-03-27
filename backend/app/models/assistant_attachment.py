from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class AssistantAttachment(Base):
    __tablename__ = "assistant_attachments"

    id = Column(String(64), primary_key=True, index=True)
    session_id = Column(String(64), ForeignKey("assistant_sessions.id"), nullable=False, index=True)
    message_id = Column(String(64), ForeignKey("assistant_messages.id"), nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    document_id = Column(String(64), ForeignKey("documents.id"), nullable=True, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True, index=True)
    file_kind = Column(String(32), nullable=False)
    content_type = Column(String(128), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    url = Column(Text, nullable=False)
    caption = Column(String(255), nullable=True)
    extracted_text = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
