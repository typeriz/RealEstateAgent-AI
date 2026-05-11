from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.config import settings
from app.core.database import get_db
from app.schemas.walkthroughs import (
    PropertyWalkthroughListResponse,
    PropertyWalkthroughResponse,
    WalkthroughAssetListResponse,
    WalkthroughAttachRequest,
    WalkthroughConfigResponse,
    WalkthroughCreateRequest,
    WalkthroughMarketingCopyRequest,
    WalkthroughMarketingCopyResponse,
    WalkthroughProcessorHealthResponse,
    WalkthroughShareRequest,
    WalkthroughShareResponse,
    WalkthroughViewerResponse,
)
from app.services.gaussian_splat_processors import get_walkthrough_processor_health
from app.services.walkthroughs import (
    attach_manual_splat_asset,
    attach_video_to_walkthrough,
    attach_walkthrough_to_listing_or_lead,
    build_viewer_config,
    build_walkthrough_marketing_copy,
    create_property_walkthrough,
    create_walkthrough_processing_job,
    create_walkthrough_share_link,
    get_walkthrough,
    get_walkthrough_by_share_token,
    list_property_walkthroughs,
    read_public_asset_bytes,
    run_walkthrough_processing_job,
    serialize_walkthrough,
    serialize_walkthrough_asset,
    stream_walkthrough_upload_to_temp,
    walkthrough_config_payload,
)


router = APIRouter(
    prefix="/walkthroughs",
    tags=["walkthroughs"],
    dependencies=[Depends(require_current_user)],
)
public_router = APIRouter(prefix="/walkthroughs", tags=["walkthroughs"])


def _load_walkthrough_or_404(db: Session, walkthrough_id: str, current_user) -> object:
    walkthrough = get_walkthrough(
        db,
        walkthrough_id,
        team_id=current_user.team_id,
        user_id=current_user.id,
    )
    if walkthrough is None:
        raise HTTPException(status_code=404, detail="Walkthrough not found")
    return walkthrough


@router.get("/config", response_model=WalkthroughConfigResponse)
def get_walkthrough_config() -> WalkthroughConfigResponse:
    return WalkthroughConfigResponse(**walkthrough_config_payload())


@router.get("/processor-health", response_model=WalkthroughProcessorHealthResponse)
def get_walkthrough_processor_health_route() -> WalkthroughProcessorHealthResponse:
    return WalkthroughProcessorHealthResponse(**get_walkthrough_processor_health().to_dict())


@router.post("", response_model=PropertyWalkthroughResponse)
@router.post("/", response_model=PropertyWalkthroughResponse)
def create_walkthrough_route(
    request: WalkthroughCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughResponse:
    row = create_property_walkthrough(
        db,
        team_id=current_user.team_id,
        user_id=current_user.id,
        title=request.title,
        property_address=request.property_address,
        lead_id=request.lead_id,
        listing_id=request.listing_id,
    )
    return PropertyWalkthroughResponse(**serialize_walkthrough(db, row))


@router.get("", response_model=PropertyWalkthroughListResponse)
@router.get("/", response_model=PropertyWalkthroughListResponse)
def list_walkthroughs_route(
    listing_id: int | None = Query(default=None),
    lead_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughListResponse:
    rows = list_property_walkthroughs(
        db,
        team_id=current_user.team_id,
        user_id=current_user.id,
        listing_id=listing_id,
        lead_id=lead_id,
        status=status,
        limit=limit,
    )
    return PropertyWalkthroughListResponse(items=[PropertyWalkthroughResponse(**serialize_walkthrough(db, row)) for row in rows])


@router.get("/{walkthrough_id}", response_model=PropertyWalkthroughResponse)
def get_walkthrough_route(
    walkthrough_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    return PropertyWalkthroughResponse(**serialize_walkthrough(db, row))


@router.post("/{walkthrough_id}/video", response_model=PropertyWalkthroughResponse)
async def upload_walkthrough_video_route(
    walkthrough_id: str,
    video: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    temp_path, filename, mime_type, _size = await stream_walkthrough_upload_to_temp(video)
    row = attach_video_to_walkthrough(db, walkthrough=row, temp_path=temp_path, filename=filename, mime_type=mime_type)
    return PropertyWalkthroughResponse(**serialize_walkthrough(db, row))


@router.post("/{walkthrough_id}/process", response_model=PropertyWalkthroughResponse)
def process_walkthrough_route(
    walkthrough_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    job = create_walkthrough_processing_job(db, walkthrough=row)
    if settings.walkthrough_processing_enabled and job.status == "queued":
        background_tasks.add_task(run_walkthrough_processing_job, job.id)
    db.refresh(row)
    return PropertyWalkthroughResponse(**serialize_walkthrough(db, row))


@router.post("/{walkthrough_id}/splat-asset", response_model=PropertyWalkthroughResponse)
async def upload_manual_splat_asset_route(
    walkthrough_id: str,
    asset: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    row = await attach_manual_splat_asset(db, walkthrough=row, upload=asset)
    return PropertyWalkthroughResponse(**serialize_walkthrough(db, row))


@router.post("/{walkthrough_id}/attach", response_model=PropertyWalkthroughResponse)
def attach_walkthrough_route(
    walkthrough_id: str,
    request: WalkthroughAttachRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> PropertyWalkthroughResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    row = attach_walkthrough_to_listing_or_lead(
        db,
        walkthrough=row,
        listing_id=request.listing_id,
        lead_id=request.lead_id,
    )
    return PropertyWalkthroughResponse(**serialize_walkthrough(db, row))


@router.get("/{walkthrough_id}/assets", response_model=WalkthroughAssetListResponse)
def list_walkthrough_assets_route(
    walkthrough_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> WalkthroughAssetListResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    return WalkthroughAssetListResponse(
        items=[serialize_walkthrough_asset(db, asset) for asset in row_assets(db, row.id)]
    )


def row_assets(db: Session, walkthrough_id: str):
    from app.models.property_walkthrough import WalkthroughAsset

    return (
        db.query(WalkthroughAsset)
        .filter(WalkthroughAsset.walkthrough_id == walkthrough_id)
        .order_by(WalkthroughAsset.created_at.asc(), WalkthroughAsset.id.asc())
        .all()
    )


@router.get("/{walkthrough_id}/viewer", response_model=WalkthroughViewerResponse)
def get_walkthrough_viewer_route(
    walkthrough_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> WalkthroughViewerResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    return WalkthroughViewerResponse(**build_viewer_config(db, row))


@router.post("/{walkthrough_id}/marketing-copy", response_model=WalkthroughMarketingCopyResponse)
def generate_walkthrough_marketing_copy_route(
    walkthrough_id: str,
    request: WalkthroughMarketingCopyRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> WalkthroughMarketingCopyResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    return WalkthroughMarketingCopyResponse(**build_walkthrough_marketing_copy(db, row, channel=request.channel))


@router.post("/{walkthrough_id}/share-link", response_model=WalkthroughShareResponse)
def create_walkthrough_share_link_route(
    walkthrough_id: str,
    request: WalkthroughShareRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
) -> WalkthroughShareResponse:
    row = _load_walkthrough_or_404(db, walkthrough_id, current_user)
    token, expires_at = create_walkthrough_share_link(db, walkthrough=row, expires_in_hours=request.expires_in_hours)
    return WalkthroughShareResponse(
        token=token,
        public_url=f"{settings.frontend_base_url}/walkthroughs/tour/{token}",
        expires_at=expires_at,
    )


@public_router.get("/shared/{token}/viewer", response_model=WalkthroughViewerResponse)
def get_shared_walkthrough_viewer_route(token: str, db: Session = Depends(get_db)) -> WalkthroughViewerResponse:
    row = get_walkthrough_by_share_token(db, token)
    if row is None:
        raise HTTPException(status_code=404, detail="Walkthrough share link not found")
    return WalkthroughViewerResponse(**build_viewer_config(db, row, public_token=token))


@public_router.get("/shared/{token}/assets/{asset_id}/file")
def get_shared_walkthrough_asset_file_route(
    token: str,
    asset_id: str,
    disposition: Literal["inline", "attachment"] = Query(default="inline"),
    db: Session = Depends(get_db),
):
    content, mime_type, filename = read_public_asset_bytes(db, token=token, asset_id=asset_id)
    return Response(
        content=content,
        media_type=mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
    )
