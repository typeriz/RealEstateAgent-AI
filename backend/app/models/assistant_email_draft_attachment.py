from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.sql import func

from .base import Base


class AssistantEmailDraftAttachment(Base):
    __tablename__ = "assistant_email_draft_attachments"

    id = Column(String(64), primary_key=True, index=True)
    draft_id = Column(String(64), ForeignKey("assistant_email_drafts.id", ondelete="CASCADE"), nullable=False, index=True)
    managed_file_id = Column(String(64), ForeignKey("managed_downloads.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
