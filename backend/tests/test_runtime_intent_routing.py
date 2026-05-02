from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.document import Document
from app.models.lead_note import LeadNote
from app.models.pipeline import PipelineItem
from app.services.downloads import create_managed_download


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient) -> dict:
    response = client.post("/api/auth/login", json={"email": "riz@northstarrealty.ai", "password": "Password123!"})
    assert response.status_code == 200
    return response.json()


def _register_broker(client: TestClient) -> dict:
    suffix = uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"qa_routing_{suffix}",
            "full_name": "QA Routing Broker",
            "email": f"qa.routing.{suffix}@example.com",
            "password": "Password123!",
            "team_name": f"QA Routing {suffix}",
            "role": "admin",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_lead(client: TestClient, token: str, name: str, *, stage: str = "offer") -> dict:
    response = client.post(
        "/api/leads",
        headers=_auth_headers(token),
        json={
            "name": name,
            "lead_message": "Runtime routing regression lead.",
            "property_address": "456 QA Closing Way",
            "agent_name": "Riz Broker",
            "email": f"{uuid4().hex[:8]}@example.com",
            "stage": stage,
            "source": "qa-routing",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_session(client: TestClient, token: str, *, route: str, entity_type: str | None = None, entity_id: int | None = None) -> str:
    entity_context: dict[str, object] = {"route": route}
    if entity_type:
        entity_context["entity_type"] = entity_type
    if entity_id is not None:
        entity_context["entity_id"] = entity_id
    response = client.post(
        "/api/assistant/sessions",
        headers=_auth_headers(token),
        json={"title": "Runtime intent routing test", "route": route, "entity_context": entity_context},
    )
    assert response.status_code == 200
    return response.json()["id"]


def _post_message(client: TestClient, token: str, session_id: str, content: str, context: dict) -> dict:
    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        headers=_auth_headers(token),
        json={"content": content, "context": context},
    )
    assert response.status_code == 200
    return response.json()


def _seed_tc_fixture(*, lead_id: int, team_id: int) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    inspection_date = (now + timedelta(days=3)).date().isoformat()
    closing_date = (now + timedelta(days=14)).date().isoformat()
    with SessionLocal() as db:
        db.add(
            PipelineItem(
                team_id=team_id,
                title="QA Runtime Purchase",
                stage="pending",
                deal_value=980000,
                lead_id=lead_id,
                client_name="QA Runtime Buyer",
                next_action="Verify transaction packet and deadlines.",
                stage_updated_at=now,
            )
        )
        db.add(
            Document(
                id=uuid4().hex,
                filename="qa-runtime-purchase-agreement.pdf",
                lead_id=lead_id,
                created_at=now,
                extracted_text=(
                    "Residential Purchase Agreement\n"
                    "Disclosure package includes Transfer Disclosure Statement and Seller Property Questionnaire.\n"
                    "Natural Hazard Disclosure not found in this excerpt.\n"
                    f"Inspection Contingency Removal {inspection_date}\n"
                    f"Close of Escrow {closing_date}\n"
                ),
            )
        )
        db.commit()
    return {"inspection_date": inspection_date, "closing_date": closing_date}


def _tc_action(payload: dict) -> dict:
    return next(action for action in payload["actions"] if action["tool_name"] == "getTransactionCoordinatorSnapshot")


def test_command_center_routes_tc_status_to_snapshot_tool():
    with TestClient(app) as client:
        auth = _login(client)
        lead = _create_lead(client, auth["access_token"], f"TC Intent {uuid4().hex[:6]}")
        _seed_tc_fixture(lead_id=lead["id"], team_id=auth["user"]["team_id"])
        session_id = _create_session(client, auth["access_token"], route=f"/leads/{lead['id']}", entity_type="lead", entity_id=lead["id"])

        payload = _post_message(
            client,
            auth["access_token"],
            session_id,
            "What is the TC status?",
            {"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]},
        )

        action = _tc_action(payload)
        assert action["status"] == "completed"
        assert action["result_payload"]["health"]["status"] in {"green", "yellow", "red"}
        assert "transaction" in payload["content"].lower()


def test_command_center_routes_missing_documents_and_tc_next_actions_to_snapshot_tool():
    with TestClient(app) as client:
        auth = _login(client)
        lead = _create_lead(client, auth["access_token"], f"TC Missing {uuid4().hex[:6]}")
        _seed_tc_fixture(lead_id=lead["id"], team_id=auth["user"]["team_id"])
        session_id = _create_session(client, auth["access_token"], route=f"/leads/{lead['id']}", entity_type="lead", entity_id=lead["id"])
        context = {"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]}

        missing_payload = _post_message(client, auth["access_token"], session_id, "What documents appear missing?", context)
        next_payload = _post_message(client, auth["access_token"], session_id, "What should the transaction coordinator do next?", context)

        missing_action = _tc_action(missing_payload)
        next_action = _tc_action(next_payload)
        assert missing_action["result_payload"]["missing_items"]
        assert next_action["result_payload"]["next_actions"]
        assert "missing" in missing_payload["content"].lower()
        assert "next" in next_payload["content"].lower()


def test_tc_prompt_without_lead_context_asks_for_targeted_clarification():
    with TestClient(app) as client:
        auth = _login(client)
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(client, auth["access_token"], session_id, "What is the transaction coordinator status?", {"route": "/command-center"})

        assert payload["actions"] == []
        assert "lead" in payload["content"].lower()
        assert "transaction coordinator" in payload["content"].lower()
        assert "give me the goal" not in payload["content"].lower()


def test_named_lead_contract_date_prompt_routes_to_tc_snapshot():
    with TestClient(app) as client:
        auth = _login(client)
        lead = _create_lead(client, auth["access_token"], f"Joe Contract {uuid4().hex[:6]}")
        dates = _seed_tc_fixture(lead_id=lead["id"], team_id=auth["user"]["team_id"])
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(
            client,
            auth["access_token"],
            session_id,
            "when is the Inspection Contingency Removal date for Joe",
            {"route": "/command-center"},
        )

        action = _tc_action(payload)
        assert action["status"] == "completed"
        assert action["result_payload"]["lead_id"] == lead["id"]
        assert dates["inspection_date"] in payload["content"]
        assert "inspection" in payload["content"].lower()
        assert "give me the goal" not in payload["content"].lower()


def test_urgent_upcoming_prompt_routes_to_daily_intelligence_brief():
    with TestClient(app) as client:
        auth = _login(client)
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(client, auth["access_token"], session_id, "whats urgent coming up", {"route": "/command-center"})

        action = next(action for action in payload["actions"] if action["tool_name"] == "getDailyIntelligenceBrief")
        assert action["status"] == "completed"
        assert "urgent" in payload["content"].lower()
        assert "coming up" in payload["content"].lower()
        assert "give me the goal" not in payload["content"].lower()


def test_finance_prompt_routes_to_multi_scenario_mortgage_cards_payload():
    with TestClient(app) as client:
        auth = _login(client)
        session_id = _create_session(client, auth["access_token"], route="/finance")

        payload = _post_message(
            client,
            auth["access_token"],
            session_id,
            "Run mortgage scenarios for this property with a 30-year fixed, 15-year fixed, and a couple of ARM options.",
            {"route": "/finance"},
        )

        action = next(action for action in payload["actions"] if action["tool_name"] == "calculateMortgageScenario")
        assert action["status"] == "completed"
        assert action["result_payload"]["type"] == "finance_scenarios"
        labels = {scenario["label"] for scenario in action["result_payload"]["scenarios"]}
        assert {"30-Year Fixed", "15-Year Fixed", "5/6 ARM", "7/6 ARM"} <= labels


def test_finance_prompt_without_property_details_asks_for_specific_inputs():
    with TestClient(app) as client:
        auth = _login(client)
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(client, auth["access_token"], session_id, "Run mortgage scenarios.", {"route": "/command-center"})

        assert payload["actions"] == []
        assert "price" in payload["content"].lower()
        assert "down payment" in payload["content"].lower()
        assert "loan" in payload["content"].lower()


def _seed_memory_lead(*, team_id: int, author_id: int | None, note: str) -> int:
    with SessionLocal() as db:
        lead = _create_memory_lead(db, team_id=team_id)
        lead.notes = note
        db.flush()
        db.add(LeadNote(lead_id=lead.id, team_id=team_id, author_id=author_id, content=note, source="manual"))
        db.commit()
        db.refresh(lead)
        return lead.id


def _create_memory_lead(db, *, team_id: int):
    from app.models.lead import Lead

    suffix = uuid4().hex[:6]
    lead = Lead(
        lead_name=f"Memory Joe {suffix}",
        lead_message="Runtime memory test.",
        property_address="",
        agent_name="Riz Broker",
        email=f"memory.{suffix}@example.com",
        status="contacted",
        source="qa-routing",
        team_id=team_id,
    )
    db.add(lead)
    return lead


def test_crm_memory_routes_trait_and_preference_questions_to_recall():
    with TestClient(app) as client:
        auth = _login(client)
        lead_id = _seed_memory_lead(
            team_id=auth["user"]["team_id"],
            author_id=auth["user"]["id"],
            note="He has a black dog and a bald head. He wants Fremont schools.",
        )
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        for prompt in ("Who had a black dog?", "Who was bald?", "Who mentioned Fremont schools?", "Which lead wanted Fremont schools?"):
            payload = _post_message(client, auth["access_token"], session_id, prompt, {"route": "/command-center"})
            action = next(action for action in payload["actions"] if action["tool_name"] == "searchCRMIntelligence")
            ids = {item["id"] for item in action["result_payload"]["items"]}
            assert lead_id in ids
            assert action["result_payload"]["items"][0]["match_reasons"]


def test_crm_memory_returns_multiple_matches_and_no_match_cleanly():
    with TestClient(app) as client:
        auth = _login(client)
        first_id = _seed_memory_lead(team_id=auth["user"]["team_id"], author_id=auth["user"]["id"], note="Client has a dog.")
        second_id = _seed_memory_lead(team_id=auth["user"]["team_id"], author_id=auth["user"]["id"], note="Client also has a dog.")
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        multiple = _post_message(client, auth["access_token"], session_id, "Who had a dog?", {"route": "/command-center"})
        action = next(action for action in multiple["actions"] if action["tool_name"] == "searchCRMIntelligence")
        ids = {item["id"] for item in action["result_payload"]["items"]}
        assert {first_id, second_id} <= ids

        no_match = _post_message(client, auth["access_token"], session_id, f"Who had a purple iguana {uuid4().hex[:6]}?", {"route": "/command-center"})
        no_match_action = next(action for action in no_match["actions"] if action["tool_name"] == "searchCRMIntelligence")
        assert no_match_action["result_payload"]["items"] == []
        assert "no matching" in no_match["content"].lower()


def test_download_latest_and_attach_respect_requested_file_type():
    with TestClient(app) as client:
        auth = _login(client)
        with SessionLocal() as db:
            pdf = create_managed_download(
                db,
                filename=f"qa-report-{uuid4().hex[:6]}.pdf",
                content=b"%PDF-1.4",
                mime_type="application/pdf",
                category="pdf",
                source_label="qa-routing",
                team_id=auth["user"]["team_id"],
                user_id=auth["user"]["id"],
            )
            spreadsheet = create_managed_download(
                db,
                filename=f"qa-sheet-{uuid4().hex[:6]}.xlsx",
                content=b"spreadsheet",
                mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                category="spreadsheet",
                source_label="qa-routing",
                team_id=auth["user"]["team_id"],
                user_id=auth["user"]["id"],
            )
            pdf_id = pdf.id
            spreadsheet_id = spreadsheet.id
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        latest_sheet = _post_message(client, auth["access_token"], session_id, "Show me the latest spreadsheet.", {"route": "/command-center"})
        latest_action = next(action for action in latest_sheet["actions"] if action["tool_name"] == "getLatestDownload")
        assert latest_action["result_payload"]["id"] == spreadsheet_id
        assert latest_action["result_payload"]["category"] == "spreadsheet"

        attach_sheet = _post_message(
            client,
            auth["access_token"],
            session_id,
            "Attach the latest spreadsheet to an email draft.",
            {"route": "/command-center", "active_download_id": pdf_id},
        )
        attach_action = next(action for action in attach_sheet["actions"] if action["tool_name"] == "attachDownloadToEmail")
        assert attach_action["status"] == "completed"
        assert attach_action["result_payload"]["download"]["id"] == spreadsheet_id
        assert attach_action["result_payload"]["download"]["category"] == "spreadsheet"

        attach_that_sheet = _post_message(
            client,
            auth["access_token"],
            session_id,
            "Attach that spreadsheet to an email draft.",
            {"route": "/command-center", "active_download_id": pdf_id},
        )
        attach_that_action = next(action for action in attach_that_sheet["actions"] if action["tool_name"] == "attachDownloadToEmail")
        assert attach_that_action["status"] == "completed"
        assert attach_that_action["result_payload"]["download"]["id"] == spreadsheet_id


def test_download_attach_reports_no_matching_spreadsheet_instead_of_attaching_pdf():
    with TestClient(app) as client:
        auth = _register_broker(client)
        with SessionLocal() as db:
            pdf = create_managed_download(
                db,
                filename=f"qa-only-pdf-{uuid4().hex[:6]}.pdf",
                content=b"%PDF-1.4",
                mime_type="application/pdf",
                category="pdf",
                source_label="qa-routing",
                team_id=auth["user"]["team_id"],
                user_id=auth["user"]["id"],
            )
            pdf_id = pdf.id
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(
            client,
            auth["access_token"],
            session_id,
            "Attach the latest spreadsheet to an email draft.",
            {"route": "/command-center", "active_download_id": pdf_id},
        )

        action = next(action for action in payload["actions"] if action["tool_name"] == "attachDownloadToEmail")
        assert action["status"] == "failed"
        assert "spreadsheet" in action["description"].lower()
        assert "no matching" in payload["content"].lower()


def test_settings_navigation_routes_to_existing_settings_page():
    with TestClient(app) as client:
        auth = _login(client)
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(client, auth["access_token"], session_id, "Take me to settings.", {"route": "/command-center"})

        action = next(action for action in payload["actions"] if action["tool_name"] == "navigateToRoute")
        assert action["status"] == "completed"
        assert action["result_payload"]["route"] == "/settings"
        assert "settings" in payload["content"].lower()
