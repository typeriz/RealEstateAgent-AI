from __future__ import annotations

import base64
import hashlib
import hmac
from ipaddress import ip_address
from urllib.parse import parse_qsl

from fastapi import HTTPException, Request

from app.core.config import settings


def _is_local_development_request(request: Request | None) -> bool:
    if not request or not settings.is_development:
        return False
    host = (request.client.host if request.client else "").strip().strip("[]").lower()
    if host in {"localhost", "127.0.0.1", "::1", "testclient"}:
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _require_secret_configured(secret: str | None, label: str, *, request: Request | None = None) -> str | None:
    if secret:
        return secret
    if _is_local_development_request(request):
        return None
    raise HTTPException(status_code=503, detail=f"{label} is not configured on the backend.")


def validate_shared_webhook_secret(secret: str | None, *, request: Request | None = None) -> None:
    expected = _require_secret_configured(settings.lead_webhook_secret, "LEAD_WEBHOOK_SECRET", request=request)
    if expected is None:
        return
    if not secret:
        raise HTTPException(status_code=401, detail="Missing webhook secret")
    if not hmac.compare_digest(secret, expected):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")


def validate_facebook_signature(signature: str | None, body: bytes, *, request: Request | None = None) -> None:
    secret = _require_secret_configured(settings.facebook_app_secret, "FACEBOOK_APP_SECRET", request=request)
    if secret is None:
        return
    if not signature or not signature.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Missing Facebook webhook signature")
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.split("=", 1)[1], expected):
        raise HTTPException(status_code=401, detail="Invalid Facebook webhook signature")


def validate_twilio_signature(signature: str | None, request_url: str, body: bytes, *, request: Request | None = None) -> None:
    token = _require_secret_configured(settings.twilio_auth_token, "TWILIO_AUTH_TOKEN", request=request)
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
