from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.document import Document
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.services.deal_timeline import compute_deal_timeline


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient) -> dict:
    response = client.post("/api/auth/login", json={"email": "riz@northstarrealty.ai", "password": "Password123!"})
    assert response.status_code == 200
    return response.json()


def _create_lead(client: TestClient, token: str, name: str) -> dict:
    response = client.post(
        "/api/leads",
        headers=_auth_headers(token),
        json={
            "name": name,
            "lead_message": "Need help with a purchase in the next 30 days.",
            "property_address": "123 Elm Street",
            "agent_name": "Riz Broker",
            "email": f"{uuid4().hex[:8]}@example.com",
            "stage": "offer",
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()


def _seed_deal_records(*, lead_id: int, team_id: int) -> None:
    now = datetime.now(timezone.utc)
    inspection_date = (now + timedelta(days=1)).date().isoformat()
    closing_date = (now + timedelta(days=2)).date().isoformat()
    db = SessionLocal()
    try:
        db.add(
            PipelineItem(
                title="Elm Street Purchase",
                stage="offer",
                deal_value=925000,
                lead_id=lead_id,
                client_name="Timeline Buyer",
                next_action="Track contingency dates and prep for closing.",
            )
        )
        db.add(
            Task(
                team_id=team_id,
                title="Collect preapproval letter",
                due_date=now - timedelta(days=2),
                priority="high",
                status="open",
                related_entity_type="lead",
                related_entity_id=lead_id,
                notes="Still waiting on lender confirmation.",
            )
        )
        db.add(
            AssistantCalendarEvent(
                id=uuid4().hex,
                team_id=team_id,
                related_entity_type="lead",
                related_entity_id=lead_id,
                title="Showing",
                description="Property walkthrough completed.",
                appointment_type="showing",
                starts_at=now - timedelta(days=1, hours=2),
                ends_at=now - timedelta(days=1, hours=1),
                status="confirmed",
                source="assistant-local",
            )
        )
        db.add(
            Document(
                id=uuid4().hex,
                filename="purchase_agreement.pdf",
                lead_id=lead_id,
                extracted_text=(
                    "Residential Purchase Agreement\n"
                    "Buyer: Timeline Buyer\n"
                    "Seller: Sam Seller\n"
                    "Property Address: 123 Elm Street, Pasadena\n"
                    "Purchase Price $925,000\n"
                    f"Inspection Contingency Removal {inspection_date}\n"
                    f"Close of Escrow {closing_date}\n"
                ),
            )
        )
        db.commit()
    finally:
        db.close()


def test_compute_deal_timeline_detects_risks_and_missing_actions():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Timeline Buyer {uuid4().hex[:4]}")
        _seed_deal_records(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            bundle = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        assert bundle.summary.stage == "offer"
        assert bundle.summary.document_count >= 1
        assert any(item.label == "Purchase agreement on file" for item in bundle.milestones)
        assert any("Overdue task" in risk.title for risk in bundle.risks)
        assert any(item.title == "Follow up after showing" for item in bundle.missing_actions)
        assert any(item.title.startswith("Track ") for item in bundle.next_best_actions)


def test_lead_deal_timeline_route_returns_structured_payload():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Timeline Route {uuid4().hex[:4]}")
        _seed_deal_records(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        response = client.get(f"/api/leads/{lead['id']}/deal-timeline", headers=_auth_headers(broker["access_token"]))

        assert response.status_code == 200
        payload = response.json()
        assert payload["type"] == "deal_timeline"
        assert payload["summary"]["stage"] == "offer"
        assert isinstance(payload["timeline"], list)
        assert isinstance(payload["risks"], list)
        assert isinstance(payload["next_best_actions"], list)


def test_assistant_routes_lead_status_question_to_deal_timeline():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Timeline Chat {uuid4().hex[:4]}")
        _seed_deal_records(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        session_response = client.post(
            "/api/assistant/sessions",
            headers=_auth_headers(broker["access_token"]),
            json={"title": "Deal review", "route": f"/leads/{lead['id']}", "entity_context": {"entity_type": "lead", "entity_id": lead["id"]}},
        )
        assert session_response.status_code == 200
        session_id = session_response.json()["id"]

        message_response = client.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(broker["access_token"]),
            json={
                "content": "What is at risk with this deal?",
                "context": {"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]},
            },
        )

        assert message_response.status_code == 200
        payload = message_response.json()
        assert any(action["tool_name"] == "getDealTimeline" for action in payload["actions"])
        timeline_action = next(action for action in payload["actions"] if action["tool_name"] == "getDealTimeline")
        assert timeline_action["result_payload"]["type"] == "deal_timeline"
        assert "What is at risk:" in payload["content"] or "risk alert" in payload["content"].lower()
