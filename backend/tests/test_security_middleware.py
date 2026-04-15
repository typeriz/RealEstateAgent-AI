from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.security import RateLimitMiddleware, rate_limits


def _build_app(*, max_requests: int = 2, window_seconds: int = 60) -> TestClient:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, max_requests=max_requests, window_seconds=window_seconds)

    @app.get("/limited")
    def limited() -> dict[str, str]:
        return {"ok": "true"}

    return TestClient(app)


def test_rate_limit_prunes_stale_timestamps_and_stores_aware_datetimes():
    client = _build_app()
    bucket = "testclient:/limited"
    rate_limits[bucket] = [datetime.now(timezone.utc) - timedelta(minutes=5)]

    response = client.get("/limited")

    assert response.status_code == 200
    assert bucket in rate_limits
    assert len(rate_limits[bucket]) == 1
    assert rate_limits[bucket][0].tzinfo == timezone.utc


def test_rate_limit_returns_retry_after_for_active_bucket():
    client = _build_app(max_requests=2, window_seconds=60)
    bucket = "testclient:/limited"
    now = datetime.now(timezone.utc)
    rate_limits[bucket] = [now - timedelta(seconds=10), now - timedelta(seconds=5)]

    response = client.get("/limited")

    assert response.status_code == 429
    assert response.headers["Retry-After"].isdigit()
    assert int(response.headers["Retry-After"]) >= 1


def test_rate_limit_sweeps_stale_buckets_from_other_paths():
    client = _build_app()
    stale_key = "testclient:/stale"
    rate_limits[stale_key] = [datetime.now(timezone.utc) - timedelta(minutes=10)]

    response = client.get("/limited")

    assert response.status_code == 200
    assert stale_key not in rate_limits
