from fastapi import HTTPException

from app.core.config import settings


def ensure_multi_user_enabled() -> None:
    if settings.single_user_mode:
        raise HTTPException(status_code=404, detail="Not found")
