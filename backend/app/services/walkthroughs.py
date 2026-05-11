from __future__ import annotations

import hashlib
import json
import mimetypes
import secrets
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import BASE_DIR, SessionLocal
from app.db import get_lead_by_id
from app.models.listing import Listing
from app.models.managed_download import ManagedDownload
from app.models.property_walkthrough import PropertyWalkthrough, WalkthroughAsset, WalkthroughProcessingJob
from app.services.downloads import (
    create_managed_download,
    create_managed_download_from_local_file,
    get_managed_download,
    read_download_bytes,
    resolve_storage_path,
    serialize_managed_download,
)
from app.services.gaussian_splat_processors import (
    SUPPORTED_SPLAT_EXTENSIONS,
    get_gaussian_splat_processor,
    get_walkthrough_processor_health,
    run_colmap_reconstruction,
)


VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov"}
VIDEO_MIME_TYPES = {"video/mp4", "video/webm", "video/quicktime", "video/mov", "application/octet-stream"}
SPLAT_MIME_TYPES = {"application/octet-stream", "model/ply", "text/plain"}
IN_FLIGHT_JOB_STATES = {
    "queued",
    "processing",
    "frames_extracted",
    "colmap_running",
    "colmap_complete",
    "splat_training",
    "splat_generated",
}
PROCESSOR_UNAVAILABLE_STATES = {
    "ffmpeg_missing",
    "colmap_missing",
    "opensplat_missing",
    "processor_not_configured",
    "processor_disabled",
    "unsupported_platform",
}
TERMINAL_JOB_STATES = {
    "ready",
    "failed",
    "processor_not_configured",
    "ffmpeg_missing",
    "colmap_missing",
    "opensplat_missing",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def walkthrough_storage_root() -> Path:
    root = Path(settings.walkthrough_storage_dir or (BASE_DIR / "walkthroughs")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _job_dir(job_id: str) -> Path:
    root = walkthrough_storage_root()
    path = (root / "jobs" / job_id).resolve()
    if path.parent != (root / "jobs").resolve() and root not in path.parents:
        raise HTTPException(status_code=400, detail="Invalid walkthrough job path")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _relative_to_walkthrough_root(path: Path) -> str:
    root = walkthrough_storage_root()
    resolved = path.resolve()
    if root != resolved and root not in resolved.parents:
        raise HTTPException(status_code=400, detail="Invalid walkthrough storage path")
    return resolved.relative_to(root).as_posix()


def _hash_share_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _asset_format(filename: str) -> str | None:
    suffix = Path(filename).suffix.lower().lstrip(".")
    return suffix or None


def _seconds_between(started_at: Any, completed_at: Any) -> float | None:
    if not started_at or not completed_at:
        return None
    try:
        return max((completed_at - started_at).total_seconds(), 0.0)
    except Exception:
        return None


def _clean_metric_value(value: Any) -> Any:
    if isinstance(value, Path):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(key): cleaned for key, item in value.items() if (cleaned := _clean_metric_value(item)) is not None}
    if isinstance(value, (list, tuple)):
        return [cleaned for item in value if (cleaned := _clean_metric_value(item)) is not None]
    return str(value)


def _merge_job_metadata(job: WalkthroughProcessingJob, updates: dict[str, Any]) -> None:
    current = dict(job.processing_metadata or {})
    for key, value in updates.items():
        cleaned = _clean_metric_value(value)
        if cleaned is not None:
            current[key] = cleaned
    job.processing_metadata = current


def _probe_video_duration_seconds(input_path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        completed = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                input_path.as_posix(),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except Exception:
        return None
    if completed.returncode != 0:
        return None
    try:
        return round(float((completed.stdout or "").strip()), 2)
    except ValueError:
        return None


def classify_walkthrough_quality(status: str, metrics: dict[str, Any] | None) -> dict[str, Any]:
    metrics = dict(metrics or {})
    warnings: list[str] = []
    if metrics.get("processor") == "manual_asset_upload":
        return {
            "estimate": "unknown",
            "warnings": ["This walkthrough uses a manually uploaded splat asset, so reconstruction quality metrics are not available."],
            "next_recommended_step": "Open the viewer and inspect the uploaded asset before sharing it with a client.",
        }
    if status in {"failed", "ffmpeg_missing", "colmap_missing", "opensplat_missing", "processor_not_configured"}:
        return {
            "estimate": "poor" if status == "failed" else "unknown",
            "warnings": ["Processing did not produce a viewer-ready Gaussian Splat asset."],
            "next_recommended_step": "Review the failure message, then retry with a slower, brighter walkthrough or upload an existing splat asset.",
        }
    if not metrics:
        return {
            "estimate": "unknown",
            "warnings": ["Quality metrics are not available for this walkthrough yet."],
            "next_recommended_step": "Open the viewer and confirm the walkthrough looks complete before sharing.",
        }

    frame_count = int(metrics.get("extracted_frame_count") or metrics.get("frame_count") or 0)
    registered_images = int(metrics.get("colmap_registered_images") or 0)
    sparse_points = int(metrics.get("colmap_sparse_points") or 0)
    output_size = int(metrics.get("splat_output_size_bytes") or 0)

    score = 0
    if frame_count >= 30:
        score += 2
    elif frame_count >= 12:
        score += 1
    else:
        warnings.append("Only a few frames were extracted; record more slowly or use a longer walkthrough.")

    if registered_images >= 20:
        score += 2
    elif registered_images >= 8:
        score += 1
    elif registered_images > 0:
        warnings.append(f"Only {registered_images} images were registered by COLMAP; add more overlap between rooms and turns.")
    else:
        warnings.append("COLMAP registration metrics are unavailable or very low.")

    if sparse_points >= 1500:
        score += 2
    elif sparse_points >= 300:
        score += 1
    elif sparse_points > 0:
        warnings.append(f"COLMAP produced only {sparse_points} sparse points; the 3D result may look incomplete.")
    else:
        warnings.append("Sparse point metrics are unavailable or very low.")

    if output_size >= 1_000_000:
        score += 2
    elif output_size >= 100_000:
        score += 1
    elif output_size > 0:
        warnings.append("The generated splat file is small; inspect the viewer before sharing.")
    else:
        warnings.append("No splat output size was recorded.")

    if score >= 7:
        estimate = "good"
    elif score >= 4:
        estimate = "fair"
    else:
        estimate = "poor"

    if estimate == "good":
        next_step = "Open the viewer, review the path through the home, then create a share link for the listing package."
    elif estimate == "fair":
        next_step = "Preview the walkthrough before sharing. If important rooms look incomplete, recapture with slower movement and more overlap."
    else:
        next_step = "Try a slower, brighter walkthrough with more overlap, or attach a higher-quality externally generated splat asset."
    return {"estimate": estimate, "warnings": warnings, "next_recommended_step": next_step}


def _walkthrough_query(db: Session, *, team_id: int | None, user_id: int | None):
    query = db.query(PropertyWalkthrough)
    if team_id is not None:
        return query.filter(PropertyWalkthrough.team_id == team_id)
    if user_id is not None:
        return query.filter(PropertyWalkthrough.user_id == user_id)
    return query


def get_walkthrough(db: Session, walkthrough_id: str, *, team_id: int | None, user_id: int | None) -> PropertyWalkthrough | None:
    return _walkthrough_query(db, team_id=team_id, user_id=user_id).filter(PropertyWalkthrough.id == walkthrough_id).first()


def _latest_job(db: Session, walkthrough_id: str) -> WalkthroughProcessingJob | None:
    return (
        db.query(WalkthroughProcessingJob)
        .filter(WalkthroughProcessingJob.walkthrough_id == walkthrough_id)
        .order_by(WalkthroughProcessingJob.created_at.desc(), WalkthroughProcessingJob.id.desc())
        .populate_existing()
        .first()
    )


def _assets(db: Session, walkthrough_id: str) -> list[WalkthroughAsset]:
    return (
        db.query(WalkthroughAsset)
        .filter(WalkthroughAsset.walkthrough_id == walkthrough_id)
        .order_by(WalkthroughAsset.created_at.asc(), WalkthroughAsset.id.asc())
        .all()
    )


def _asset_download(db: Session, asset: WalkthroughAsset) -> ManagedDownload | None:
    return db.query(ManagedDownload).filter(ManagedDownload.id == asset.managed_download_id).first()


def _download_file_url(download_id: str) -> str:
    return f"/api/downloads/{download_id}/file?disposition=inline"


def serialize_walkthrough_asset(
    db: Session,
    asset: WalkthroughAsset,
    *,
    public_token: str | None = None,
) -> dict[str, Any]:
    download = _asset_download(db, asset)
    file_url = (
        f"/api/walkthroughs/shared/{public_token}/assets/{asset.id}/file"
        if public_token
        else _download_file_url(asset.managed_download_id)
    )
    return {
        "id": asset.id,
        "walkthrough_id": asset.walkthrough_id,
        "managed_download_id": asset.managed_download_id,
        "asset_type": asset.asset_type,
        "filename": asset.filename,
        "mime_type": asset.mime_type,
        "file_url": file_url,
        "public_or_signed_url": file_url,
        "size_bytes": int(asset.size_bytes or 0),
        "asset_format": (asset.asset_metadata or {}).get("asset_format") or _asset_format(asset.filename),
        "metadata": dict(asset.asset_metadata or {}),
        "created_at": _utc_iso(asset.created_at),
        "download": serialize_managed_download(download) if download and not public_token else None,
    }


def serialize_processing_job(job: WalkthroughProcessingJob | None) -> dict[str, Any] | None:
    if job is None:
        return None
    metrics = dict(job.processing_metadata or {})
    if job.frame_count and "extracted_frame_count" not in metrics:
        metrics["extracted_frame_count"] = int(job.frame_count or 0)
    duration = _seconds_between(job.started_at, job.completed_at)
    if duration is not None:
        metrics["processing_duration_seconds"] = round(duration, 2)
    quality = classify_walkthrough_quality(job.status, metrics)
    return {
        "id": job.id,
        "walkthrough_id": job.walkthrough_id,
        "status": job.status,
        "processor_type": job.processor_type,
        "viewer_asset_file_id": job.viewer_asset_file_id,
        "viewer_asset_url": _download_file_url(job.viewer_asset_file_id) if job.viewer_asset_file_id else job.viewer_asset_url,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "progress_percent": int(job.progress_percent or 0),
        "frame_count": int(job.frame_count or 0),
        "metrics": metrics,
        "quality_estimate": quality["estimate"],
        "quality_warnings": quality["warnings"],
        "next_recommended_step": quality["next_recommended_step"],
        "created_at": _utc_iso(job.created_at),
        "started_at": _utc_iso(job.started_at),
        "completed_at": _utc_iso(job.completed_at),
    }


def serialize_walkthrough(db: Session, walkthrough: PropertyWalkthrough, *, include_assets: bool = True) -> dict[str, Any]:
    return {
        "id": walkthrough.id,
        "lead_id": walkthrough.lead_id,
        "listing_id": walkthrough.listing_id,
        "title": walkthrough.title,
        "property_address": walkthrough.property_address,
        "source_video_file_id": walkthrough.source_video_file_id,
        "status": walkthrough.status,
        "processing_job": serialize_processing_job(_latest_job(db, walkthrough.id)),
        "assets": [serialize_walkthrough_asset(db, asset) for asset in _assets(db, walkthrough.id)] if include_assets else [],
        "share_enabled": bool(walkthrough.share_enabled),
        "share_expires_at": walkthrough.share_expires_at,
        "created_at": walkthrough.created_at,
        "updated_at": walkthrough.updated_at,
    }


def _validate_listing_scope(db: Session, listing_id: int | None, *, team_id: int | None) -> None:
    if listing_id is None:
        return
    query = db.query(Listing).filter(Listing.id == listing_id)
    if team_id is not None:
        query = query.filter(Listing.team_id == team_id)
    if query.first() is None:
        raise HTTPException(status_code=404, detail="Listing not found")


def _validate_lead_scope(db: Session, lead_id: int | None, *, team_id: int | None) -> None:
    if lead_id is None:
        return
    if get_lead_by_id(db, lead_id, team_id=team_id) is None:
        raise HTTPException(status_code=404, detail="Lead not found")


def create_property_walkthrough(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    title: str,
    property_address: str | None = None,
    lead_id: int | None = None,
    listing_id: int | None = None,
) -> PropertyWalkthrough:
    if not settings.walkthroughs_enabled:
        raise HTTPException(status_code=404, detail="Property walkthroughs are disabled.")
    _validate_listing_scope(db, listing_id, team_id=team_id)
    _validate_lead_scope(db, lead_id, team_id=team_id)
    row = PropertyWalkthrough(
        id=uuid4().hex,
        team_id=team_id,
        user_id=user_id,
        lead_id=lead_id,
        listing_id=listing_id,
        title=title.strip(),
        property_address=(property_address or "").strip() or None,
        status="draft",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_property_walkthroughs(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    listing_id: int | None = None,
    lead_id: int | None = None,
    status: str | None = None,
    limit: int = 40,
) -> list[PropertyWalkthrough]:
    query = _walkthrough_query(db, team_id=team_id, user_id=user_id)
    if listing_id is not None:
        query = query.filter(PropertyWalkthrough.listing_id == listing_id)
    if lead_id is not None:
        query = query.filter(PropertyWalkthrough.lead_id == lead_id)
    if status:
        query = query.filter(PropertyWalkthrough.status == status)
    return query.order_by(PropertyWalkthrough.created_at.desc(), PropertyWalkthrough.id.desc()).limit(limit).all()


def _validate_video_upload(upload: UploadFile) -> tuple[str, str, int]:
    filename = Path(upload.filename or "walkthrough-video").name
    extension = Path(filename).suffix.lower()
    mime_type = (upload.content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream").split(";", 1)[0].lower()
    if extension not in VIDEO_EXTENSIONS and mime_type not in VIDEO_MIME_TYPES:
        raise HTTPException(status_code=400, detail="Upload an MP4, WebM, or MOV walkthrough video.")
    max_bytes = int(settings.walkthrough_max_video_size_mb) * 1024 * 1024
    return filename, mime_type, max_bytes


async def stream_walkthrough_upload_to_temp(upload: UploadFile) -> tuple[Path, str, str, int]:
    filename, mime_type, max_bytes = _validate_video_upload(upload)
    temp_dir = Path(tempfile.mkdtemp(prefix="walkthrough-upload-"))
    temp_path = temp_dir / filename
    size = 0
    try:
        with temp_path.open("wb") as handle:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(status_code=400, detail=f"Walkthrough videos must be {settings.walkthrough_max_video_size_mb} MB or smaller.")
                handle.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="The selected walkthrough video is empty.")
        return temp_path, filename, mime_type, size
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def _create_asset_for_download(
    db: Session,
    *,
    walkthrough_id: str,
    download: ManagedDownload,
    asset_type: str,
    metadata: dict[str, Any] | None = None,
) -> WalkthroughAsset:
    asset = WalkthroughAsset(
        id=uuid4().hex,
        walkthrough_id=walkthrough_id,
        managed_download_id=download.id,
        asset_type=asset_type,
        filename=download.filename,
        mime_type=download.mime_type,
        storage_path=download.storage_path,
        size_bytes=int(download.file_size or 0),
        asset_metadata=metadata or {},
    )
    db.add(asset)
    db.flush()
    return asset


def attach_video_to_walkthrough(
    db: Session,
    *,
    walkthrough: PropertyWalkthrough,
    temp_path: Path,
    filename: str,
    mime_type: str,
) -> PropertyWalkthrough:
    try:
        download = create_managed_download_from_local_file(
            db,
            filename=filename,
            original_filename=filename,
            source_path=temp_path,
            mime_type=mime_type,
            source_label="walkthrough_source_video",
            created_by="walkthrough_upload",
            category="walkthrough_video",
            team_id=walkthrough.team_id,
            user_id=walkthrough.user_id,
            related_entity_type="walkthrough",
            tags=["walkthrough", walkthrough.id, "source-video"],
            assistant_accessible=True,
            move=True,
        )
    finally:
        shutil.rmtree(temp_path.parent, ignore_errors=True)
    _create_asset_for_download(
        db,
        walkthrough_id=walkthrough.id,
        download=download,
        asset_type="video",
        metadata={"role": "source_video"},
    )
    walkthrough.source_video_file_id = download.id
    walkthrough.status = "uploaded"
    db.add(walkthrough)
    db.commit()
    db.refresh(walkthrough)
    return walkthrough


def _set_job_state(
    db: Session,
    *,
    walkthrough: PropertyWalkthrough,
    job: WalkthroughProcessingJob,
    status: str,
    progress_percent: int,
    error_code: str | None = None,
    error_message: str | None = None,
    frame_count: int | None = None,
    viewer_asset_file_id: str | None = None,
    metadata_updates: dict[str, Any] | None = None,
) -> None:
    now = _utc_now()
    job.status = status
    job.progress_percent = progress_percent
    job.error_code = error_code
    job.error_message = error_message
    if frame_count is not None:
        job.frame_count = frame_count
    if viewer_asset_file_id is not None:
        job.viewer_asset_file_id = viewer_asset_file_id
        job.viewer_asset_url = _download_file_url(viewer_asset_file_id)
    if metadata_updates:
        _merge_job_metadata(job, metadata_updates)
    if status in {"processing", "frames_extracted", "colmap_running", "colmap_complete", "splat_training", "splat_generated"} and job.started_at is None:
        job.started_at = now
    if status in TERMINAL_JOB_STATES:
        job.completed_at = now
    walkthrough.status = status
    if status in TERMINAL_JOB_STATES:
        duration = _seconds_between(job.started_at, job.completed_at)
        if duration is not None:
            _merge_job_metadata(job, {"processing_duration_seconds": round(duration, 2)})
    db.add(job)
    db.add(walkthrough)
    db.commit()


def create_walkthrough_processing_job(db: Session, *, walkthrough: PropertyWalkthrough) -> WalkthroughProcessingJob:
    if not walkthrough.source_video_file_id:
        raise HTTPException(status_code=400, detail="Upload or record a walkthrough video before processing.")
    processor = get_gaussian_splat_processor()
    processor_health = get_walkthrough_processor_health()
    existing_job = _latest_job(db, walkthrough.id)
    if existing_job is not None and existing_job.input_video_file_id == walkthrough.source_video_file_id:
        should_reuse_existing = existing_job.status in IN_FLIGHT_JOB_STATES or existing_job.status == "ready"
        if existing_job.status in PROCESSOR_UNAVAILABLE_STATES and processor_health.status != "ready":
            should_reuse_existing = True
        if should_reuse_existing:
            walkthrough.processing_job_id = existing_job.id
            walkthrough.status = existing_job.status
            db.add(walkthrough)
            db.commit()
            db.refresh(existing_job)
            db.refresh(walkthrough)
            return existing_job

    job = WalkthroughProcessingJob(
        id=uuid4().hex,
        walkthrough_id=walkthrough.id,
        status="queued",
        processor_type=processor.processor_type,
        input_video_file_id=walkthrough.source_video_file_id,
        progress_percent=5,
        processing_metadata={"processor": processor.processor_type},
    )
    db.add(job)
    db.flush()
    walkthrough.processing_job_id = job.id
    walkthrough.status = "queued"
    db.add(walkthrough)
    db.commit()
    db.refresh(job)
    db.refresh(walkthrough)
    if not settings.walkthrough_processing_enabled:
        _set_job_state(
            db,
            walkthrough=walkthrough,
            job=job,
            status="processor_not_configured",
            progress_percent=0,
            error_code="processing_disabled",
            error_message="Walkthrough processing is disabled. Enable WALKTHROUGH_PROCESSING_ENABLED and configure a processor, or upload an existing splat asset.",
        )
        db.refresh(job)
        db.refresh(walkthrough)
    return job


def _register_frame_outputs(
    db: Session,
    *,
    walkthrough: PropertyWalkthrough,
    frames_dir: Path,
    thumbnail_path: Path | None,
    frame_count: int,
) -> None:
    archive_path = frames_dir.parent / "frames.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for frame in sorted(frames_dir.glob("*.jpg")):
            archive.write(frame, arcname=frame.name)
    frame_download = create_managed_download_from_local_file(
        db,
        filename="walkthrough-frames.zip",
        source_path=archive_path,
        mime_type="application/zip",
        source_label="walkthrough_processing",
        created_by="walkthrough_processor",
        category="walkthrough_frame_set",
        team_id=walkthrough.team_id,
        user_id=walkthrough.user_id,
        related_entity_type="walkthrough",
        tags=["walkthrough", walkthrough.id, "frames"],
        assistant_accessible=True,
        move=False,
    )
    _create_asset_for_download(
        db,
        walkthrough_id=walkthrough.id,
        download=frame_download,
        asset_type="frame_set",
        metadata={"frame_count": frame_count},
    )
    if thumbnail_path and thumbnail_path.exists():
        thumbnail_download = create_managed_download_from_local_file(
            db,
            filename="walkthrough-thumbnail.jpg",
            source_path=thumbnail_path,
            mime_type="image/jpeg",
            source_label="walkthrough_processing",
            created_by="walkthrough_processor",
            category="walkthrough_thumbnail",
            team_id=walkthrough.team_id,
            user_id=walkthrough.user_id,
            related_entity_type="walkthrough",
            tags=["walkthrough", walkthrough.id, "thumbnail"],
            assistant_accessible=True,
            move=False,
        )
        _create_asset_for_download(
            db,
            walkthrough_id=walkthrough.id,
            download=thumbnail_download,
            asset_type="thumbnail",
            metadata={"role": "preview"},
        )
    db.commit()


def _extract_frames(db: Session, *, walkthrough: PropertyWalkthrough, job: WalkthroughProcessingJob, input_path: Path, job_root: Path) -> int:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        _set_job_state(
            db,
            walkthrough=walkthrough,
            job=job,
            status="ffmpeg_missing",
            progress_percent=0,
            error_code="ffmpeg_missing",
            error_message="ffmpeg is required to extract walkthrough frames but was not found on PATH.",
        )
        return 0

    frames_dir = job_root / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old_frame in frames_dir.glob("frame_*.jpg"):
        old_frame.unlink(missing_ok=True)
    interval = max(float(settings.walkthrough_frame_interval_seconds or 2.0), 0.25)
    max_frames = max(
        min(
            int(settings.walkthrough_max_frames or 300),
            int(settings.walkthrough_local_processor_max_frames or settings.walkthrough_max_frames or 300),
        ),
        1,
    )
    frame_pattern = frames_dir / "frame_%06d.jpg"
    duration_seconds = _probe_video_duration_seconds(input_path)
    source_size_bytes = input_path.stat().st_size if input_path.exists() else None
    command = [
        ffmpeg,
        "-y",
        "-i",
        input_path.as_posix(),
        "-vf",
        f"fps=1/{interval}",
        "-vframes",
        str(max_frames),
        frame_pattern.as_posix(),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60 * 10)
    if completed.returncode != 0:
        _set_job_state(
            db,
            walkthrough=walkthrough,
            job=job,
            status="failed",
            progress_percent=20,
            error_code="frame_extraction_failed",
            error_message=(completed.stderr or completed.stdout or "ffmpeg could not extract frames from this video.").strip()[:2000],
        )
        return 0
    frame_count = len(list(frames_dir.glob("*.jpg")))
    if frame_count == 0:
        _set_job_state(
            db,
            walkthrough=walkthrough,
            job=job,
            status="failed",
            progress_percent=20,
            error_code="no_frames_extracted",
            error_message="ffmpeg completed but did not extract any frames from this video.",
        )
        return 0

    thumbnail_path = job_root / "thumbnail.jpg"
    subprocess.run(
        [ffmpeg, "-y", "-i", input_path.as_posix(), "-frames:v", "1", thumbnail_path.as_posix()],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    job.extracted_frames_path = _relative_to_walkthrough_root(frames_dir)
    _register_frame_outputs(db, walkthrough=walkthrough, frames_dir=frames_dir, thumbnail_path=thumbnail_path, frame_count=frame_count)
    _set_job_state(
        db,
        walkthrough=walkthrough,
        job=job,
        status="frames_extracted",
        progress_percent=55,
        frame_count=frame_count,
        metadata_updates={
            "source_video_duration_seconds": duration_seconds,
            "source_video_size_bytes": source_size_bytes,
            "extracted_frame_count": frame_count,
            "frame_interval_seconds": interval,
            "max_frames": max_frames,
        },
    )
    return frame_count


def _register_splat_result(db: Session, *, walkthrough: PropertyWalkthrough, job: WalkthroughProcessingJob, asset_path: Path) -> ManagedDownload:
    detected_mime = mimetypes.guess_type(asset_path.name)[0] or "application/octet-stream"
    download = create_managed_download_from_local_file(
        db,
        filename=asset_path.name,
        source_path=asset_path,
        mime_type=detected_mime,
        source_label="walkthrough_processing",
        created_by="walkthrough_processor",
        category="walkthrough_splat",
        team_id=walkthrough.team_id,
        user_id=walkthrough.user_id,
        related_entity_type="walkthrough",
        tags=["walkthrough", walkthrough.id, "gaussian-splat"],
        assistant_accessible=True,
        move=False,
    )
    _create_asset_for_download(
        db,
        walkthrough_id=walkthrough.id,
        download=download,
        asset_type="gaussian_splat",
        metadata={
            "asset_format": _asset_format(download.filename),
            "source": "processor",
            "size_bytes": int(download.file_size or 0),
        },
    )
    job.splat_asset_path = _relative_to_walkthrough_root(asset_path)
    _create_viewer_config_asset(db, walkthrough=walkthrough, splat_download=download)
    db.commit()
    return download


def run_walkthrough_processing_job(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.query(WalkthroughProcessingJob).filter(WalkthroughProcessingJob.id == job_id).first()
        if job is None:
            return
        walkthrough = db.query(PropertyWalkthrough).filter(PropertyWalkthrough.id == job.walkthrough_id).first()
        if walkthrough is None:
            return
        if job.status in TERMINAL_JOB_STATES and job.status != "failed":
            return
        video = get_managed_download(db, str(job.input_video_file_id), team_id=walkthrough.team_id, user_id=walkthrough.user_id)
        if video is None:
            _set_job_state(
                db,
                walkthrough=walkthrough,
                job=job,
                status="failed",
                progress_percent=0,
                error_code="source_video_missing",
                error_message="The source walkthrough video could not be found.",
            )
            return

        job_root = _job_dir(job.id)
        source_dir = job_root / "source"
        logs_dir = job_root / "logs"
        colmap_dir = job_root / "colmap"
        output_dir = job_root / "splat"
        source_dir.mkdir(parents=True, exist_ok=True)
        logs_dir.mkdir(parents=True, exist_ok=True)
        input_path = resolve_storage_path(video)
        job.input_video_path = _relative_to_walkthrough_root(source_dir / "source-video.ref")
        _set_job_state(db, walkthrough=walkthrough, job=job, status="processing", progress_percent=15)
        frame_count = _extract_frames(db, walkthrough=walkthrough, job=job, input_path=input_path, job_root=job_root)
        if frame_count <= 0:
            return

        processor = get_gaussian_splat_processor()
        job.processor_type = processor.processor_type
        if processor.requires_colmap:
            health = get_walkthrough_processor_health()
            if health.status in {"colmap_missing", "opensplat_missing", "unsupported_platform"}:
                status = health.status if health.status in {"colmap_missing", "opensplat_missing"} else "processor_not_configured"
                _set_job_state(
                    db,
                    walkthrough=walkthrough,
                    job=job,
                    status=status,
                    progress_percent=60,
                    error_code=health.status,
                    error_message=health.message,
                    frame_count=frame_count,
                )
                return

            _set_job_state(
                db,
                walkthrough=walkthrough,
                job=job,
                status="colmap_running",
                progress_percent=35,
                frame_count=frame_count,
            )
            colmap_result = run_colmap_reconstruction(job_root / "frames", colmap_dir, logs_dir)
            if colmap_result.status != "colmap_complete":
                _set_job_state(
                    db,
                    walkthrough=walkthrough,
                    job=job,
                    status=colmap_result.status if colmap_result.status == "colmap_missing" else "failed",
                    progress_percent=55,
                    error_code=colmap_result.error_code or "colmap_failed",
                    error_message=colmap_result.error_message or "COLMAP reconstruction failed.",
                    frame_count=frame_count,
                )
                return
            _set_job_state(
                db,
                walkthrough=walkthrough,
                job=job,
                status="colmap_complete",
                progress_percent=70,
                frame_count=frame_count,
                metadata_updates=colmap_result.metadata,
            )
            _set_job_state(
                db,
                walkthrough=walkthrough,
                job=job,
                status="splat_training",
                progress_percent=82,
                frame_count=frame_count,
            )
            result = processor.process_colmap_project(colmap_dir, output_dir, logs_dir=logs_dir)
        else:
            result = processor.process_frames(job_root / "frames", output_dir, logs_dir=logs_dir)

        if result.status in PROCESSOR_UNAVAILABLE_STATES or result.status in {"opensplat_missing", "colmap_missing"}:
            status = result.status if result.status in {"colmap_missing", "opensplat_missing"} else "processor_not_configured"
            _set_job_state(
                db,
                walkthrough=walkthrough,
                job=job,
                status=status,
                progress_percent=60,
                error_code=result.error_code or "processor_not_configured",
                error_message=result.error_message or "Gaussian Splat processor is not configured.",
                frame_count=frame_count,
            )
            return
        if result.status == "failed" or result.asset_path is None:
            _set_job_state(
                db,
                walkthrough=walkthrough,
                job=job,
                status="failed",
                progress_percent=70,
                error_code=result.error_code or "processor_failed",
                error_message=result.error_message or "Gaussian Splat processor failed.",
                frame_count=frame_count,
            )
            return

        _set_job_state(
            db,
            walkthrough=walkthrough,
            job=job,
            status="splat_generated",
            progress_percent=92,
            frame_count=frame_count,
            metadata_updates=result.metadata,
        )
        download = _register_splat_result(db, walkthrough=walkthrough, job=job, asset_path=result.asset_path)
        _set_job_state(
            db,
            walkthrough=walkthrough,
            job=job,
            status="ready",
            progress_percent=100,
            frame_count=frame_count,
            viewer_asset_file_id=download.id,
        )


def _validate_splat_upload(upload: UploadFile) -> tuple[str, str]:
    filename = Path(upload.filename or "walkthrough.splat").name
    extension = Path(filename).suffix.lower()
    mime_type = (upload.content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream").split(";", 1)[0].lower()
    if extension not in SUPPORTED_SPLAT_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Upload a supported .splat, .ksplat, or .ply asset.")
    if mime_type not in SPLAT_MIME_TYPES and not mime_type.startswith("application/"):
        raise HTTPException(status_code=400, detail="The selected splat asset type is not supported.")
    return filename, mime_type


def _create_viewer_config_asset(db: Session, *, walkthrough: PropertyWalkthrough, splat_download: ManagedDownload) -> None:
    payload = {
        "walkthrough_id": walkthrough.id,
        "status": "ready",
        "asset": {
            "managed_download_id": splat_download.id,
            "filename": splat_download.filename,
            "asset_format": _asset_format(splat_download.filename),
            "url": _download_file_url(splat_download.id),
        },
        "fallback_video_file_id": walkthrough.source_video_file_id,
        "created_at": _utc_now().isoformat(),
    }
    config_download = create_managed_download(
        db,
        filename="walkthrough-viewer-config.json",
        content=json.dumps(payload, indent=2).encode("utf-8"),
        mime_type="application/json",
        source_label="walkthrough_viewer",
        created_by="walkthrough_processor",
        category="walkthrough_viewer_config",
        team_id=walkthrough.team_id,
        user_id=walkthrough.user_id,
        related_entity_type="walkthrough",
        tags=["walkthrough", walkthrough.id, "viewer-config"],
        assistant_accessible=True,
    )
    _create_asset_for_download(
        db,
        walkthrough_id=walkthrough.id,
        download=config_download,
        asset_type="viewer_config",
        metadata={"role": "viewer_config", "asset_download_id": splat_download.id},
    )


async def attach_manual_splat_asset(db: Session, *, walkthrough: PropertyWalkthrough, upload: UploadFile) -> PropertyWalkthrough:
    if not settings.walkthrough_manual_splat_upload_enabled:
        raise HTTPException(status_code=400, detail="Manual splat upload is disabled.")
    filename, mime_type = _validate_splat_upload(upload)
    content = await upload.read()
    if not content:
        raise HTTPException(status_code=400, detail="The selected splat asset is empty.")
    max_bytes = max(int(settings.walkthrough_max_video_size_mb), 1) * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail=f"Walkthrough assets must be {settings.walkthrough_max_video_size_mb} MB or smaller.")
    download = create_managed_download(
        db,
        filename=filename,
        original_filename=filename,
        content=content,
        mime_type=mime_type,
        source_label="walkthrough_manual_splat",
        created_by="manual_upload",
        category="walkthrough_splat",
        team_id=walkthrough.team_id,
        user_id=walkthrough.user_id,
        related_entity_type="walkthrough",
        tags=["walkthrough", walkthrough.id, "gaussian-splat", "manual"],
        assistant_accessible=True,
    )
    _create_asset_for_download(
        db,
        walkthrough_id=walkthrough.id,
        download=download,
        asset_type="gaussian_splat",
        metadata={"asset_format": _asset_format(download.filename), "source": "manual_upload"},
    )
    _create_viewer_config_asset(db, walkthrough=walkthrough, splat_download=download)

    job = _latest_job(db, walkthrough.id)
    if job is None:
        job = WalkthroughProcessingJob(
            id=uuid4().hex,
            walkthrough_id=walkthrough.id,
            status="ready",
            processor_type="manual_asset_upload",
            input_video_file_id=walkthrough.source_video_file_id,
            viewer_asset_file_id=download.id,
            viewer_asset_url=_download_file_url(download.id),
            progress_percent=100,
            processing_metadata={
                "processor": "manual_asset_upload",
                "viewer_asset_format": _asset_format(download.filename),
                "splat_output_size_bytes": int(download.file_size or 0),
            },
            completed_at=_utc_now(),
        )
        db.add(job)
        db.flush()
        walkthrough.processing_job_id = job.id
    else:
        job.status = "ready"
        job.processor_type = "manual_asset_upload"
        job.viewer_asset_file_id = download.id
        job.viewer_asset_url = _download_file_url(download.id)
        job.progress_percent = 100
        job.error_code = None
        job.error_message = None
        _merge_job_metadata(
            job,
            {
                "processor": "manual_asset_upload",
                "viewer_asset_format": _asset_format(download.filename),
                "splat_output_size_bytes": int(download.file_size or 0),
            },
        )
        job.completed_at = _utc_now()
        db.add(job)
    walkthrough.status = "ready"
    db.add(walkthrough)
    db.commit()
    db.refresh(walkthrough)
    return walkthrough


def _latest_asset(db: Session, walkthrough_id: str, asset_type: str) -> WalkthroughAsset | None:
    return (
        db.query(WalkthroughAsset)
        .filter(WalkthroughAsset.walkthrough_id == walkthrough_id, WalkthroughAsset.asset_type == asset_type)
        .order_by(WalkthroughAsset.created_at.desc(), WalkthroughAsset.id.desc())
        .first()
    )


def build_viewer_config(db: Session, walkthrough: PropertyWalkthrough, *, public_token: str | None = None) -> dict[str, Any]:
    splat = _latest_asset(db, walkthrough.id, "gaussian_splat")
    video = _latest_asset(db, walkthrough.id, "video")
    job = _latest_job(db, walkthrough.id)
    serialized_job = serialize_processing_job(job)
    quality_payload = {
        "estimate": serialized_job["quality_estimate"] if serialized_job else "unknown",
        "warnings": serialized_job["quality_warnings"] if serialized_job else ["Quality metrics are not available for this walkthrough yet."],
        "next_recommended_step": serialized_job["next_recommended_step"] if serialized_job else "Open the viewer and confirm the walkthrough looks complete before sharing.",
        "metrics": serialized_job["metrics"] if serialized_job else {},
        "viewer_fallback_available": bool(video),
    }
    viewer_asset = None
    if splat is not None:
        asset_payload = serialize_walkthrough_asset(db, splat, public_token=public_token)
        viewer_asset = {
            "asset_id": splat.id,
            "managed_download_id": splat.managed_download_id,
            "asset_format": asset_payload["asset_format"] or "splat",
            "mime_type": splat.mime_type,
            "url": asset_payload["file_url"],
            "filename": splat.filename,
        }
    fallback_video_url = None
    if video is not None:
        fallback_video_url = (
            f"/api/walkthroughs/shared/{public_token}/assets/{video.id}/file"
            if public_token
            else _download_file_url(video.managed_download_id)
        )
    message = None
    if walkthrough.status in {"processor_not_configured", "ffmpeg_missing", "colmap_missing", "opensplat_missing"}:
        message = job.error_message if job else "Gaussian Splat processing is not configured."
    elif viewer_asset is None:
        message = "No supported Gaussian Splat asset is attached yet."
    return {
        "status": walkthrough.status,
        "walkthrough": {
            "id": walkthrough.id,
            "title": walkthrough.title,
            "property_address": walkthrough.property_address,
            "listing_id": walkthrough.listing_id,
            "lead_id": walkthrough.lead_id,
            "status": walkthrough.status,
        },
        "viewer_asset": viewer_asset,
        "fallback_video_url": fallback_video_url,
        "quality": quality_payload,
        "message": message,
    }


def attach_walkthrough_to_listing_or_lead(
    db: Session,
    *,
    walkthrough: PropertyWalkthrough,
    listing_id: int | None = None,
    lead_id: int | None = None,
) -> PropertyWalkthrough:
    _validate_listing_scope(db, listing_id, team_id=walkthrough.team_id)
    _validate_lead_scope(db, lead_id, team_id=walkthrough.team_id)
    if listing_id is not None:
        walkthrough.listing_id = listing_id
    if lead_id is not None:
        walkthrough.lead_id = lead_id
    db.add(walkthrough)
    db.commit()
    db.refresh(walkthrough)
    return walkthrough


def create_walkthrough_share_link(db: Session, *, walkthrough: PropertyWalkthrough, expires_in_hours: int | None = None) -> tuple[str, datetime]:
    ttl_hours = int(expires_in_hours or settings.walkthrough_share_link_ttl_hours or 168)
    token = secrets.token_urlsafe(32)
    expires_at = _utc_now() + timedelta(hours=ttl_hours)
    walkthrough.share_token_hash = _hash_share_token(token)
    walkthrough.share_enabled = True
    walkthrough.share_expires_at = expires_at
    walkthrough.last_shared_at = _utc_now()
    db.add(walkthrough)
    db.commit()
    db.refresh(walkthrough)
    return token, expires_at


def get_walkthrough_by_share_token(db: Session, token: str) -> PropertyWalkthrough | None:
    token_hash = _hash_share_token(token)
    row = (
        db.query(PropertyWalkthrough)
        .filter(PropertyWalkthrough.share_token_hash == token_hash, PropertyWalkthrough.share_enabled.is_(True))
        .first()
    )
    if row is None:
        return None
    if row.share_expires_at is not None:
        expires = row.share_expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < _utc_now():
            return None
    return row


def get_public_asset_download(db: Session, *, token: str, asset_id: str) -> tuple[WalkthroughAsset, ManagedDownload]:
    walkthrough = get_walkthrough_by_share_token(db, token)
    if walkthrough is None:
        raise HTTPException(status_code=404, detail="Walkthrough share link not found")
    asset = (
        db.query(WalkthroughAsset)
        .filter(WalkthroughAsset.id == asset_id, WalkthroughAsset.walkthrough_id == walkthrough.id)
        .first()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Walkthrough asset not found")
    download = _asset_download(db, asset)
    if download is None:
        raise HTTPException(status_code=404, detail="Walkthrough asset file not found")
    return asset, download


def read_public_asset_bytes(db: Session, *, token: str, asset_id: str) -> tuple[bytes, str, str]:
    asset, download = get_public_asset_download(db, token=token, asset_id=asset_id)
    return read_download_bytes(download), download.mime_type or "application/octet-stream", asset.filename


def build_walkthrough_marketing_copy(db: Session, walkthrough: PropertyWalkthrough, *, channel: str = "listing") -> dict[str, Any]:
    listing = db.query(Listing).filter(Listing.id == walkthrough.listing_id).first() if walkthrough.listing_id else None
    address = walkthrough.property_address or (listing.address if listing else "the property")
    viewer_available = walkthrough.status == "ready"
    tour_phrase = "Includes an immersive 3D walkthrough" if viewer_available else "Walkthrough video is saved and awaiting 3D tour processing"
    if channel == "social":
        subject = "Social caption"
        body = f"Step inside {address} from anywhere. {tour_phrase}, giving buyers a clearer sense of flow, light, and room-to-room connection before the showing."
    elif channel == "email":
        subject = f"3D walkthrough for {address}"
        body = f"Hi,\n\nI prepared a walkthrough experience for {address}. {tour_phrase}. It is a useful preview before scheduling an in-person visit, especially for layout and natural-light questions.\n\nBest,"
    else:
        subject = f"Listing copy for {address}"
        body = f"{address} is presented with a modern walkthrough package for buyers who want to understand the home before they arrive. {tour_phrase}, pairing listing copy with a richer sense of the property's layout and marketing story."
    return {
        "channel": channel,
        "subject": subject,
        "body": body,
        "walkthrough_id": walkthrough.id,
        "listing_id": walkthrough.listing_id,
    }


def walkthrough_config_payload() -> dict[str, Any]:
    processor_health = get_walkthrough_processor_health()
    return {
        "enabled": bool(settings.walkthroughs_enabled),
        "processing_enabled": bool(settings.walkthrough_processing_enabled),
        "manual_splat_upload_enabled": bool(settings.walkthrough_manual_splat_upload_enabled),
        "max_video_size_mb": int(settings.walkthrough_max_video_size_mb),
        "frame_interval_seconds": float(settings.walkthrough_frame_interval_seconds),
        "max_frames": int(settings.walkthrough_max_frames),
        "processor": settings.walkthrough_processor,
        "local_processor": settings.walkthrough_local_processor,
        "local_processor_output_format": settings.walkthrough_local_processor_output_format,
        "processor_health": processor_health.to_dict(),
    }
