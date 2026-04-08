from __future__ import annotations

import base64
import hashlib
import hmac
from urllib.parse import parse_qsl

from fastapi import HTTPException

from app.core.config import settings


def _require_secret_configured(secret: str | None, label: str) -> str | None:
    if secret:
        return secret
    if settings.is_development:
        return None
    raise HTTPException(status_code=503, detail=f"{label} is not configured on the backend.")


def validate_shared_webhook_secret(secret: str | None) -> None:
    expected = _require_secret_configured(settings.lead_webhook_secret, "LEAD_WEBHOOK_SECRET")
    if expected is None:
        return
    if not secret:
        raise HTTPException(status_code=401, detail="Missing webhook secret")
    if secret != expected:
        raise HTTPException(status_code=401, detail="Invalid webhook secret")


def validate_facebook_signature(signature: str | None, body: bytes) -> None:
    secret = _require_secret_configured(settings.facebook_app_secret, "FACEBOOK_APP_SECRET")
    if secret is None:
        return
    if not signature or not signature.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Missing Facebook webhook signature")
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.split("=", 1)[1], expected):
        raise HTTPException(status_code=401, detail="Invalid Facebook webhook signature")


def validate_twilio_signature(signature: str | None, request_url: str, body: bytes) -> None:
    token = _require_secret_configured(settings.twilio_auth_token, "TWILIO_AUTH_TOKEN")
    if token is None:
        return
    if not signature:
        raise HTTPException(status_code=401, detail="Missing Twilio signature")
    params = sorted(parse_qsl(body.decode("utf-8"), keep_blank_values=True), key=lambda item: item[0])
    payload = request_url + "".join(f"{key}{value}" for key, value in params)
    digest = hmac.new(token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("utf-8")
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="Invalid Twilio webhook signature")
