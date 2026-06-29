from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _create_lead(client: TestClient, token: str, name: str, *, email: str | None = None, phone: str | None = None) -> dict:
    response = client.post(
        "/api/leads/",
        headers=_auth_headers(token),
        json={
            "name": name,
            "lead_message": "Daily ops test lead",
            "property_address": "",
            "agent_name": "Broker",
            "email": email,
            "phone": phone,
            "stage": "new",
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_session(client: TestClient, token: str, *, context: dict | None = None) -> str:
    response = client.post(
        "/api/assistant/sessions",
        headers=_auth_headers(token),
        json={"title": "Daily ops", "route": "/command-center", "entity_context": context or {}},
    )
    assert response.status_code == 200
    return response.json()["id"]


def _reset_automation_preferences(client: TestClient, token: str) -> None:
    response = client.put(
        "/api/automation/preferences",
        headers=_auth_headers(token),
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "21:00",
            "quiet_hours_end": "07:00",
            "sla_enabled": True,
            "allow_weekend_automation": True,
            "automation_aggressiveness": "balanced",
            "escalation_delay_hours": 24,
            "recurring_task_generation_enabled": True,
            "stage_sla_hours": {
                "new": 4,
                "contacted": 24,
                "touring": 12,
                "offer": 8,
                "pending": 24,
            },
        },
    )
    assert response.status_code == 200


def _send_message(client: TestClient, token: str, session_id: str, content: str, *, context: dict | None = None) -> dict:
    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        headers=_auth_headers(token),
        json={"content": content, "context": context or {"route": "/command-center"}},
    )
    assert response.status_code == 200
    return response.json()


def test_create_follow_up_task_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        name = f"Marin Task {uuid4().hex[:4]}"
        lead = _create_lead(client, token, name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Create a follow-up task for {name} tomorrow at 10am")
        action = payload["actions"][0]
        assert action["tool_name"] == "createTask"
        assert action["status"] == "completed"
        assert action["result_payload"]["execution"]["auto_executed"] is True

        tasks = client.get(f"/api/tasks?related_entity_type=lead&related_entity_id={lead['id']}", headers=_auth_headers(token))
        assert tasks.status_code == 200
        assert any(name in task["title"] or "Follow up" in task["title"] for task in tasks.json())


def test_schedule_calendar_event_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        name = f"Marin Event {uuid4().hex[:4]}"
        lead = _create_lead(client, token, name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Schedule a showing with {name} Friday at 3pm")
        action = payload["actions"][0]
        assert action["tool_name"] == "createCalendarEvent"
        assert action["status"] == "pending_confirmation"

        confirm = client.post(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
            headers=_auth_headers(token),
        )
        assert confirm.status_code == 200
        assert confirm.json()["status"] == "completed"

        lead_detail = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert lead_detail.status_code == 200
        assert any("Calendar event scheduled" in item["content"] for item in lead_detail.json()["interactions"])


def test_send_sms_from_chat_and_confirm():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        name = f"Marin Sms {uuid4().hex[:4]}"
        lead = _create_lead(client, token, name, phone="510-555-1212")
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Send {name} a text: Hi, are you free tomorrow?")
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["status"] == "pending_confirmation"

        confirm = client.post(f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm", headers=_auth_headers(token))
        assert confirm.status_code == 200
        assert confirm.json()["status"] == "completed"

        lead_detail = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert any(item["channel"] == "text" and item["direction"] == "outbound" for item in lead_detail.json()["interactions"])


def test_send_email_from_lead_route(monkeypatch):
    class _FakeResponse:
        def json(self):
            return {"id": "email-123"}

    monkeypatch.setattr(
        "app.services.mail_integrations.get_active_connection",
        lambda db, provider=None, user_id=None: SimpleNamespace(
            provider="gmail",
            account_email="agent@example.com",
            access_token="token",
        ),
    )
    monkeypatch.setattr(
        "app.services.mail_integrations._provider_request",
        lambda *args, **kwargs: _FakeResponse(),
    )

    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        name = f"Marin Email {uuid4().hex[:4]}"
        lead = _create_lead(client, token, name, email="lead@example.com")

        response = client.post(
            f"/api/leads/{lead['id']}/messages/send",
            headers=_auth_headers(token),
            json={"channel": "email", "subject": f"Follow-up for {name}", "body": "Sharing the consultation details."},
        )
        assert response.status_code == 200
        assert response.json()["channel"] == "email"

        lead_detail = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert any(item["channel"] == "email" and item["direction"] == "outbound" for item in lead_detail.json()["interactions"])


def test_post_create_workflow_generates_task_and_draft():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        _reset_automation_preferences(client, token)
        name = f"Workflow Lead {uuid4().hex[:4]}"
        lead = _create_lead(client, token, name, email="workflow@example.com")

        lead_detail = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert lead_detail.status_code == 200
        payload = lead_detail.json()
        assert payload["followup_drafts"]
        assert any("Post-create workflow" in item["content"] for item in payload["interactions"])

        tasks = client.get(f"/api/tasks?related_entity_type=lead&related_entity_id={lead['id']}", headers=_auth_headers(token))
        assert tasks.status_code == 200
        assert tasks.json()


def test_prepare_priority_action_returns_explicit_review_preview(monkeypatch):
    monkeypatch.setattr(
        "app.services.autopilot_service.compute_operational_priorities",
        lambda db, user_id=None: [
            SimpleNamespace(
                id="priority-task-1",
                tool_name="updateTask",
                tool_arguments={"task_id": 99, "due_date": "2026-03-30T10:00:00Z"},
                title="Task Overdue: Confirm twilight showing schedule",
                reason="This task was due 14h ago.",
                related_entity_type="task",
                related_entity_id=99,
                action_path="/tasks",
            )
        ],
    )

    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        session_id = _create_session(client, token)

        response = client.post(
            f"/api/assistant/sessions/{session_id}/priorities/priority-task-1/prepare",
            headers=_auth_headers(token),
        )
        assert response.status_code == 200
        payload = response.json()
        assert "added a review card" in payload["content"].lower()
        assert "Nothing has been updated or sent yet" in payload["content"]
        action = payload["actions"][0]
        assert action["status"] == "pending_confirmation"
        assert action["result_payload"]["preview"]["due_date"] == "2026-03-30T10:00:00Z"
        assert action["result_payload"]["execution"]["risk"] == "medium"
        assert action["result_payload"]["execution"]["auto_executed"] is False


def test_delete_assistant_session_removes_it_from_session_list():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        session_id = _create_session(client, token)

        delete_response = client.delete(
            f"/api/assistant/sessions/{session_id}",
            headers=_auth_headers(token),
        )
        assert delete_response.status_code == 200
        assert delete_response.json() == {"ok": True}

        sessions_response = client.get(
            "/api/assistant/sessions",
            headers=_auth_headers(token),
        )
        assert sessions_response.status_code == 200
        assert all(item["id"] != session_id for item in sessions_response.json())
