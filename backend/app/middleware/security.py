from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import re

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

rate_limits: defaultdict[str, list[datetime]] = defaultdict(list)
ASSISTANT_MESSAGE_PATH_RE = re.compile(r"^/api/assistant/sessions/[^/]+/(messages|messages/stream)$")
MAX_RATE_LIMIT_WINDOW_SECONDS = 60


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_timestamp(timestamp: datetime) -> datetime:
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc)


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

    def _prune_bucket(self, bucket_key: str, *, now: datetime, window_seconds: int) -> list[datetime]:
        active_window = now - timedelta(seconds=window_seconds)
        timestamps = [
            _normalize_timestamp(stamp)
            for stamp in rate_limits.get(bucket_key, [])
            if _normalize_timestamp(stamp) >= active_window
        ]
        if timestamps:
            rate_limits[bucket_key] = timestamps
        else:
            rate_limits.pop(bucket_key, None)
        return timestamps

    def _sweep_stale_buckets(self, *, now: datetime) -> None:
        stale_before = now - timedelta(seconds=max(self.window_seconds, MAX_RATE_LIMIT_WINDOW_SECONDS))
        for bucket_key, timestamps in list(rate_limits.items()):
            fresh: list[datetime] = []
            for stamp in timestamps:
                normalized = _normalize_timestamp(stamp)
                if normalized >= stale_before:
                    fresh.append(normalized)
            if fresh:
                rate_limits[bucket_key] = fresh
            else:
                rate_limits.pop(bucket_key, None)

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        now = _utc_now()
        limit, window_seconds = self._limit_for_path(request.url.path)
        bucket_key = f"{client_ip}:{self._bucket_path(request.url.path.split('?', 1)[0])}"

        self._sweep_stale_buckets(now=now)
        active_timestamps = self._prune_bucket(bucket_key, now=now, window_seconds=window_seconds)

        if len(active_timestamps) >= limit:
            retry_after = max(1, int((active_timestamps[0] + timedelta(seconds=window_seconds) - now).total_seconds()))
            return JSONResponse(
                {"detail": "Too many requests. Wait a moment and try again."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )

        rate_limits[bucket_key].append(now)
        return await call_next(request)
