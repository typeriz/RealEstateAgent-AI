from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _create_lead(client: TestClient, token: str, name: str, email: str | None = None) -> dict:
    response = client.post(
        "/api/leads",
        headers=_auth_headers(token),
        json={
            "name": name,
            "lead_message": "Assistant CRM mutation test",
            "property_address": "",
            "agent_name": "Broker",
            "email": email,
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
        json={"title": "CRM operator", "route": "/command-center", "entity_context": context or {}},
    )
    assert response.status_code == 200
    return response.json()["id"]


def _send_message(client: TestClient, token: str, session_id: str, content: str, *, context: dict | None = None) -> dict:
    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        headers=_auth_headers(token),
        json={"content": content, "context": context or {"route": "/command-center"}},
    )
    assert response.status_code == 200
    return response.json()


def _maybe_confirm_action(client: TestClient, token: str, session_id: str, action: dict) -> dict:
    if action.get("status") != "pending_confirmation":
        return action

    response = client.post(
        f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
        headers=_auth_headers(token),
    )
    assert response.status_code == 200
    return response.json()


def test_update_lead_email_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Victor Pine {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name, f"john.old.{uuid4().hex[:6]}@example.com")
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Update {unique_name}'s email to johnc@example.com")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert action["tool_name"] == "updateLead"
        assert f"updated {unique_name}'s email" in action["description"]

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert lead_response.status_code == 200
        assert lead_response.json()["email"] == "johnc@example.com"


def test_append_note_to_lead_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Keira Belmont {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Add a note to {unique_name}: wants to buy in Fremont in 3-6 months")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert action["tool_name"] == "appendLeadNote"

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert "wants to buy in Fremont in 3-6 months" in (lead_response.json()["notes"] or "")


def test_add_in_memory_routes_to_lead_note_in_context():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Jordan Avery {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name)
        session_id = _create_session(client, token, context={"entity_type": "lead", "entity_id": lead["id"]})

        payload = _send_message(
            client,
            token,
            session_id,
            f"add in memory {unique_name} has a bald head and is tall",
            context={"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]},
        )
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert action["tool_name"] == "appendLeadNote"
        assert action["status"] == "completed"

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert lead_response.status_code == 200
        notes = lead_response.json()["crm_notes"]
        assert any("bald head and is tall" in note["content"] for note in notes)


def test_assign_lead_owner_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Elena Cross {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Assign {unique_name} to Demo Agent")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert action["tool_name"] == "assignLeadOwner"
        assert "assigned to Demo Agent" in action["description"]

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert lead_response.json()["assigned_agent_email"] == "demo.agent@example.test"


def test_add_and_remove_tags_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Marin Vale {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        add_payload = _send_message(client, token, session_id, f"Tag {unique_name} as hot lead and buyer")
        add_action = _maybe_confirm_action(client, token, session_id, add_payload["actions"][0])
        assert add_action["tool_name"] == "addLeadTags"

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        tags = set(lead_response.json()["tags"])
        assert {"hot-lead", "buyer"}.issubset(tags)

        remove_payload = _send_message(client, token, session_id, f"Remove buyer tag from {unique_name}")
        remove_action = _maybe_confirm_action(client, token, session_id, remove_payload["actions"][0])
        assert remove_action["tool_name"] == "removeLeadTags"

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        tags = set(lead_response.json()["tags"])
        assert "buyer" not in tags


def test_move_lead_stage_from_chat():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Nadia Stone {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Move {unique_name} to Qualified")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert action["tool_name"] == "updateLeadStage"

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert lead_response.json()["stage"] == "qualified"


def test_ambiguous_lead_match_is_blocked():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        _create_lead(client, token, "John Carpenter", f"jc.{uuid4().hex[:6]}@example.com")
        _create_lead(client, token, "John Carver", f"jv.{uuid4().hex[:6]}@example.com")
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, "Move John to Qualified")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert "multiple leads matching" in action["description"].lower()


def test_invalid_email_update_is_rejected():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Logan Hart {uuid4().hex[:4]}"
        _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Update {unique_name}'s email to not-an-email")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert "invalid" in action["description"].lower()


def test_invalid_owner_assignment_is_rejected():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Jason Cole {uuid4().hex[:4]}"
        _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Assign {unique_name} to Nobody")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert "not part of your team" in action["description"]


def test_agent_cannot_reassign_lead_owner():
    with TestClient(app) as client:
        agent = _login(client, "demo.agent@example.test", "OpenSourceDemoPass!42")
        token = agent["access_token"]
        unique_name = f"Broker Scoped Lead {uuid4().hex[:4]}"
        _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Assign {unique_name} to Demo Team Lead")
        action = _maybe_confirm_action(client, token, session_id, payload["actions"][0])
        assert "only brokers or team leads" in action["description"].lower()


def test_multi_action_assignment_and_stage_update():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        unique_name = f"Priya Dalton {uuid4().hex[:4]}"
        lead = _create_lead(client, token, unique_name)
        session_id = _create_session(client, token)

        payload = _send_message(client, token, session_id, f"Assign {unique_name} to Demo Agent and move her to Qualified")
        tool_names = [action["tool_name"] for action in payload["actions"]]
        assert "assignLeadOwner" in tool_names
        assert "updateLeadStage" in tool_names
        for action in payload["actions"]:
            _maybe_confirm_action(client, token, session_id, action)

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        updated = lead_response.json()
        assert updated["assigned_agent_email"] == "demo.agent@example.test"
        assert updated["stage"] == "qualified"


def test_this_lead_context_note_update():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead = _create_lead(client, token, "Context Lead")
        session_id = _create_session(client, token, context={"entity_type": "lead", "entity_id": lead["id"], "route": f"/leads/{lead['id']}"})

        payload = _send_message(
            client,
            token,
            session_id,
            "Add note to this lead: wants Mission San Jose schools",
            context={"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]},
        )
        assert payload["actions"][0]["tool_name"] == "appendLeadNote"

        lead_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(token))
        assert "Mission San Jose schools" in (lead_response.json()["notes"] or "")
