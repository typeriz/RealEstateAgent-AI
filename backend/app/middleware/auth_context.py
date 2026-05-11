from __future__ import annotations

from fastapi import status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.auth import get_authenticated_user_from_token
from app.core.database import SessionLocal
PUBLIC_PREFIXES = (
    "/api/health",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/invites/",
    "/api/leads/webhooks/",
    "/api/integrations/mail/gmail/callback",
    "/api/integrations/mail/outlook/callback",
    "/api/integrations/mail/proposals/",
    "/api/walkthroughs/shared/",
    "/api/integrations/sms/inbound",
    "/api/integrations/sms/twilio/webhook",
)


class AuthContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request.state.current_user = None
        request.state.team_id = None

        if not request.url.path.startswith("/api"):
            return await call_next(request)

        if request.method.upper() == "OPTIONS":
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "").strip()

        if any(request.url.path.startswith(prefix) for prefix in PUBLIC_PREFIXES):
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                with SessionLocal() as db:
                    try:
                        user = get_authenticated_user_from_token(db, token)
                    except Exception:
                        user = None
                if user is not None:
                    request.state.current_user = user
                    request.state.team_id = user.team_id
            return await call_next(request)

        if not auth_header.startswith("Bearer "):
            return JSONResponse({"detail": "Authentication required"}, status_code=status.HTTP_401_UNAUTHORIZED)

        token = auth_header[7:]
        with SessionLocal() as db:
            try:
                user = get_authenticated_user_from_token(db, token)
            except Exception as exc:
                detail = getattr(exc, "detail", "Authentication required")
                status_code = getattr(exc, "status_code", status.HTTP_401_UNAUTHORIZED)
                return JSONResponse({"detail": detail}, status_code=status_code)
        request.state.current_user = user
        request.state.team_id = user.team_id
        return await call_next(request)
