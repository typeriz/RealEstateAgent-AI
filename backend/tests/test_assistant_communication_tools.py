"""Tests for communication-related assistant tool routing in the deterministic planner.

Validates that natural-language messages are correctly mapped to the expected tools.
Tests marked xfail_db_schema require a clean database with all schema migrations applied;
they will fail if the test database has stale columns (e.g. missing team_id).
Delete all *.db files in the backend directory to reset.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.db import create_lead
from app.db.models import User
from app.main import app
from app.models.assistant_session import AssistantSession
from app.schemas.assistant import AssistantContext, AssistantMessageCreateRequest
from app.services import assistant as assistant_service
from app.services.assistant_tools import execute_tool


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
    if leads:
        return leads[0]["id"]
    created = _create_lead(
        tc,
        token,
        f"Assistant Lead {uuid4().hex[:6]}",
        email=f"{uuid4().hex[:8]}@example.com",
    )
    return created["id"]


def _create_lead(tc: TestClient, token: str, name: str, *, email: str | None = None, phone: str | None = None) -> dict:
    response = tc.post(
        "/api/leads",
        headers=_auth_headers(token),
        json={
            "name": name,
            "lead_message": "Assistant communication test lead",
            "property_address": "",
            "agent_name": "Demo Owner",
            "email": email,
            "phone": phone,
            "stage": "new",
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()


# ---------------------------------------------------------------------------
# SMS via sendLeadMessage (deterministic planner routing)
# Uses confirmation flow (no DB mutation) — always passes.
# ---------------------------------------------------------------------------


def test_deterministic_plan_routes_sms_to_sendLeadMessage():
    """Typing 'send a text to the lead' should produce a sendLeadMessage action with channel=sms."""
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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


def test_command_center_parses_named_email_subject_and_body():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_name = f"Parser Lead {uuid4().hex[:6]}"
        _create_lead(tc, token, lead_name, email=f"{uuid4().hex[:8]}@example.com")
        session_id = _create_auth_session(tc, token, route="/command-center")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"send a email to {lead_name} subject whats up body - yoooo this works good huh !!",
                "context": {"route": "/command-center"},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["status"] == "pending_confirmation"
        preview = action["result_payload"]["preview"]
        assert preview["lead_reference"] == lead_name
        assert str(preview["subject"]).lower() == "whats up"
        assert preview["body"] == "yoooo this works good huh !!"


def test_command_center_parses_send_name_a_email_pattern():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_name = f"Alt Parser {uuid4().hex[:6]}"
        _create_lead(tc, token, lead_name, email=f"{uuid4().hex[:8]}@example.com")
        session_id = _create_auth_session(tc, token, route="/command-center")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"send {lead_name} a email saying a greeting",
                "context": {"route": "/command-center"},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["status"] == "pending_confirmation"
        preview = action["result_payload"]["preview"]
        assert preview["lead_reference"] == lead_name
        assert preview["body"] == "a greeting"


def test_command_center_parses_create_email_pattern():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_name = f"Create Email {uuid4().hex[:6]}"
        _create_lead(tc, token, lead_name, email=f"{uuid4().hex[:8]}@example.com")
        session_id = _create_auth_session(tc, token, route="/dashboard")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"create a email for {lead_name} saying: another test cmon!!",
                "context": {"route": "/dashboard"},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["status"] == "pending_confirmation"
        preview = action["result_payload"]["preview"]
        assert preview["lead_reference"] == lead_name
        assert preview["channel"] == "email"
        assert preview["body"] == "another test cmon!!"


def test_command_center_parses_draft_email_pattern():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_name = f"Draft Email {uuid4().hex[:6]}"
        _create_lead(tc, token, lead_name, email=f"{uuid4().hex[:8]}@example.com")
        session_id = _create_auth_session(tc, token, route="/dashboard")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"draft an email for {lead_name} saying another test cmon!!",
                "context": {"route": "/dashboard"},
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["actions"], "Expected at least one action"
        action = payload["actions"][0]
        assert action["tool_name"] == "sendLeadMessage"
        assert action["status"] == "pending_confirmation"
        preview = action["result_payload"]["preview"]
        assert preview["lead_reference"] == lead_name
        assert preview["channel"] == "email"
        assert preview["body"] == "another test cmon!!"


def test_command_center_keeps_resolved_lead_context_for_follow_up_email(monkeypatch):
    class _FakeResponse:
        def json(self):
            return {"id": "email-ctx-123"}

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

    with TestClient(app) as tc:
        _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        with SessionLocal() as db:
            user = db.query(User).filter(User.email == "demo.owner@example.test").first()
            assert user is not None
            name = f"Pronoun Lead {uuid4().hex[:6]}"
            lead = create_lead(
                db,
                {
                    "lead_name": name,
                    "lead_message": "Assistant communication test lead",
                    "property_address": "",
                    "agent_name": "Demo Owner",
                    "email": f"{uuid4().hex[:8]}@example.com",
                    "status": "new",
                    "source": "website",
                    "team_id": user.team_id,
                },
            )
            session = AssistantSession(
                id=uuid4().hex,
                user_id=user.id,
                team_id=user.team_id,
                title="Communication context",
                route="/command-center",
                entity_context={},
            )
            db.add(session)
            db.commit()
            db.refresh(session)

            context_payload = {"route": "/command-center", "entity_type": None, "entity_id": None}
            assistant_service._promote_context_from_tool_result(
                context_payload,
                SimpleNamespace(
                    tool_name="searchCRMIntelligence",
                    status="completed",
                    entity_type=None,
                    entity_id=None,
                    route=None,
                    result_payload={
                        "items": [
                            {
                                "id": lead.id,
                                "name": lead.lead_name,
                                "route": f"/leads/{lead.id}",
                            }
                        ]
                    },
                ),
            )
            session.entity_context = context_payload
            db.commit()
            db.refresh(session)
            assert session.entity_context["entity_type"] == "lead"
            assert session.entity_context["entity_id"] == lead.id

            follow_up_request = AssistantMessageCreateRequest(
                content="can you send him a hello email",
                context=AssistantContext(route="/command-center"),
            )
            _, _, follow_up_context, _ = assistant_service._prepare_message_context(
                db,
                session=session,
                request=follow_up_request,
            )
            follow_up_plan = assistant_service._deterministic_plan(db, follow_up_request.content, follow_up_context)
            assert follow_up_plan["actions"]
            action = follow_up_plan["actions"][0]
            assert action["tool_name"] == "sendLeadMessage"
            assert action["arguments"]["lead_reference"] == "__context__"

            result = execute_tool(
                db,
                action["tool_name"],
                action["arguments"],
                follow_up_context,
                confirmed=True,
            )
            assert result.status == "completed"
            assert result.entity_type == "lead"
            assert result.entity_id == str(lead.id)


# ---------------------------------------------------------------------------
# Calendar event creation — requires clean DB for tool execution.
# ---------------------------------------------------------------------------



def test_schedule_call_creates_calendar_event():
    """'Schedule a call' should hit createCalendarEvent (not just showings/appointments)."""
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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


def test_schedule_consultation_creates_calendar_event():
    """'Schedule a consultation' should hit createCalendarEvent and stay approval-driven."""
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        session_id = _create_auth_session(tc, token, route="/calendar")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Schedule a consultation with Jordan Avery Friday at 3pm",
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
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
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
        assert action["status"] == "pending_confirmation"

        confirm_response = tc.post(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
            headers=_auth_headers(token),
        )
        assert confirm_response.status_code == 200
        confirmed = confirm_response.json()
        assert confirmed["status"] == "completed"
        assert confirmed["result_payload"]["lead"]["name"] == "Test Workflow Contact"
        assert isinstance(confirmed["result_payload"].get("workflow_summary"), list)
        assert len(confirmed["result_payload"]["workflow_summary"]) > 0


def test_pending_action_edit_route_persists_preview_updates():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token, route="/command-center")

        staged = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Send a text to the lead saying initial version",
                "context": {"route": "/command-center", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert staged.status_code == 200
        action = staged.json()["actions"][0]

        updated = tc.put(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}",
            headers=_auth_headers(token),
            json={"updates": {"body": "revised version"}},
        )

        assert updated.status_code == 200
        payload = updated.json()
        assert payload["status"] == "pending_confirmation"
        assert payload["result_payload"]["preview"]["body"] == "revised version"

        session_response = tc.get(f"/api/assistant/sessions/{session_id}", headers=_auth_headers(token))
        assert session_response.status_code == 200
        assistant_message = next(message for message in session_response.json()["messages"] if message["role"] == "assistant")
        refreshed_action = assistant_message["actions"][0]
        assert refreshed_action["result_payload"]["preview"]["body"] == "revised version"


def test_pending_action_cancel_route_clears_staged_action_state():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token, route="/command-center")

        staged = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Send a text to the lead saying cancel me",
                "context": {"route": "/command-center", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert staged.status_code == 200
        action = staged.json()["actions"][0]

        canceled = tc.delete(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}",
            headers=_auth_headers(token),
        )

        assert canceled.status_code == 200
        assert canceled.json()["ok"] is True

        session_response = tc.get(f"/api/assistant/sessions/{session_id}", headers=_auth_headers(token))
        assert session_response.status_code == 200
        assistant_message = next(message for message in session_response.json()["messages"] if message["role"] == "assistant")
        assert assistant_message["actions"] == []


@pytest.mark.parametrize("phrase", ["yes", "go ahead"])
def test_loose_approval_phrases_require_clarification_when_multiple_pending_items_exist(phrase: str):
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _get_first_lead_id(tc, token)
        session_id = _create_auth_session(tc, token, route="/command-center")

        first = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Send a text to the lead saying first draft",
                "context": {"route": "/command-center", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert first.status_code == 200
        second = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Create a task to call the lead tomorrow",
                "context": {"route": "/command-center", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert second.status_code == 200

        ambiguous = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": phrase,
                "context": {"route": "/command-center", "entity_type": "lead", "entity_id": lead_id},
            },
        )

        assert ambiguous.status_code == 200
        payload = ambiguous.json()
        assert payload["actions"] == []
        assert "more than one pending item" in payload["content"].lower()

        session_response = tc.get(f"/api/assistant/sessions/{session_id}", headers=_auth_headers(token))
        assert session_response.status_code == 200
        pending_actions = [
            action
            for message in session_response.json()["messages"]
            for action in message["actions"]
            if action["status"] == "pending_confirmation"
        ]
        assert len(pending_actions) == 2
