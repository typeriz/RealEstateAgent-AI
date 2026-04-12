from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.security import RateLimitMiddleware, rate_limits


def _build_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, max_requests=400, window_seconds=60)

    @app.post("/api/assistant/sessions/{session_id}/messages")
    def assistant_message(session_id: str):
        return {"session_id": session_id, "ok": True}

    @app.post("/api/assistant/sessions/{session_id}/messages/stream")
    def assistant_stream(session_id: str):
        return {"session_id": session_id, "ok": True}

    return TestClient(app)


def test_assistant_message_rate_limit_is_shared_across_session_ids():
    rate_limits.clear()
    client = _build_client()

    for index in range(30):
        response = client.post(f"/api/assistant/sessions/session-{index}/messages")
        assert response.status_code == 200

    blocked = client.post("/api/assistant/sessions/fresh-session/messages")
    assert blocked.status_code == 429


def test_assistant_stream_rate_limit_is_shared_across_session_ids():
    rate_limits.clear()
    client = _build_client()

    for index in range(30):
        response = client.post(f"/api/assistant/sessions/session-{index}/messages/stream")
        assert response.status_code == 200

    blocked = client.post("/api/assistant/sessions/another-session/messages/stream")
    assert blocked.status_code == 429
