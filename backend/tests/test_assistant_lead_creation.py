from __future__ import annotations

import random
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services.assistant_lead_creation import extract_lead_payload


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _random_phone() -> str:
    return f"510-{random.randint(200, 899)}-{random.randint(1000, 9999)}"


def test_extracts_lowercase_lead_details_from_natural_language():
    payload = extract_lead_payload("new lead john carpenter phone number is 510-344-1899 j.carpentar@gmail.com")

    assert payload.full_name == "John Carpenter"
    assert payload.email == "j.carpentar@gmail.com"
    assert payload.phone == "(510) 344-1899"


def test_assistant_creates_lead_from_chat_message():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        email = f"john.{uuid4().hex[:8]}@example.com"
        phone = _random_phone()

        session_response = client.post(
            "/api/assistant/sessions",
            headers=_auth_headers(token),
            json={"title": "Lead creation", "route": "/command-center"},
        )
        assert session_response.status_code == 200
        session_id = session_response.json()["id"]

        message_response = client.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"New lead John Carpenter phone number is {phone} {email}",
                "context": {"route": "/command-center"},
            },
        )

        assert message_response.status_code == 200
        payload = message_response.json()
        assert "John Carpenter" in payload["content"]
        assert payload["actions"]
        action = payload["actions"][0]
        assert action["tool_name"] == "createLead"
        assert action["status"] == "pending_confirmation"
        assert action["result_payload"]["execution"]["risk"] == "medium"

        confirm_response = client.post(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
            headers=_auth_headers(token),
        )
        assert confirm_response.status_code == 200
        confirmed_action = confirm_response.json()
        assert confirmed_action["status"] == "completed"
        assert confirmed_action["result_payload"]["lead"]["name"] == "John Carpenter"
        assert confirmed_action["result_payload"]["lead"]["email"] == email
        assert confirmed_action["result_payload"]["lead"]["phone"] == extract_lead_payload(f"lead phone {phone}").phone

        lead_response = client.get(f"/api{confirmed_action['route']}", headers=_auth_headers(token))
        assert lead_response.status_code == 200
        lead = lead_response.json()
        assert lead["name"] == "John Carpenter"
        assert lead["email"] == email


def test_assistant_prioritizes_lead_creation_when_message_also_mentions_memory():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        email = f"rzwan.{uuid4().hex[:8]}@example.com"
        phone = _random_phone()

        session_response = client.post(
            "/api/assistant/sessions",
            headers=_auth_headers(token),
            json={"title": "Lead creation with memory", "route": "/command-center"},
        )
        assert session_response.status_code == 200
        session_id = session_response.json()["id"]

        message_response = client.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": (
                    f"add lead Jordan Avery phone {phone} email {email} "
                    "add in memory had a bald head from the open house budget is 1.6 million"
                ),
                "context": {"route": "/command-center"},
            },
        )

        assert message_response.status_code == 200
        payload = message_response.json()
        assert payload["actions"]
        action = payload["actions"][0]
        assert action["tool_name"] == "createLead"
        assert action["status"] == "pending_confirmation"

        confirm_response = client.post(
            f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm",
            headers=_auth_headers(token),
        )
        assert confirm_response.status_code == 200
        confirmed_action = confirm_response.json()
        assert confirmed_action["status"] == "completed"

        lead_response = client.get(f"/api{confirmed_action['route']}", headers=_auth_headers(token))
        assert lead_response.status_code == 200
        lead = lead_response.json()
        assert lead["name"] == "Jordan Avery"
        assert lead["email"] == email
        assert lead["budget"] == 1600000
        assert any("bald head" in note["content"].lower() for note in (lead.get("crm_notes") or []))


def test_assistant_handles_duplicate_email_by_opening_existing_lead():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        email = f"duplicate.{uuid4().hex[:8]}@example.com"
        phone = _random_phone()

        create_response = client.post(
            "/api/leads",
            headers=_auth_headers(token),
            json={
                "name": "Existing Lead",
                "lead_message": "Existing CRM lead",
                "property_address": "",
                "agent_name": "Broker",
                "email": email,
                "phone": phone,
                "stage": "new",
                "source": "website",
            },
        )
        assert create_response.status_code == 200
        existing = create_response.json()

        session_response = client.post(
            "/api/assistant/sessions",
            headers=_auth_headers(token),
            json={"title": "Lead duplicate", "route": "/command-center"},
        )
        assert session_response.status_code == 200
        session_id = session_response.json()["id"]

        message_response = client.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": f"Create a new lead for John Carpenter, phone {phone}, email {email}",
                "context": {"route": "/command-center"},
            },
        )

        assert message_response.status_code == 200
        payload = message_response.json()
        assert "already exists" in payload["content"]
        action = payload["actions"][0]
        assert action["tool_name"] == "navigateToRoute"
        assert action["route"] == f"/leads/{existing['id']}"


def test_assistant_requires_name_for_lead_creation():
    with TestClient(app) as client:
        broker = _login(client, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]

        session_response = client.post(
            "/api/assistant/sessions",
            headers=_auth_headers(token),
            json={"title": "Lead validation", "route": "/command-center"},
        )
        assert session_response.status_code == 200
        session_id = session_response.json()["id"]

        message_response = client.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Create a new lead with phone 510-344-1899 and email missing.name@example.com",
                "context": {"route": "/command-center"},
            },
        )

        assert message_response.status_code == 200
        payload = message_response.json()
        assert "need at least a name" in payload["content"]
        assert payload["actions"] == []
