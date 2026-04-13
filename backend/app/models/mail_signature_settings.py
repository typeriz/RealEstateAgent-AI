from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from .base import Base


class MailSignatureSettings(Base):
    __tablename__ = "mail_signature_settings"

    id = Column(String(64), primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=False, unique=True, index=True)
    sign_off = Column(String(255), nullable=True)
    name = Column(String(255), nullable=True)
    title = Column(String(255), nullable=True)
    mls_id = Column(String(255), nullable=True)
    phone = Column(String(64), nullable=True)
    brokerage_label = Column(String(255), nullable=True)
    logo_download_id = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
