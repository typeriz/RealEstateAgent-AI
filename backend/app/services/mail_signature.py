from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.mail_signature_settings import MailSignatureSettings
from app.models.managed_download import ManagedDownload
from app.services.downloads import create_managed_download, delete_managed_download, get_managed_download, read_download_bytes, serialize_managed_download

_TEXT_FIELD_LIMITS = {
    "sign_off": 255,
    "name": 255,
    "title": 255,
    "mls_id": 255,
    "phone": 64,
    "brokerage_label": 255,
}


def _clean_text(value: str | None, *, max_length: int) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    return cleaned[:max_length]


def _serialize_logo(download: ManagedDownload | None) -> dict[str, Any] | None:
    if download is None:
        return None
    payload = serialize_managed_download(download)
    return {
        "id": payload["id"],
        "filename": payload["filename"],
        "mime_type": payload["mime_type"],
        "file_url": payload["file_url"],
        "app_url": payload["app_url"],
    }


def get_mail_signature_settings(db: Session, *, user_id: int) -> MailSignatureSettings | None:
    return db.query(MailSignatureSettings).filter(MailSignatureSettings.user_id == user_id).first()


def _get_signature_logo(db: Session, settings_row: MailSignatureSettings | None, *, team_id: int | None, user_id: int) -> ManagedDownload | None:
    if settings_row is None or not settings_row.logo_download_id:
        return None
    return get_managed_download(db, settings_row.logo_download_id, team_id=team_id, user_id=user_id)


def render_mail_signature(
    *,
    sign_off: str | None,
    name: str | None,
    title: str | None,
    mls_id: str | None,
    phone: str | None,
    brokerage_label: str | None,
    sender_email: str | None,
    logo_url: str | None = None,
    logo_cid: str | None = None,
) -> dict[str, str]:
    user_fields = [sign_off, name, title, mls_id, phone, brokerage_label]
    if not any(field for field in user_fields):
        return {"text_signature": "", "html_signature": ""}

    detail_lines = [field for field in [name, title, mls_id, brokerage_label, phone, sender_email] if field]
    text_lines: list[str] = []
    if sign_off:
        text_lines.append(sign_off)
    text_lines.extend(detail_lines)

    escaped_sign_off = html.escape(sign_off or "")
    escaped_details = [html.escape(line) for line in detail_lines]
    image_html = ""
    image_source = f"cid:{logo_cid}" if logo_cid else logo_url
    if image_source:
        image_html = (
            f'<div style="margin-top:12px;">'
            f'<img src="{html.escape(image_source, quote=True)}" alt="Signature logo" '
            f'style="max-height:56px;max-width:180px;display:block;" />'
            f"</div>"
        )
    detail_html = "<br>".join(escaped_details)
    html_parts: list[str] = ['<div style="margin-top:20px;color:#1f2937;font-family:Arial,sans-serif;font-size:14px;line-height:1.5;">']
    if escaped_sign_off:
        html_parts.append(f"<p style=\"margin:0 0 8px;\">{escaped_sign_off}</p>")
    if detail_html:
        html_parts.append(f"<p style=\"margin:0;\">{detail_html}</p>")
    if image_html:
        html_parts.append(image_html)
    html_parts.append("</div>")
    return {"text_signature": "\n".join(text_lines), "html_signature": "".join(html_parts)}


def render_mail_signature_preview(
    db: Session,
    settings_row: MailSignatureSettings | None,
    *,
    team_id: int | None,
    user_id: int,
    sender_email: str | None,
) -> dict[str, Any]:
    logo = _get_signature_logo(db, settings_row, team_id=team_id, user_id=user_id)
    absolute_logo_url: str | None = None
    if logo is not None:
        logo_payload = _serialize_logo(logo)
        absolute_logo_url = f"{settings.backend_base_url}{logo_payload['file_url']}"
    else:
        logo_payload = None

    if settings_row is None:
        return {
            "sign_off": None,
            "name": None,
            "title": None,
            "mls_id": None,
            "phone": None,
            "brokerage_label": None,
            "sender_email": sender_email,
            "text_preview": "",
            "html_preview": "",
            "logo": None,
        }

    rendered = render_mail_signature(
        sign_off=settings_row.sign_off,
        name=settings_row.name,
        title=settings_row.title,
        mls_id=settings_row.mls_id,
        phone=settings_row.phone,
        brokerage_label=settings_row.brokerage_label,
        sender_email=sender_email,
        logo_url=absolute_logo_url,
    )
    return {
        "sign_off": settings_row.sign_off,
        "name": settings_row.name,
        "title": settings_row.title,
        "mls_id": settings_row.mls_id,
        "phone": settings_row.phone,
        "brokerage_label": settings_row.brokerage_label,
        "sender_email": sender_email,
        "text_preview": rendered["text_signature"],
        "html_preview": rendered["html_signature"],
        "logo": logo_payload,
    }


def upsert_mail_signature_settings(
    db: Session,
    *,
    user_id: int,
    team_id: int | None,
    sign_off: str | None,
    name: str | None,
    title: str | None,
    mls_id: str | None,
    phone: str | None,
    brokerage_label: str | None,
    clear_logo: bool = False,
) -> MailSignatureSettings:
    settings_row = get_mail_signature_settings(db, user_id=user_id)
    now = datetime.now(timezone.utc)
    previous_logo = _get_signature_logo(db, settings_row, team_id=team_id, user_id=user_id)
    if settings_row is None:
        settings_row = MailSignatureSettings(id=uuid4().hex, user_id=user_id, team_id=team_id)
        db.add(settings_row)

    settings_row.team_id = team_id
    settings_row.sign_off = _clean_text(sign_off, max_length=_TEXT_FIELD_LIMITS["sign_off"])
    settings_row.name = _clean_text(name, max_length=_TEXT_FIELD_LIMITS["name"])
    settings_row.title = _clean_text(title, max_length=_TEXT_FIELD_LIMITS["title"])
    settings_row.mls_id = _clean_text(mls_id, max_length=_TEXT_FIELD_LIMITS["mls_id"])
    settings_row.phone = _clean_text(phone, max_length=_TEXT_FIELD_LIMITS["phone"])
    settings_row.brokerage_label = _clean_text(brokerage_label, max_length=_TEXT_FIELD_LIMITS["brokerage_label"])
    settings_row.updated_at = now

    if clear_logo:
        settings_row.logo_download_id = None

    db.commit()
    db.refresh(settings_row)

    if clear_logo and previous_logo is not None:
        delete_managed_download(db, previous_logo)

    return settings_row


def upload_mail_signature_logo(
    db: Session,
    *,
    user_id: int,
    team_id: int | None,
    filename: str,
    content: bytes,
    mime_type: str | None,
) -> MailSignatureSettings:
    detected_mime = (mime_type or "").lower()
    if not detected_mime.startswith("image/"):
        raise HTTPException(status_code=400, detail="Signature logos must be image files.")
    if not content:
        raise HTTPException(status_code=400, detail="Signature logo file is empty.")

    settings_row = get_mail_signature_settings(db, user_id=user_id)
    previous_logo = _get_signature_logo(db, settings_row, team_id=team_id, user_id=user_id)
    if settings_row is None:
        settings_row = MailSignatureSettings(id=uuid4().hex, user_id=user_id, team_id=team_id)
        db.add(settings_row)
        db.commit()
        db.refresh(settings_row)

    download = create_managed_download(
        db,
        filename=filename,
        original_filename=filename,
        content=content,
        mime_type=mime_type or "application/octet-stream",
        source_label="mail_signature_logo",
        created_by="mail_signature",
        category="image",
        team_id=team_id,
        user_id=user_id,
        related_entity_type="mail_signature",
        related_entity_id=user_id,
        assistant_accessible=False,
    )
    settings_row.logo_download_id = download.id
    settings_row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(settings_row)

    if previous_logo is not None and previous_logo.id != download.id:
        delete_managed_download(db, previous_logo)

    return settings_row


def build_signature_context(
    db: Session,
    *,
    user_id: int,
    team_id: int | None,
    sender_email: str | None,
) -> dict[str, Any]:
    settings_row = get_mail_signature_settings(db, user_id=user_id)
    logo = _get_signature_logo(db, settings_row, team_id=team_id, user_id=user_id)
    logo_cid = None
    inline_logo = None
    if logo is not None:
        logo_bytes = read_download_bytes(logo)
        logo_cid = f"signature-logo-{logo.id}"
        inline_logo = {
            "file_name": logo.filename,
            "content_type": logo.mime_type or "application/octet-stream",
            "content_bytes": logo_bytes,
            "content_id": logo_cid,
            "is_inline": True,
        }
    rendered = render_mail_signature(
        sign_off=settings_row.sign_off if settings_row else None,
        name=settings_row.name if settings_row else None,
        title=settings_row.title if settings_row else None,
        mls_id=settings_row.mls_id if settings_row else None,
        phone=settings_row.phone if settings_row else None,
        brokerage_label=settings_row.brokerage_label if settings_row else None,
        sender_email=sender_email,
        logo_cid=logo_cid,
    )
    return {
        "settings": settings_row,
        "text_signature": rendered["text_signature"],
        "html_signature": rendered["html_signature"],
        "inline_logo": inline_logo,
    }


def render_composed_mail_body(body: str, *, text_signature: str, html_signature: str) -> dict[str, str]:
    normalized_body = (body or "").strip()
    text_body = normalized_body
    if text_signature:
        text_body = f"{normalized_body}\n\n{text_signature}"

    paragraphs = [chunk.strip() for chunk in re.split(r"\n{2,}", normalized_body) if chunk.strip()]
    html_body = "".join(
        f"<p style=\"margin:0 0 12px;\">{'<br>'.join(html.escape(line) for line in paragraph.splitlines())}</p>"
        for paragraph in paragraphs
    )
    if html_signature:
        html_body = f"{html_body}{html_signature}"
    return {"text_body": text_body, "html_body": html_body}
