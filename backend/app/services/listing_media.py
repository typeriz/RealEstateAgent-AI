from __future__ import annotations

import base64
import imghdr
import re
import uuid
from pathlib import Path

from app.schemas.listings import ListingImagePayload


STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"


def ensure_upload_dir() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def save_listing_images(images: list[ListingImagePayload], public_base_url: str) -> list[str]:
    ensure_upload_dir()
    saved_urls: list[str] = []

    for image in images:
        saved_urls.append(_save_single_image(image, public_base_url))

    return saved_urls


def _save_single_image(image: ListingImagePayload, public_base_url: str) -> str:
    match = re.match(r"^data:(?P<mime>[\w/+.-]+);base64,(?P<data>.+)$", image.data_url, re.DOTALL)
    if not match:
        raise ValueError(f"Invalid data URL for {image.filename}")

    raw = base64.b64decode(match.group("data"))
    extension = _guess_extension(raw, image.content_type)
    filename = f"{uuid.uuid4().hex}.{extension}"
    target = UPLOAD_DIR / filename
    target.write_bytes(raw)

    clean_base = public_base_url.rstrip("/")
    return f"{clean_base}/uploads/{filename}"


def _guess_extension(raw: bytes, content_type: str) -> str:
    inferred = imghdr.what(None, h=raw)
    if inferred in {"jpeg", "png", "gif", "webp"}:
        return "jpg" if inferred == "jpeg" else inferred

    mime_map = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "image/gif": "gif",
    }
    return mime_map.get(content_type.lower(), "jpg")
