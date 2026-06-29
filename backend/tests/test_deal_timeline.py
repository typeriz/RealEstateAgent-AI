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
from app.services.deal_timeline import build_deal_timeline_answer, compute_deal_timeline


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient) -> dict:
    response = client.post("/api/auth/login", json={"email": "demo.owner@example.test", "password": "OpenSourceDemoPass!42"})
    assert response.status_code == 200
    return response.json()


def _create_lead(client: TestClient, token: str, name: str, *, stage: str = "offer") -> dict:
    response = client.post(
        "/api/leads",
        headers=_auth_headers(token),
        json={
            "name": name,
            "lead_message": "Need help with a purchase in the next 30 days.",
            "property_address": "123 Elm Street",
            "agent_name": "Demo Owner",
            "email": f"{uuid4().hex[:8]}@example.com",
            "stage": stage,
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
                team_id=team_id,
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


def _seed_pending_pipeline_without_contract(*, lead_id: int, team_id: int) -> None:
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            PipelineItem(
                team_id=team_id,
                title="Elm Street Pending",
                stage="pending",
                deal_value=925000,
                lead_id=lead_id,
                client_name="Timeline Buyer",
                next_action="Confirm contract packet and escrow timing.",
                stage_updated_at=now,
            )
        )
        db.commit()
    finally:
        db.close()


def _seed_purchase_agreement_without_contingencies(*, lead_id: int, team_id: int) -> None:
    now = datetime.now(timezone.utc)
    closing_date = (now + timedelta(days=9)).date().isoformat()
    db = SessionLocal()
    try:
        db.add(
            PipelineItem(
                team_id=team_id,
                title="Elm Street Contract",
                stage="offer",
                deal_value=925000,
                lead_id=lead_id,
                client_name="Timeline Buyer",
                next_action="Confirm contract packet and dates.",
                stage_updated_at=now,
            )
        )
        db.add(
            Document(
                id=uuid4().hex,
                filename="purchase_agreement_no_contingencies.pdf",
                lead_id=lead_id,
                extracted_text=(
                    "Residential Purchase Agreement\n"
                    "Buyer: Timeline Buyer\n"
                    "Seller: Sam Seller\n"
                    "Property Address: 123 Elm Street, Pasadena\n"
                    "Purchase Price $925,000\n"
                    f"Close of Escrow {closing_date}\n"
                ),
            )
        )
        db.commit()
    finally:
        db.close()


def _seed_revised_closing_documents(*, lead_id: int) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    original_close = (now + timedelta(days=6)).date().isoformat()
    revised_close = (now + timedelta(days=12)).date().isoformat()
    purchase_agreement_id = uuid4().hex
    addendum_id = uuid4().hex
    db = SessionLocal()
    try:
        db.add(
            Document(
                id=purchase_agreement_id,
                filename="purchase_agreement.pdf",
                lead_id=lead_id,
                created_at=now,
                extracted_text=(
                    "Residential Purchase Agreement\n"
                    "Buyer: Timeline Buyer\n"
                    f"Close of Escrow {original_close}\n"
                ),
            )
        )
        db.add(
            Document(
                id=addendum_id,
                filename="closing_date_addendum.pdf",
                lead_id=lead_id,
                created_at=now + timedelta(minutes=5),
                extracted_text=(
                    "Addendum\n"
                    "The close of escrow is revised.\n"
                    f"Revised Close of Escrow {revised_close}\n"
                ),
            )
        )
        db.commit()
    finally:
        db.close()
    return original_close, revised_close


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
        assert not any(risk.title == "Follow up after showing" for risk in bundle.risks)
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


def test_compute_deal_timeline_uses_pipeline_stage_for_contract_gap_detection():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Pending Contract {uuid4().hex[:4]}", stage="contacted")
        _seed_pending_pipeline_without_contract(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            bundle = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        assert bundle.summary.stage == "pending"
        assert any(item.title == "Verify contract packet" for item in bundle.missing_actions)
        assert any(risk.title == "Contract packet not linked" for risk in bundle.risks)


def test_compute_deal_timeline_flags_unclear_contingencies_from_purchase_agreement():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Contingency Review {uuid4().hex[:4]}")
        _seed_purchase_agreement_without_contingencies(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            bundle = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        assert any(item.title == "Confirm contingency timeline" for item in bundle.missing_actions)
        assert any(risk.title == "Contingency dates are unclear" for risk in bundle.risks)
        assert any(item.label == "Closing date" for item in bundle.milestones)


def test_build_deal_timeline_answer_focuses_on_next_actions_for_next_step_question():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Next Step {uuid4().hex[:4]}")
        _seed_deal_records(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            bundle = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        answer = build_deal_timeline_answer(bundle, query="What should I do next?")

        assert "Recommended next moves:" in answer
        assert "What is at risk:" not in answer
        assert "Coming up next:" in answer


def test_build_deal_timeline_answer_focuses_on_deadlines_for_deadline_question():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Deadline Focus {uuid4().hex[:4]}")
        _seed_deal_records(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            bundle = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        answer = build_deal_timeline_answer(bundle, query="What deadlines are coming up?")

        assert "Key upcoming dates:" in answer
        assert "Recommended next moves:" not in answer


def test_compute_deal_timeline_prefers_latest_addendum_deadline_version():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Revised Closing {uuid4().hex[:4]}")
        _, revised_close = _seed_revised_closing_documents(lead_id=lead["id"])

        db = SessionLocal()
        try:
            bundle = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        closing_deadlines = [item for item in bundle.timeline if item.type == "deadline" and item.title.lower().startswith("close of escrow")]
        assert len(closing_deadlines) == 1
        assert closing_deadlines[0].date == revised_close
        closing_milestones = [item for item in bundle.milestones if item.label == "Closing date"]
        assert len(closing_milestones) == 1
        assert closing_milestones[0].date == revised_close


def test_compute_deal_timeline_recomputes_when_document_text_changes():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"Doc Refresh {uuid4().hex[:4]}")
        _seed_purchase_agreement_without_contingencies(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            bundle_before = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
            closing_before = next(item for item in bundle_before.timeline if item.type == "deadline" and item.title == "Close of Escrow")
            document = db.query(Document).filter(Document.lead_id == lead["id"]).order_by(Document.created_at.asc()).first()
            assert document is not None
            updated_close = (datetime.now(timezone.utc) + timedelta(days=21)).date().isoformat()
            document.extracted_text = (
                "Residential Purchase Agreement\n"
                "Buyer: Timeline Buyer\n"
                f"Close of Escrow {updated_close}\n"
            )
            db.commit()
            bundle_after = compute_deal_timeline(db, lead_id=lead["id"], team_id=broker["user"]["team_id"])
        finally:
            db.close()

        closing_after = next(item for item in bundle_after.timeline if item.type == "deadline" and item.title == "Close of Escrow")
        assert closing_before.date != closing_after.date
        assert closing_after.date == updated_close
