from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

security = HTTPBearer(auto_error=False)
SECRET_KEY = settings.secret_key.encode("utf-8")
ACCESS_TOKEN_EXPIRE_MINUTES = 60


def verify_password(plain_password: str, hashed_password: str) -> bool:
    expected = get_password_hash(plain_password)
    return hmac.compare_digest(expected, hashed_password)


def get_password_hash(password: str) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), SECRET_KEY, 120_000)
    return base64.urlsafe_b64encode(digest).decode("utf-8")


def create_access_token(data: dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    expiry = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {**data, "exp": expiry.isoformat()}
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_token = base64.urlsafe_b64encode(payload_bytes).decode("utf-8")
    signature = hmac.new(SECRET_KEY, payload_bytes, hashlib.sha256).hexdigest()
    return f"{payload_token}.{signature}"


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Optional[dict[str, Any]]:
    if credentials is None:
        return None

    try:
        payload_token, signature = credentials.credentials.split(".", 1)
        payload_bytes = base64.urlsafe_b64decode(payload_token.encode("utf-8"))
        expected_signature = hmac.new(SECRET_KEY, payload_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_signature):
            raise ValueError("Invalid signature")
        payload = json.loads(payload_bytes.decode("utf-8"))
        expiry = datetime.fromisoformat(payload["exp"])
        if expiry < datetime.now(timezone.utc):
            raise ValueError("Token expired")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return payload
