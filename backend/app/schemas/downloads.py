from __future__ import annotations

from pydantic import BaseModel, Field


class ManagedDownloadResponse(BaseModel):
    id: str
    filename: str
    original_filename: str | None = None
    mime_type: str
    file_size: int
    category: str
    source_label: str
    created_by: str | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None
    document_id: str | None = None
    tc_ingest_status: str = "not_requested"
    tags: list[str] = Field(default_factory=list)
    assistant_accessible: bool = True
    created_at: str | None = None
    updated_at: str | None = None
    metadata_url: str
    file_url: str
    app_url: str


class ManagedDownloadListResponse(BaseModel):
    items: list[ManagedDownloadResponse]


class AttachDownloadRequest(BaseModel):
    draft_id: str | None = None
    to_email: str | None = None
    subject: str | None = None
    body: str | None = None


class DeleteDownloadResponse(BaseModel):
    ok: bool
    deleted_id: str


class LinkManagedDownloadRequest(BaseModel):
    related_entity_type: str | None = None
    related_entity_id: int | None = None
    ingest_for_tc: bool | None = None
    tags: list[str] | None = None
