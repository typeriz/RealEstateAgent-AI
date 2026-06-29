from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.services import assistant_tools
from app.services.mail_integrations import create_calendar_event


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient) -> dict:
    response = client.post("/api/auth/login", json={"email": "demo.owner@example.test", "password": "OpenSourceDemoPass!42"})
    assert response.status_code == 200
    return response.json()


def test_calendar_event_route_rejects_zero_duration_event():
    with TestClient(app) as client:
        auth = _login(client)
        starts_at = "2026-05-08T15:00:00+00:00"

        response = client.post(
            "/api/integrations/calendar/events",
            headers=_auth_headers(auth["access_token"]),
            json={
                "title": "Zero duration QA event",
                "starts_at": starts_at,
                "ends_at": starts_at,
            },
        )

        assert response.status_code == 400
        assert "after the start time" in response.json()["detail"].lower()


def test_assistant_calendar_tool_returns_failed_card_for_zero_duration_event():
    starts_at = datetime(2026, 5, 8, 15, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "createCalendarEvent",
            {
                "title": "Zero duration assistant event",
                "starts_at": starts_at.isoformat(),
                "ends_at": starts_at.isoformat(),
            },
            {"team_id": 490001, "user_id": 490001},
            confirmed=True,
        )

        assert result.status == "failed"
        assert "after the start time" in result.description.lower()
        assert result.result_payload["error"] == result.description


def test_create_calendar_event_reuses_existing_exact_duplicate():
    team_id = 491000
    user_id = 491000
    title = f"Duplicate guard showing {uuid4().hex[:8]}"
    starts_at = datetime(2026, 5, 9, 18, 0, tzinfo=timezone.utc)
    ends_at = starts_at + timedelta(hours=1)

    with SessionLocal() as db:
        first = create_calendar_event(
            db,
            title=title,
            starts_at=starts_at,
            ends_at=ends_at,
            location="123 QA Duplicate Way",
            user_id=user_id,
            team_id=team_id,
        )
        second = create_calendar_event(
            db,
            title=title,
            starts_at=starts_at,
            ends_at=ends_at,
            location="123 QA Duplicate Way",
            user_id=user_id,
            team_id=team_id,
        )

        rows = (
            db.query(AssistantCalendarEvent)
            .filter(
                AssistantCalendarEvent.team_id == team_id,
                AssistantCalendarEvent.user_id == user_id,
                AssistantCalendarEvent.title == title,
                AssistantCalendarEvent.starts_at == starts_at,
            )
            .all()
        )

        assert second["event"]["id"] == first["event"]["id"]
        assert second["duplicate_prevented"] is True
        assert second["event"]["duplicate_prevented"] is True
        assert len(rows) == 1


def test_assistant_calendar_tool_reports_duplicate_prevented():
    team_id = 492000
    user_id = 492000
    title = f"Duplicate assistant event {uuid4().hex[:8]}"
    starts_at = datetime(2026, 5, 10, 18, 0, tzinfo=timezone.utc)
    ends_at = starts_at + timedelta(hours=1)

    with SessionLocal() as db:
        first = assistant_tools.execute_tool(
            db,
            "createCalendarEvent",
            {"title": title, "starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
            {"team_id": team_id, "user_id": user_id},
            confirmed=True,
        )
        second = assistant_tools.execute_tool(
            db,
            "createCalendarEvent",
            {"title": title, "starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
            {"team_id": team_id, "user_id": user_id},
            confirmed=True,
        )

        assert first.status == "completed"
        assert second.status == "completed"
        assert second.entity_id == first.entity_id
        assert second.result_payload["duplicate_prevented"] is True
