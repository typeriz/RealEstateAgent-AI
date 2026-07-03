from __future__ import annotations

import imghdr
import io
import logging
import mimetypes
import re
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover - exercised via fallback path
    fitz = None

try:
    import pdfplumber
except ImportError:  # pragma: no cover - optional fallback dependency
    pdfplumber = None

from app.core.config import BACKEND_DIR
from app.models.assistant_attachment import AssistantAttachment
from app.models.document import Document
from app.services.listing_media import STATIC_DIR


logger = logging.getLogger(__name__)


ATTACHMENT_DIR = BACKEND_DIR / "private_uploads" / "assistant"
LEGACY_ATTACHMENT_DIR = STATIC_DIR / "uploads" / "assistant"
MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024
MAX_ATTACHMENT_CAPTION_CHARS = 255
ALLOWED_IMAGE_TYPES = {"jpeg", "png", "webp", "gif"}
ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp", "image/gif"}


def ensure_attachment_dir() -> None:
    ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)


def sanitize_filename(filename: str | None) -> str:
    candidate = Path(filename or "attachment").name.strip() or "attachment"
    candidate = re.sub(r"[^A-Za-z0-9._ -]+", "", candidate)
    candidate = candidate.replace(" ", "_")
    return candidate[:180] or "attachment"


def truncate_display_metadata(value: str | None, *, limit: int = MAX_ATTACHMENT_CAPTION_CHARS) -> str | None:
    if value is None:
        return None
    normalized = re.sub(r"\s+", " ", value).strip()
    if not normalized:
        return None
    if len(normalized) <= limit:
        return normalized
    return normalized[: max(0, limit - 1)].rstrip() + "…"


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


def extract_pdf_text(raw: bytes) -> tuple[str, int]:
    if fitz is not None:
        try:
            with fitz.open(stream=raw, filetype="pdf") as doc:
                pages_text = []
                total_pages = len(doc)
                for i in range(total_pages):
                    page = doc.load_page(i)
                    text = page.get_text().strip()
                    if text:
                        pages_text.append(f"--- PAGE {i + 1} ---\n{text}")

                return "\n\n".join(pages_text), total_pages
        except Exception:
            logger.warning("PyMuPDF extraction failed; attempting pdfplumber fallback", exc_info=True)
    else:
        logger.warning("PyMuPDF is not installed; attempting pdfplumber fallback for PDF extraction")

    if pdfplumber is None:
        return "", 0

    try:
        with pdfplumber.open(io.BytesIO(raw)) as doc:
            pages_text = []
            total_pages = len(doc.pages)
            for i, page in enumerate(doc.pages):
                text = (page.extract_text() or "").strip()
                if text:
                    pages_text.append(f"--- PAGE {i + 1} ---\n{text}")
            return "\n\n".join(pages_text), total_pages
    except Exception:
        logger.warning("Fallback PDF extraction failed", exc_info=True)
        return "", 0


def summarize_pdf_text(text: str) -> str | None:
    if not text:
        return None
    
    # Remove the page headers for summarization
    clean_text = re.sub(r"--- PAGE \d+ ---", "", text)
    normalized = re.sub(r"\s+", " ", clean_text).strip()
    if not normalized:
        return None
        
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    summary = " ".join(sentences[:3]).strip()
    if len(summary) < 100:
        summary = normalized[:300].strip()
        
    # Extract some key real estate terms or dates
    date_matches = re.findall(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|20\d{2}[/-]\d{2}[/-]\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*20\d{2})?)\b", normalized, flags=re.IGNORECASE)
    if date_matches:
        unique_dates = []
        for d in date_matches:
            if d not in unique_dates: unique_dates.append(d)
            if len(unique_dates) >= 3: break
        summary = f"{summary} [Key dates: {', '.join(unique_dates)}]"
        
    return summary[:400]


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
    attachment_id = uuid4().hex
    stored_filename = f"{uuid4().hex}.{extension}"
    target = ATTACHMENT_DIR / stored_filename
    file_written = False
    public_url = f"{public_base_url.rstrip('/')}/api/assistant/sessions/{session_id}/attachments/{attachment_id}/file"
    try:
        target.write_bytes(raw)
        file_written = True

        derived_caption = truncate_display_metadata(caption)
        extracted_text = None
        document_id = None
        if kind == "pdf":
            extracted_text, _ = extract_pdf_text(raw)
            document = Document(
                id=uuid4().hex,
                filename=sanitize_filename(upload.filename),
                extracted_text=extracted_text or "",
            )
            db.add(document)
            db.flush()
            document_id = document.id
            if not derived_caption:
                derived_caption = summarize_pdf_text(extracted_text)
                if not derived_caption:
                    derived_caption = "This document appears to be scanned. OCR may be required."

        attachment = AssistantAttachment(
            id=attachment_id,
            session_id=session_id,
            message_id=message_id,
            user_id=user_id,
            document_id=document_id,
            original_filename=sanitize_filename(upload.filename),
            stored_filename=stored_filename,
            file_kind=kind,
            content_type=(upload.content_type or ("application/pdf" if kind == "pdf" else "image/jpeg")).split(";")[0].lower(),
            size_bytes=len(raw),
            url=public_url,
            caption=truncate_display_metadata(derived_caption),
            extracted_text=extracted_text,
        )
        db.add(attachment)
        db.commit()
        db.refresh(attachment)
        return attachment
    except HTTPException:
        db.rollback()
        if file_written and target.exists():
            target.unlink(missing_ok=True)
        raise
    except SQLAlchemyError:
        db.rollback()
        if file_written and target.exists():
            target.unlink(missing_ok=True)
        logger.exception("Failed to persist assistant attachment")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "assistant_attachment_persist_failed",
                "message": "We couldn't save this upload for analysis. Please retry the upload.",
            },
        )
    except Exception:
        db.rollback()
        if file_written and target.exists():
            target.unlink(missing_ok=True)
        logger.exception("Unexpected assistant attachment upload failure")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "assistant_attachment_upload_failed",
                "message": "We couldn't process this upload. Please retry with the same PDF or a smaller file.",
            },
        )


def list_session_attachments(db: Session, session_id: str) -> list[AssistantAttachment]:
    return (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.session_id == session_id)
        .order_by(AssistantAttachment.created_at.asc())
        .all()
    )


def get_session_attachment(db: Session, *, session_id: str, attachment_id: str) -> AssistantAttachment | None:
    return (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.session_id == session_id, AssistantAttachment.id == attachment_id)
        .first()
    )


def resolve_attachment_file_path(attachment: AssistantAttachment) -> Path:
    filename = Path(attachment.stored_filename).name
    for base_dir in (ATTACHMENT_DIR, LEGACY_ATTACHMENT_DIR):
        base = base_dir.resolve()
        candidate = (base / filename).resolve()
        if not candidate.is_relative_to(base):
            continue
        if candidate.is_file():
            return candidate
    raise HTTPException(status_code=404, detail="Attachment file not found")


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
