from __future__ import annotations

import imghdr
import mimetypes
import re
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.models.assistant_attachment import AssistantAttachment
from app.services.listing_media import STATIC_DIR


ATTACHMENT_DIR = STATIC_DIR / "uploads" / "assistant"
MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"jpeg", "png", "webp", "gif"}
ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp", "image/gif"}


def ensure_attachment_dir() -> None:
    ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)


def sanitize_filename(filename: str | None) -> str:
    candidate = Path(filename or "attachment").name.strip() or "attachment"
    candidate = re.sub(r"[^A-Za-z0-9._ -]+", "", candidate)
    candidate = candidate.replace(" ", "_")
    return candidate[:180] or "attachment"


def _detect_kind_and_extension(raw: bytes, upload: UploadFile) -> tuple[str, str]:
    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    filename = upload.filename or ""
    suffix = Path(filename).suffix.lower().strip(".")

    if raw.startswith(b"%PDF-") or content_type == "application/pdf" or suffix == "pdf":
        return "pdf", "pdf"

    inferred = imghdr.what(None, h=raw)
    if inferred in ALLOWED_IMAGE_TYPES:
        return "image", "jpg" if inferred == "jpeg" else inferred

    if content_type in ALLOWED_CONTENT_TYPES and content_type.startswith("image/"):
        extension = suffix or mimetypes.guess_extension(content_type or "") or "jpg"
        return "image", extension.strip(".") or "jpg"

    raise HTTPException(status_code=400, detail="Only PDF and common image attachments are supported.")


def _decode_pdf_literal(value: bytes) -> str:
    text = value
    replacements = {
        b"\\n": b" ",
        b"\\r": b" ",
        b"\\t": b" ",
        b"\\(": b"(",
        b"\\)": b")",
        b"\\\\": b"\\",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text.decode("latin-1", errors="ignore")


def extract_pdf_text(raw: bytes) -> str:
    direct_matches = re.findall(rb"\((?:\\.|[^\\()]){4,}\)\s*T[Jj]", raw)
    fragments: list[str] = []
    for match in direct_matches[:400]:
        literal = match.rsplit(b")", 1)[0][1:]
        decoded = _decode_pdf_literal(literal).strip()
        if decoded:
          fragments.append(decoded)

    if not fragments:
        fallback_matches = re.findall(rb"\((?:\\.|[^\\()]){10,}\)", raw)
        for match in fallback_matches[:500]:
            decoded = _decode_pdf_literal(match[1:-1]).strip()
            if decoded:
                fragments.append(decoded)

    combined = " ".join(fragments)
    combined = re.sub(r"\s+", " ", combined).strip()
    return combined[:12000]


def summarize_pdf_text(text: str) -> str | None:
    if not text:
        return None
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return None
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    summary = " ".join(sentences[:3]).strip()
    if len(summary) < 80:
        summary = normalized[:240].strip()
    date_matches = re.findall(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|20\d{2}[/-]\d{2}[/-]\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*20\d{2})?)\b", normalized, flags=re.IGNORECASE)
    if date_matches:
        unique_dates: list[str] = []
        for item in date_matches:
            if item not in unique_dates:
                unique_dates.append(item)
            if len(unique_dates) == 2:
                break
        summary = f"{summary} Key dates: {', '.join(unique_dates)}."
    return summary[:255]


async def create_attachment(
    db: Session,
    *,
    session_id: str,
    upload: UploadFile,
    public_base_url: str,
    message_id: str | None = None,
    caption: str | None = None,
    user_id: int | None = None,
) -> AssistantAttachment:
    ensure_attachment_dir()
    raw = await upload.read()
    if not raw:
        raise HTTPException(status_code=400, detail="The selected file is empty.")
    if len(raw) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=400, detail="Attachments must be 15 MB or smaller.")

    kind, extension = _detect_kind_and_extension(raw, upload)
    stored_filename = f"{uuid4().hex}.{extension}"
    target = ATTACHMENT_DIR / stored_filename
    target.write_bytes(raw)
    public_url = f"{public_base_url.rstrip('/')}/uploads/assistant/{stored_filename}"

    derived_caption = caption
    extracted_text = None
    if kind == "pdf":
        extracted_text = extract_pdf_text(raw)
        if not derived_caption:
            derived_caption = summarize_pdf_text(extracted_text)

    attachment = AssistantAttachment(
        id=uuid4().hex,
        session_id=session_id,
        message_id=message_id,
        user_id=user_id,
        original_filename=sanitize_filename(upload.filename),
        stored_filename=stored_filename,
        file_kind=kind,
        content_type=(upload.content_type or ("application/pdf" if kind == "pdf" else "image/jpeg")).split(";")[0].lower(),
        size_bytes=len(raw),
        url=public_url,
        caption=derived_caption,
        extracted_text=extracted_text,
    )
    db.add(attachment)
    db.commit()
    db.refresh(attachment)
    return attachment


def list_session_attachments(db: Session, session_id: str) -> list[AssistantAttachment]:
    return (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.session_id == session_id)
        .order_by(AssistantAttachment.created_at.asc())
        .all()
    )


def list_message_attachments(db: Session, message_id: str) -> list[AssistantAttachment]:
    return (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.message_id == message_id)
        .order_by(AssistantAttachment.created_at.asc())
        .all()
    )


def link_attachments_to_message(db: Session, *, session_id: str, message_id: str, attachment_ids: list[str]) -> list[AssistantAttachment]:
    if not attachment_ids:
        return []
    rows = (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.session_id == session_id, AssistantAttachment.id.in_(attachment_ids))
        .all()
    )
    if len(rows) != len(set(attachment_ids)):
        raise HTTPException(status_code=404, detail="One or more attachments were not found in this session.")
    for row in rows:
        if row.message_id and row.message_id != message_id:
            raise HTTPException(status_code=400, detail="One or more attachments are already linked to another message.")
    for row in rows:
        row.message_id = message_id
    db.flush()
    return rows
