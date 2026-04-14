from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db import get_lead_by_id
from app.schemas.downloads import (
    AttachDownloadRequest,
    DeleteDownloadResponse,
    LinkManagedDownloadRequest,
    ManagedDownloadListResponse,
    ManagedDownloadResponse,
)
from app.schemas.integrations import MailDraftResponse
from app.services.downloads import (
    attach_download_to_draft,
    create_managed_download,
    delete_managed_download,
    get_managed_download,
    ingest_managed_download_for_tc,
    list_managed_downloads,
    normalize_download_tags,
    read_download_bytes,
    serialize_managed_download,
    update_managed_download_link,
    validate_download_upload,
)
from app.services.mail_integrations import save_email_draft, serialize_email_draft

router = APIRouter(prefix="/downloads", tags=["downloads"])


def _validate_download_lead_target(
    db: Session,
    *,
    current_user,
    related_entity_type: str | None,
    related_entity_id: int | None,
    ingest_for_tc: bool,
) -> None:
    if related_entity_type == "lead":
        if related_entity_id is None:
            raise HTTPException(status_code=400, detail="Lead id is required when linking a download to a lead.")
        lead = get_lead_by_id(db, related_entity_id, team_id=current_user.team_id)
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        if (
            current_user.role == "agent"
            and lead.assigned_agent_id not in {None, current_user.id}
            and (lead.assigned_agent_email or "").lower() != current_user.email.lower()
        ):
            raise HTTPException(status_code=403, detail="You do not have access to this lead")
        return

    if ingest_for_tc:
        raise HTTPException(status_code=400, detail="TC ingestion requires a lead-linked download.")


@router.get("", response_model=ManagedDownloadListResponse)
def get_downloads(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    source: str | None = Query(default=None),
    related_entity_type: str | None = Query(default=None),
    related_entity_id: int | None = Query(default=None),
    sort: Literal["newest", "oldest"] = Query(default="newest"),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> ManagedDownloadListResponse:
    rows = list_managed_downloads(
        db,
        team_id=current_user.team_id,
        user_id=current_user.id,
        search=q,
        category=category,
        source_label=source,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        sort=sort,
        limit=limit,
    )
    return ManagedDownloadListResponse(items=[ManagedDownloadResponse(**serialize_managed_download(row)) for row in rows])


@router.get("/{download_id}", response_model=ManagedDownloadResponse)
def get_download_metadata(download_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)) -> ManagedDownloadResponse:
    row = get_managed_download(db, download_id, team_id=current_user.team_id, user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Download not found")
    return ManagedDownloadResponse(**serialize_managed_download(row))


@router.post("/upload", response_model=ManagedDownloadListResponse)
async def upload_downloads_route(
    files: list[UploadFile] = File(...),
    related_entity_type: str | None = Form(default=None),
    related_entity_id: int | None = Form(default=None),
    tags: str | None = Form(default=None),
    ingest_for_tc: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> ManagedDownloadListResponse:
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")

    _validate_download_lead_target(
        db,
        current_user=current_user,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        ingest_for_tc=ingest_for_tc,
    )

    normalized_tags = normalize_download_tags(tags)
    items: list[ManagedDownloadResponse] = []
    for upload in files:
        content = await upload.read()
        safe_filename, detected_mime = validate_download_upload(
            filename=upload.filename or "upload",
            content=content,
            mime_type=upload.content_type,
        )
        row = create_managed_download(
            db,
            filename=safe_filename,
            original_filename=upload.filename,
            content=content,
            mime_type=detected_mime,
            source_label="manual_upload",
            created_by="manual_upload",
            team_id=current_user.team_id,
            user_id=current_user.id,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            tags=normalized_tags,
            assistant_accessible=True,
        )
        if ingest_for_tc and related_entity_type == "lead" and related_entity_id is not None:
            row = ingest_managed_download_for_tc(db, row)
        items.append(ManagedDownloadResponse(**serialize_managed_download(row)))

    return ManagedDownloadListResponse(items=items)


@router.get("/{download_id}/file")
def get_download_file(
    download_id: str,
    disposition: Literal["inline", "attachment"] = Query(default="attachment"),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    row = get_managed_download(db, download_id, team_id=current_user.team_id, user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Download not found")
    file_bytes = read_download_bytes(row)
    return Response(
        content=file_bytes,
        media_type=row.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'{disposition}; filename="{row.filename}"'},
    )


@router.post("/{download_id}/link", response_model=ManagedDownloadResponse)
def link_download_route(
    download_id: str,
    request: LinkManagedDownloadRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    _validate_download_lead_target(
        db,
        current_user=current_user,
        related_entity_type=request.related_entity_type,
        related_entity_id=request.related_entity_id,
        ingest_for_tc=bool(request.ingest_for_tc),
    )
    row = get_managed_download(db, download_id, team_id=current_user.team_id, user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Download not found")
    row = update_managed_download_link(
        db,
        row,
        related_entity_type=request.related_entity_type,
        related_entity_id=request.related_entity_id,
        ingest_for_tc=request.ingest_for_tc,
        tags=request.tags,
    )
    if request.ingest_for_tc is True and request.related_entity_type == "lead" and request.related_entity_id is not None:
        row = ingest_managed_download_for_tc(db, row)
    return ManagedDownloadResponse(**serialize_managed_download(row))


@router.post("/{download_id}/attach", response_model=MailDraftResponse)
def attach_download_route(
    download_id: str,
    request: AttachDownloadRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    draft_id = request.draft_id
    if not draft_id:
        draft = save_email_draft(
            db,
            draft_id=None,
            user_id=current_user.id,
            team_id=current_user.team_id,
            to_email=request.to_email,
            subject=request.subject or "Files from RealEstateAgent AI",
            body=request.body or "Attached is the requested file.",
            tone="professional and warm",
        )
        draft_id = draft["id"]
    draft, _ = attach_download_to_draft(
        db,
        draft_id=draft_id,
        download_id=download_id,
        team_id=current_user.team_id,
        user_id=current_user.id,
    )
    return MailDraftResponse(**serialize_email_draft(draft))


@router.delete("/{download_id}", response_model=DeleteDownloadResponse)
def delete_download_route(download_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)) -> DeleteDownloadResponse:
    row = get_managed_download(db, download_id, team_id=current_user.team_id, user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Download not found")
    delete_managed_download(db, row)
    return DeleteDownloadResponse(ok=True, deleted_id=download_id)
