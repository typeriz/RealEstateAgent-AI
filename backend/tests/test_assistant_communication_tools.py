"""Tests for communication-related assistant tool routing in the deterministic planner.

Validates that natural-language messages are correctly mapped to the expected tools.
Tests marked xfail_db_schema require a clean database with all schema migrations applied;
they will fail if the test database has stale columns (e.g. missing team_id).
Delete all *.db files in the backend directory to reset.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(tc: TestClient, email: str, password: str) -> dict:
    response = tc.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _create_auth_session(tc: TestClient, token: str, route: str = "/leads") -> str:
    response = tc.post(
        "/api/assistant/sessions",
        headers=_auth_headers(token),
        json={"title": "test session", "route": route},
    )
    assert response.status_code == 200
    return response.json()["id"]


def _get_first_lead_id(tc: TestClient, token: str) -> int:
    response = tc.get("/api/leads", headers=_auth_headers(token))
    assert response.status_code == 200
    leads = response.json()
    assert len(leads) > 0, "Seed data must include at least one lead"
    return leads[0]["id"]


# ---------------------------------------------------------------------------
# SMS via sendLeadMessage (deterministic planner routing)
# Uses confirmation flow (no DB mutation) — always passes.
# ---------------------------------------------------------------------------


def test_deterministic_plan_routes_sms_to_sendLeadMessage():
    """Typing 'send a text to the lead' should produce a sendLeadMessage action with channel=sms."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token)

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Send a text to the lead saying are you available for a tour tomorrow?",
                "context": {"route": "/leads", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["result_payload"]["preview"]["channel"] == "sms"


# ---------------------------------------------------------------------------
# Email via sendLeadMessage (deterministic planner routing)
# Uses confirmation flow (no DB mutation) — always passes.
# ---------------------------------------------------------------------------


def test_deterministic_plan_routes_email_to_sendLeadMessage():
    """Typing 'email the lead about...' should produce a sendLeadMessage action with channel=email."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token)

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Send an email to the lead about the upcoming property tour",
                "context": {"route": "/leads", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["result_payload"]["preview"]["channel"] == "email"


# ---------------------------------------------------------------------------
# Calendar event creation — requires clean DB for tool execution.
# ---------------------------------------------------------------------------



def test_schedule_call_creates_calendar_event():
    """'Schedule a call' should hit createCalendarEvent (not just showings/appointments)."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        session_id = _create_auth_session(tc, token, route="/calendar")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Schedule a call with the client tomorrow at 2pm",
                "context": {"route": "/calendar"},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "createCalendarEvent"
        assert action["status"] == "pending_confirmation"
        confirm = tc.post(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
            headers=_auth_headers(token),
            json={},
        )
        assert confirm.status_code == 200
        assert confirm.json()["status"] == "completed"


def test_schedule_meeting_creates_calendar_event():
    """'Schedule a meeting' should hit createCalendarEvent."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        session_id = _create_auth_session(tc, token, route="/calendar")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Schedule a meeting tomorrow at 10am",
                "context": {"route": "/calendar"},
            },
        )
        assert response.status_code == 200
        action = response.json()["actions"][0]
        assert action["tool_name"] == "createCalendarEvent"
        assert action["status"] == "pending_confirmation"
        confirm = tc.post(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
            headers=_auth_headers(token),
            json={},
        )
        assert confirm.status_code == 200
        assert confirm.json()["status"] == "completed"


# ---------------------------------------------------------------------------
# Complete a lead task — requires clean DB.
# ---------------------------------------------------------------------------



def test_deterministic_plan_routes_complete_task():
    """Typing 'complete the follow-up task' should produce a completeLeadTask action."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token)

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Complete the follow-up task",
                "context": {"route": "/leads", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "completeLeadTask"


# ---------------------------------------------------------------------------
# Reschedule a lead event — requires clean DB.
# ---------------------------------------------------------------------------



def test_deterministic_plan_routes_reschedule_event():
    """Typing 'reschedule the showing to Friday' should produce a rescheduleLeadEvent action."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token)

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Reschedule the showing to Friday at 3pm",
                "context": {"route": "/leads", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "rescheduleLeadEvent"


# ---------------------------------------------------------------------------
# Post-lead-create workflow — requires clean DB.
# ---------------------------------------------------------------------------



def test_create_lead_triggers_post_lead_workflow():
    """Creating a lead via the assistant should run the post-lead-create workflow."""
    with TestClient(app) as tc:
        broker = _login(tc, "riz@northstarrealty.ai", "Password123!")
        token = broker["access_token"]
        email = f"wf.{uuid4().hex[:8]}@example.com"
        # Generate random 10-digit phone
        import random
        phone = f"510-{random.randint(100, 999)}-{random.randint(1000, 9999)}"

        session_id = _create_auth_session(tc, token, route="/command-center")

        message_response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"New lead Test Workflow Contact phone number is {phone} {email}",
                "context": {"route": "/command-center"},
            },
        )

        assert message_response.status_code == 200
        payload = message_response.json()
        assert payload["actions"], "Expected createLead action"
        action = payload["actions"][0]
        assert action["tool_name"] == "createLead"
        assert action["status"] == "completed"
        assert action["result_payload"]["lead"]["name"] == "Test Workflow Contact"
        assert isinstance(action["result_payload"].get("workflow_summary"), list)
        assert len(action["result_payload"]["workflow_summary"]) > 0
