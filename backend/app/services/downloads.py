from __future__ import annotations

import base64
import mimetypes
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import BASE_DIR
from app.models.assistant_attachment import AssistantAttachment
from app.models.document import Document
from app.models.assistant_email_draft import AssistantEmailDraft
from app.models.assistant_email_draft_attachment import AssistantEmailDraftAttachment
from app.models.managed_download import ManagedDownload
from app.services.assistant_attachments import extract_pdf_text

DOWNLOADS_DIR = Path(settings.downloads_dir or (BASE_DIR / "downloads")).resolve()
MAX_DOWNLOAD_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".txt",
    ".md",
    ".markdown",
    ".json",
    ".xml",
    ".csv",
    ".doc",
    ".docx",
    ".rtf",
    ".xls",
    ".xlsx",
}
ALLOWED_UPLOAD_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/rtf",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/json",
    "application/xml",
    "text/csv",
    "text/plain",
    "text/markdown",
    "text/xml",
}
TC_ANALYZABLE_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown", ".json", ".xml", ".csv"}
TC_ANALYZABLE_MIME_TYPES = {
    "application/pdf",
    "application/json",
    "application/xml",
    "text/plain",
    "text/markdown",
    "text/xml",
    "text/csv",
}


@dataclass(frozen=True)
class ManagedDownloadTarget:
    download_id: str
    safe_filename: str
    detected_mime: str
    detected_category: str
    relative_path: Path
    absolute_path: Path


def ensure_downloads_dir() -> Path:
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    return DOWNLOADS_DIR


def _utc_iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _safe_name(value: str | None, *, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "-", (value or "").strip()).strip(" .-_")
    return cleaned[:180] or fallback


def _category_from_name(filename: str, mime_type: str | None = None) -> str:
    lowered = filename.lower()
    mime_lower = (mime_type or "").lower()
    if lowered.endswith((".xlsx", ".xls")):
        return "spreadsheet"
    if lowered.endswith(".csv") or "csv" in mime_lower:
        return "csv"
    if lowered.endswith(".pdf") or mime_lower == "application/pdf":
        return "pdf"
    if lowered.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")) or mime_lower.startswith("image/"):
        return "image"
    if lowered.endswith((".doc", ".docx", ".txt", ".md", ".rtf")):
        return "document"
    return "report"


def _prepare_download_target(
    *,
    filename: str,
    mime_type: str | None = None,
    category: str | None = None,
    team_id: int | None = None,
    user_id: int | None = None,
) -> ManagedDownloadTarget:
    root = ensure_downloads_dir()
    download_id = uuid4().hex
    safe_filename = _safe_name(filename, fallback=f"download-{download_id}")
    detected_mime = mime_type or mimetypes.guess_type(safe_filename)[0] or "application/octet-stream"
    detected_category = category or _category_from_name(safe_filename, detected_mime)
    team_segment = f"team-{team_id}" if team_id is not None else "team-shared"
    user_segment = f"user-{user_id}" if user_id is not None else "user-system"
    date_segment = datetime.now(timezone.utc).strftime("%Y/%m")
    relative_dir = Path(team_segment) / user_segment / date_segment
    extension = Path(safe_filename).suffix
    stored_name = f"{download_id}-{_safe_name(Path(safe_filename).stem, fallback='file')}{extension}"
    relative_path = relative_dir / stored_name
    absolute_path = (root / relative_path).resolve()
    if absolute_path.parent != root and root not in absolute_path.parents:
        raise HTTPException(status_code=400, detail="Invalid download storage path")
    return ManagedDownloadTarget(
        download_id=download_id,
        safe_filename=safe_filename,
        detected_mime=detected_mime,
        detected_category=detected_category,
        relative_path=relative_path,
        absolute_path=absolute_path,
    )


def normalize_download_tags(tags: list[str] | tuple[str, ...] | str | None) -> list[str]:
    if tags is None:
        return []
    raw_items: list[str]
    if isinstance(tags, str):
        raw_items = re.split(r"[,\n]", tags)
    else:
        raw_items = [str(item) for item in tags]

    normalized: list[str] = []
    seen: set[str] = set()
    for raw in raw_items:
        cleaned = re.sub(r"\s+", " ", raw).strip()
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        normalized.append(cleaned[:64])
    return normalized


def validate_download_upload(*, filename: str, content: bytes, mime_type: str | None = None) -> tuple[str, str]:
    safe_filename = Path(filename or "upload").name.strip() or "upload"
    if not content:
        raise HTTPException(status_code=400, detail="The selected file is empty.")
    if len(content) > MAX_DOWNLOAD_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Downloads uploads must be 25 MB or smaller.")

    extension = Path(safe_filename).suffix.lower()
    detected_mime = (mime_type or mimetypes.guess_type(safe_filename)[0] or "application/octet-stream").split(";", 1)[0].lower()
    if extension not in ALLOWED_UPLOAD_EXTENSIONS and detected_mime not in ALLOWED_UPLOAD_MIME_TYPES and not detected_mime.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Supported upload types are PDF, common images, TXT, MD, JSON, XML, CSV, DOC, DOCX, RTF, XLS, and XLSX.",
        )
    return safe_filename, detected_mime


def _decode_text_bytes(raw: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            text = raw.decode(encoding)
            if text:
                return text.replace("\x00", "").lstrip("\ufeff")
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore").replace("\x00", "").lstrip("\ufeff")


def _is_tc_ingest_target(download: ManagedDownload) -> bool:
    return download.related_entity_type == "lead" and download.related_entity_id is not None


def _tc_can_analyze(download: ManagedDownload) -> bool:
    extension = Path(download.filename or "").suffix.lower()
    mime_type = (download.mime_type or "").split(";", 1)[0].lower()
    return extension in TC_ANALYZABLE_EXTENSIONS or mime_type in TC_ANALYZABLE_MIME_TYPES


def _extract_managed_download_text(download: ManagedDownload) -> str:
    raw = read_download_bytes(download)
    extension = Path(download.filename or "").suffix.lower()
    mime_type = (download.mime_type or "").split(";", 1)[0].lower()
    if extension == ".pdf" or mime_type == "application/pdf" or download.category == "pdf":
        text, _ = extract_pdf_text(raw)
        return text or ""
    return _decode_text_bytes(raw)


def _persist_download_state(db: Session, download: ManagedDownload, *, tc_ingest_status: str, document_id: str | None = None) -> ManagedDownload:
    download.tc_ingest_status = tc_ingest_status
    download.document_id = document_id
    db.add(download)
    db.commit()
    db.refresh(download)
    return download


def _delete_document_if_unreferenced(db: Session, document_id: str, *, excluding_download_id: str | None = None) -> None:
    has_other_download = (
        db.query(ManagedDownload)
        .filter(
            ManagedDownload.document_id == document_id,
            ManagedDownload.id != excluding_download_id,
        )
        .first()
        is not None
    )
    if has_other_download:
        return

    has_attachment_reference = (
        db.query(AssistantAttachment)
        .filter(AssistantAttachment.document_id == document_id)
        .first()
        is not None
    )
    if has_attachment_reference:
        return

    document = db.query(Document).filter(Document.id == document_id).first()
    if document is not None:
        db.delete(document)


def update_managed_download_link(
    db: Session,
    download: ManagedDownload,
    *,
    related_entity_type: str | None,
    related_entity_id: int | None,
    ingest_for_tc: bool | None = None,
    tags: list[str] | None = None,
) -> ManagedDownload:
    target_changed = (
        download.related_entity_type != related_entity_type
        or download.related_entity_id != related_entity_id
    )
    should_clear_tc_state = (
        ingest_for_tc is False
        or related_entity_type != "lead"
        or target_changed
    ) and (
        download.document_id is not None
        or str(download.tc_ingest_status or "not_requested") != "not_requested"
    )
    stale_document_id = download.document_id if should_clear_tc_state else None

    download.related_entity_type = related_entity_type
    download.related_entity_id = related_entity_id
    if tags is not None:
        download.tags = normalize_download_tags(tags)
    if should_clear_tc_state:
        download.document_id = None
        download.tc_ingest_status = "not_requested"
    db.add(download)
    db.flush()
    if stale_document_id:
        _delete_document_if_unreferenced(
            db,
            stale_document_id,
            excluding_download_id=download.id,
        )
    db.commit()
    db.refresh(download)
    return download


def ingest_managed_download_for_tc(db: Session, download: ManagedDownload) -> ManagedDownload:
    if not _is_tc_ingest_target(download):
        return _persist_download_state(db, download, tc_ingest_status="not_requested", document_id=download.document_id)

    if download.document_id:
        document = db.query(Document).filter(Document.id == download.document_id).first()
        if document is not None:
            if document.lead_id != download.related_entity_id:
                document.lead_id = int(download.related_entity_id)
                db.add(document)
                db.commit()
            return _persist_download_state(db, download, tc_ingest_status="ready", document_id=document.id)
        download.document_id = None
        db.add(download)
        db.commit()
        db.refresh(download)

    if not _tc_can_analyze(download):
        return _persist_download_state(db, download, tc_ingest_status="unsupported", document_id=None)

    try:
        document = Document(
            id=uuid4().hex,
            filename=download.filename,
            extracted_text=_extract_managed_download_text(download),
            lead_id=int(download.related_entity_id),
        )
        db.add(document)
        db.flush()
        download.document_id = document.id
        download.tc_ingest_status = "ready"
        db.add(download)
        db.commit()
        db.refresh(download)
        return download
    except Exception:
        db.rollback()
        return _persist_download_state(db, download, tc_ingest_status="failed", document_id=None)


def _scoped_query(db: Session, *, team_id: int | None, user_id: int | None):
    query = db.query(ManagedDownload)
    if team_id is not None:
        query = query.filter(ManagedDownload.team_id == team_id)
    elif user_id is not None:
        query = query.filter(ManagedDownload.user_id == user_id)
    return query


def _draft_scoped_query(db: Session, *, team_id: int | None, user_id: int | None):
    query = db.query(AssistantEmailDraft)
    if team_id is not None:
        query = query.filter(AssistantEmailDraft.team_id == team_id)
    elif user_id is not None:
        query = query.filter(AssistantEmailDraft.user_id == user_id)
    return query


def resolve_storage_path(download: ManagedDownload) -> Path:
    root = ensure_downloads_dir()
    path = (root / download.storage_path).resolve()
    if path.parent != root and root not in path.parents:
        raise HTTPException(status_code=400, detail="Invalid download path")
    return path


def serialize_managed_download(download: ManagedDownload) -> dict[str, Any]:
    return {
        "id": download.id,
        "filename": download.filename,
        "original_filename": download.original_filename,
        "mime_type": download.mime_type,
        "file_size": int(download.file_size or 0),
        "category": download.category,
        "source_label": download.source_label,
        "created_by": download.created_by,
        "related_entity_type": download.related_entity_type,
        "related_entity_id": download.related_entity_id,
        "document_id": download.document_id,
        "tc_ingest_status": str(download.tc_ingest_status or "not_requested"),
        "tags": list(download.tags or []),
        "assistant_accessible": bool(download.assistant_accessible),
        "created_at": _utc_iso(download.created_at),
        "updated_at": _utc_iso(download.updated_at),
        "metadata_url": f"/api/downloads/{download.id}",
        "file_url": f"/api/downloads/{download.id}/file",
        "app_url": f"/downloads?download={download.id}",
    }


def create_managed_download(
    db: Session,
    *,
    filename: str,
    content: bytes,
    mime_type: str | None = None,
    original_filename: str | None = None,
    source_label: str = "assistant_generated",
    created_by: str | None = "assistant",
    category: str | None = None,
    team_id: int | None = None,
    user_id: int | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
    tags: list[str] | None = None,
    assistant_accessible: bool = True,
    document_id: str | None = None,
    tc_ingest_status: str = "not_requested",
) -> ManagedDownload:
    target = _prepare_download_target(
        filename=filename,
        mime_type=mime_type,
        category=category,
        team_id=team_id,
        user_id=user_id,
    )
    target.absolute_path.parent.mkdir(parents=True, exist_ok=True)
    target.absolute_path.write_bytes(content)

    row = ManagedDownload(
        id=target.download_id,
        team_id=team_id,
        user_id=user_id,
        filename=target.safe_filename,
        original_filename=original_filename,
        mime_type=target.detected_mime,
        file_size=len(content),
        category=target.detected_category,
        source_label=source_label,
        created_by=created_by,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        document_id=document_id,
        tc_ingest_status=tc_ingest_status,
        tags=normalize_download_tags(tags),
        storage_path=target.relative_path.as_posix(),
        assistant_accessible=assistant_accessible,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def create_managed_download_from_local_file(
    db: Session,
    *,
    filename: str,
    source_path: Path,
    mime_type: str | None = None,
    original_filename: str | None = None,
    source_label: str = "assistant_generated",
    created_by: str | None = "assistant",
    category: str | None = None,
    team_id: int | None = None,
    user_id: int | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
    tags: list[str] | None = None,
    assistant_accessible: bool = True,
    move: bool = False,
) -> ManagedDownload:
    source = source_path.resolve()
    if not source.exists() or not source.is_file():
        raise HTTPException(status_code=404, detail="Source file not found")
    target = _prepare_download_target(
        filename=filename,
        mime_type=mime_type,
        category=category,
        team_id=team_id,
        user_id=user_id,
    )
    target.absolute_path.parent.mkdir(parents=True, exist_ok=True)
    if move:
        shutil.move(source.as_posix(), target.absolute_path.as_posix())
    else:
        shutil.copyfile(source, target.absolute_path)
    file_size = target.absolute_path.stat().st_size

    row = ManagedDownload(
        id=target.download_id,
        team_id=team_id,
        user_id=user_id,
        filename=target.safe_filename,
        original_filename=original_filename,
        mime_type=target.detected_mime,
        file_size=file_size,
        category=target.detected_category,
        source_label=source_label,
        created_by=created_by,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        tags=normalize_download_tags(tags),
        storage_path=target.relative_path.as_posix(),
        assistant_accessible=assistant_accessible,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_managed_download(db: Session, download_id: str, *, team_id: int | None = None, user_id: int | None = None) -> ManagedDownload | None:
    return _scoped_query(db, team_id=team_id, user_id=user_id).filter(ManagedDownload.id == download_id).first()


def list_managed_downloads(
    db: Session,
    *,
    team_id: int | None = None,
    user_id: int | None = None,
    search: str | None = None,
    category: str | None = None,
    source_label: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
    created_since: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = 40,
    sort: str = "newest",
) -> list[ManagedDownload]:
    query = _scoped_query(db, team_id=team_id, user_id=user_id)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(ManagedDownload.filename.ilike(like))
    if category:
        query = query.filter(ManagedDownload.category == category)
    if source_label:
        query = query.filter(ManagedDownload.source_label == source_label)
    if related_entity_type:
        query = query.filter(ManagedDownload.related_entity_type == related_entity_type)
    if related_entity_id is not None:
        query = query.filter(ManagedDownload.related_entity_id == related_entity_id)
    if created_since is not None:
        query = query.filter(ManagedDownload.created_at >= created_since)
    if created_before is not None:
        query = query.filter(ManagedDownload.created_at < created_before)
    if sort == "oldest":
        query = query.order_by(ManagedDownload.created_at.asc(), ManagedDownload.id.asc())
    else:
        query = query.order_by(ManagedDownload.created_at.desc(), ManagedDownload.id.desc())
    return query.limit(limit).all()


def search_managed_downloads(
    db: Session,
    *,
    query: str,
    team_id: int | None = None,
    user_id: int | None = None,
    category: str | None = None,
    source_label: str | None = None,
    limit: int = 12,
) -> list[ManagedDownload]:
    return list_managed_downloads(
        db,
        team_id=team_id,
        user_id=user_id,
        search=query,
        category=category,
        source_label=source_label,
        limit=limit,
        sort="newest",
    )


def get_latest_managed_download(
    db: Session,
    *,
    team_id: int | None = None,
    user_id: int | None = None,
    category: str | None = None,
    source_label: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> ManagedDownload | None:
    rows = list_managed_downloads(
        db,
        team_id=team_id,
        user_id=user_id,
        category=category,
        source_label=source_label,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        limit=1,
        sort="newest",
    )
    return rows[0] if rows else None


def list_draft_downloads(db: Session, draft_id: str) -> list[ManagedDownload]:
    links = (
        db.query(AssistantEmailDraftAttachment)
        .filter(AssistantEmailDraftAttachment.draft_id == draft_id)
        .order_by(AssistantEmailDraftAttachment.created_at.asc(), AssistantEmailDraftAttachment.id.asc())
        .all()
    )
    downloads: list[ManagedDownload] = []
    seen: set[str] = set()
    for link in links:
        if link.managed_file_id in seen:
            continue
        row = db.query(ManagedDownload).filter(ManagedDownload.id == link.managed_file_id).first()
        if row is not None:
            seen.add(row.id)
            downloads.append(row)
    return downloads


def attach_download_to_draft(
    db: Session,
    *,
    draft_id: str,
    download_id: str,
    team_id: int | None = None,
    user_id: int | None = None,
) -> tuple[AssistantEmailDraft, ManagedDownload]:
    draft = _draft_scoped_query(db, team_id=team_id, user_id=user_id).filter(AssistantEmailDraft.id == draft_id).first()
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    download = get_managed_download(db, download_id, team_id=team_id, user_id=user_id)
    if download is None:
        raise HTTPException(status_code=404, detail="Download not found")
    existing = (
        db.query(AssistantEmailDraftAttachment)
        .filter(
            AssistantEmailDraftAttachment.draft_id == draft.id,
            AssistantEmailDraftAttachment.managed_file_id == download.id,
        )
        .first()
    )
    if existing is None:
        db.add(
            AssistantEmailDraftAttachment(
                id=uuid4().hex,
                draft_id=draft.id,
                managed_file_id=download.id,
            )
        )
        db.commit()
        db.refresh(draft)
    return draft, download


def delete_managed_download(db: Session, download: ManagedDownload) -> None:
    path = resolve_storage_path(download)
    document_id = download.document_id
    if path.exists():
        path.unlink()
    db.query(AssistantEmailDraftAttachment).filter(AssistantEmailDraftAttachment.managed_file_id == download.id).delete()
    db.delete(download)
    db.flush()
    if document_id:
        _delete_document_if_unreferenced(
            db,
            document_id,
            excluding_download_id=download.id,
        )
    db.commit()


def read_download_bytes(download: ManagedDownload) -> bytes:
    path = resolve_storage_path(download)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found")
    return path.read_bytes()


def build_email_attachment_payload(download: ManagedDownload) -> dict[str, str]:
    return {
        "file_name": download.filename,
        "content_type": download.mime_type or "application/octet-stream",
        "content_bytes_b64": base64.b64encode(read_download_bytes(download)).decode("utf-8"),
    }
