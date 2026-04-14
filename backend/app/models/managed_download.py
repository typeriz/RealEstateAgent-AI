from __future__ import annotations

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from .base import Base


class ManagedDownload(Base):
    __tablename__ = "managed_downloads"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=True)
    mime_type = Column(String(255), nullable=False)
    file_size = Column(Integer, nullable=False, default=0)
    category = Column(String(64), nullable=False, default="document", index=True)
    source_label = Column(String(64), nullable=False, default="assistant_generated", index=True)
    created_by = Column(String(64), nullable=True)
    related_entity_type = Column(String(64), nullable=True, index=True)
    related_entity_id = Column(Integer, nullable=True, index=True)
    document_id = Column(String(64), ForeignKey("documents.id"), nullable=True, index=True)
    tc_ingest_status = Column(String(32), nullable=False, default="not_requested")
    tags = Column(JSON, nullable=True)
    storage_path = Column(String(500), nullable=False, unique=True)
    assistant_accessible = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
