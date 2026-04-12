from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
import re

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

rate_limits: defaultdict[str, list[datetime]] = defaultdict(list)
ASSISTANT_MESSAGE_PATH_RE = re.compile(r"^/api/assistant/sessions/[^/]+/(messages|messages/stream)$")


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_requests: int = 200, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds

    def _limit_for_path(self, path: str) -> tuple[int, int]:
        if path.startswith("/api/auth/login"):
            return 10, 60
        if path.startswith("/api/auth/"):
            return 30, 60
        if path.startswith("/api/assistant/sessions/") and (path.endswith("/messages") or path.endswith("/messages/stream")):
            return 30, 60
        if path.startswith("/api/assistant"):
            return 90, 60
        if path.startswith("/api/integrations"):
            return 120, 60
        return self.max_requests, self.window_seconds

    def _bucket_path(self, path: str) -> str:
        match = ASSISTANT_MESSAGE_PATH_RE.match(path)
        if not match:
            return path
        suffix = match.group(1)
        if suffix == "messages/stream":
            return "/api/assistant/sessions/:session_id/messages/stream"
        return "/api/assistant/sessions/:session_id/messages"

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        now = datetime.utcnow()
        limit, window_seconds = self._limit_for_path(request.url.path)
        bucket_key = f"{client_ip}:{self._bucket_path(request.url.path.split('?', 1)[0])}"

        active_window = now - timedelta(seconds=window_seconds)
        rate_limits[bucket_key] = [stamp for stamp in rate_limits[bucket_key] if stamp >= active_window]

        if len(rate_limits[bucket_key]) >= limit:
            retry_after = max(1, int((rate_limits[bucket_key][0] + timedelta(seconds=window_seconds) - now).total_seconds()))
            return JSONResponse(
                {"detail": "Too many requests. Wait a moment and try again."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )

        rate_limits[bucket_key].append(now)
        return await call_next(request)
