from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.document import Document
from app.models.pipeline import PipelineItem
from app.services.agent_goal_packs import GOAL_PACKS, detect_goal_pack
from app.services.assistant_tools import tool_manifest
from app.services.autopilot_service import compute_operational_priorities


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
            "lead_message": "We need help coordinating this transaction through closing.",
            "property_address": "456 Closing Way",
            "agent_name": "Demo Owner",
            "email": f"{uuid4().hex[:8]}@example.com",
            "stage": stage,
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()


def _seed_transaction_documents(*, lead_id: int, team_id: int) -> None:
    now = datetime.now(timezone.utc)
    inspection_date = (now + timedelta(days=3)).date().isoformat()
    closing_date = (now + timedelta(days=9)).date().isoformat()
    db = SessionLocal()
    try:
        db.add(
            PipelineItem(
                team_id=team_id,
                title="Closing Way Purchase",
                stage="pending",
                deal_value=980000,
                lead_id=lead_id,
                client_name="TC Buyer",
                next_action="Track disclosures and timeline changes.",
                stage_updated_at=now,
            )
        )
        db.add(
            Document(
                id=uuid4().hex,
                filename="purchase_agreement.pdf",
                lead_id=lead_id,
                created_at=now,
                extracted_text=(
                    "Residential Purchase Agreement\n"
                    "Buyer: TC Buyer\n"
                    "Seller: Sam Seller\n"
                    "Property Address: 456 Closing Way, Pasadena\n"
                    "Purchase Price $980,000\n"
                    f"Inspection Contingency Removal {inspection_date}\n"
                    f"Close of Escrow {closing_date}\n"
                ),
            )
        )
        db.add(
            Document(
                id=uuid4().hex,
                filename="seller_disclosures.pdf",
                lead_id=lead_id,
                created_at=now + timedelta(minutes=5),
                extracted_text=(
                    "Seller disclosure package\n"
                    "Transfer Disclosure Statement included.\n"
                    "Seller Property Questionnaire attached.\n"
                    "Natural Hazard Disclosure should verify.\n"
                ),
            )
        )
        db.commit()
    finally:
        db.close()


def _seed_pending_without_contract(*, lead_id: int, team_id: int) -> None:
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            PipelineItem(
                team_id=team_id,
                title="Pending Without Contract",
                stage="pending",
                deal_value=910000,
                lead_id=lead_id,
                client_name="TC Buyer",
                next_action="Confirm the contract packet.",
                stage_updated_at=now,
            )
        )
        db.commit()
    finally:
        db.close()


def _seed_purchase_agreement_with_disclosure_references(*, lead_id: int, team_id: int) -> None:
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            PipelineItem(
                team_id=team_id,
                title="Disclosure Reference Purchase",
                stage="pending",
                deal_value=980000,
                lead_id=lead_id,
                client_name="TC Buyer",
                next_action="Verify disclosure references.",
                stage_updated_at=now,
            )
        )
        db.add(
            Document(
                id=uuid4().hex,
                filename="purchase_agreement_with_disclosures.pdf",
                lead_id=lead_id,
                created_at=now,
                extracted_text=(
                    "Residential Purchase Agreement\n"
                    "Disclosure package includes Transfer Disclosure Statement and Seller Property Questionnaire.\n"
                    "Natural Hazard Disclosure not found in this excerpt.\n"
                ),
            )
        )
        db.commit()
    finally:
        db.close()


def test_lead_transaction_coordinator_route_returns_snapshot():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"TC Snapshot {uuid4().hex[:4]}")
        _seed_transaction_documents(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        response = client.get(
            f"/api/leads/{lead['id']}/transaction-coordinator",
            headers=_auth_headers(broker["access_token"]),
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["type"] == "transaction_coordinator"
        assert payload["lead_id"] == lead["id"]
        assert payload["active"] is True
        assert payload["health"]["status"] in {"green", "yellow", "red"}
        assert payload["document_coverage"]["concepts"]
        assert payload["obligations"]
        assert "quick_actions" in payload


def test_transaction_coordinator_respects_explicit_disclosure_text_and_negation():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"TC Disclosure {uuid4().hex[:4]}")
        _seed_purchase_agreement_with_disclosure_references(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        response = client.get(
            f"/api/leads/{lead['id']}/transaction-coordinator",
            headers=_auth_headers(broker["access_token"]),
        )

        assert response.status_code == 200
        concepts = {item["concept"]: item for item in response.json()["document_coverage"]["concepts"]}
        assert concepts["disclosure_package"]["status"] == "found"
        assert concepts["tds"]["status"] == "found"
        assert concepts["spq"]["status"] == "found"
        assert concepts["nhd"]["status"] == "not_found"
        assert concepts["nhd"]["should_verify"] is True


def test_transactions_summary_route_returns_portfolio_rows():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"TC Summary {uuid4().hex[:4]}")
        _seed_transaction_documents(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        response = client.get("/api/transactions/summary", headers=_auth_headers(broker["access_token"]))

        assert response.status_code == 200
        payload = response.json()
        assert payload["summary"]["active_deals"] >= 1
        assert payload["rows"]
        assert any(row["lead_id"] == lead["id"] for row in payload["rows"])
        assert "missing_coverage_groups" in payload
        assert "upcoming_obligations" in payload
        assert "recent_updates" in payload
        assert "filters" in payload


def test_handle_deal_goal_pack_uses_tc_snapshot_tool_for_transaction_reviews():
    pack = GOAL_PACKS["handle_deal"]

    detected = detect_goal_pack(
        "What does the TC need to do next?",
        {"entity_type": "lead", "entity_id": 1, "lead": {"id": 1, "name": "TC Buyer"}},
    )
    steps = pack.build_steps(
        "Review this transaction",
        {"lead": {"id": 1, "name": "TC Buyer", "email": "buyer@example.com"}},
    )

    assert detected is not None
    assert detected.goal_type == "handle_deal"
    assert "getTransactionCoordinatorSnapshot" in pack.tool_expectations
    assert any(step["tool_name"] == "getTransactionCoordinatorSnapshot" for step in steps)


def test_tool_manifest_exposes_transaction_coordinator_snapshot_tool():
    manifest = tool_manifest()
    names = {item["name"] for item in manifest}

    assert "getTransactionCoordinatorSnapshot" in names


def test_compute_operational_priorities_includes_tc_alert_for_missing_contract_packet():
    with TestClient(app) as client:
        broker = _login(client)
        lead = _create_lead(client, broker["access_token"], f"TC Priority {uuid4().hex[:4]}", stage="contacted")
        _seed_pending_without_contract(lead_id=lead["id"], team_id=broker["user"]["team_id"])

        db = SessionLocal()
        try:
            priorities = compute_operational_priorities(db, user_id=broker["user"]["id"])
        finally:
            db.close()

        assert any(
            item.related_entity_type == "lead"
            and item.related_entity_id == lead["id"]
            and "tc_missing_purchase_agreement" in item.supporting_signals
            for item in priorities
        )
