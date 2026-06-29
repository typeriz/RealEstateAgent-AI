from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.db import create_task
from app.main import app
from app.models.assistant_attachment import AssistantAttachment
from app.models.document import Document
from app.models.lead_note import LeadNote
from app.models.pipeline import PipelineItem
from app.services.downloads import create_managed_download


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient) -> dict:
    response = client.post("/api/auth/login", json={"email": "demo.owner@example.test", "password": "OpenSourceDemoPass!42"})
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
            "password": "OpenSourceDemoPass!42",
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
            "agent_name": "Demo Owner",
            "email": f"{uuid4().hex[:8]}@example.com",
            "stage": stage,
            "source": "qa-routing",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_session(
    client: TestClient,
    token: str,
    *,
    route: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    extra_context: dict | None = None,
) -> str:
    entity_context: dict[str, object] = {"route": route}
    if entity_type:
        entity_context["entity_type"] = entity_type
    if entity_id is not None:
        entity_context["entity_id"] = entity_id
    if extra_context:
        entity_context.update(extra_context)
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


GENERIC_FALLBACK = "give me the goal"
TRUST_OVERCLAIMS = ("legally compliant", "guaranteed complete", "guaranteed compliant", "legally complete")


def _assert_truthful_routing(payload: dict, prompt: str) -> None:
    content = str(payload.get("content") or "").lower()
    assert GENERIC_FALLBACK not in content, prompt
    for phrase in TRUST_OVERCLAIMS:
        assert phrase not in content, prompt


def _action(payload: dict, tool_name: str) -> dict:
    return next(action for action in payload["actions"] if action["tool_name"] == tool_name)


def _assert_action(payload: dict, prompt: str, tool_name: str, statuses: set[str] | None = None) -> dict:
    _assert_truthful_routing(payload, prompt)
    action = _action(payload, tool_name)
    if statuses is not None:
        assert action["status"] in statuses, f"{prompt}: {action['status']}"
    return action


def _seed_document_fixture(*, lead_id: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    document_id = uuid4().hex
    with SessionLocal() as db:
        db.add(
            Document(
                id=document_id,
                filename="qa-routing-purchase-agreement.pdf",
                lead_id=lead_id,
                created_at=now,
                extracted_text=(
                    "California Residential Purchase Agreement\n"
                    "Inspection Contingency Removal is due 2026-05-06.\n"
                    "Buyer and seller signature blocks appear in the agreement.\n"
                    "Action items: confirm inspection contingency removal, verify seller disclosures, and track close of escrow.\n"
                    "The document text does not guarantee every required disclosure is present.\n"
                ),
            )
        )
        db.commit()
    return document_id


def _pdf_context(document_id: str, *, route: str = "/command-center") -> dict:
    return {
        "route": route,
        "attachments": [
            {
                "kind": "pdf",
                "document_id": document_id,
                "filename": "qa-routing-purchase-agreement.pdf",
            }
        ],
    }


def _attach_pdf_to_session(*, session_id: str, user_id: int | None, document_id: str) -> None:
    with SessionLocal() as db:
        db.add(
            AssistantAttachment(
                id=uuid4().hex,
                session_id=session_id,
                user_id=user_id,
                document_id=document_id,
                original_filename="qa-routing-purchase-agreement.pdf",
                stored_filename=f"qa-routing-purchase-agreement-{uuid4().hex}.pdf",
                file_kind="pdf",
                content_type="application/pdf",
                size_bytes=128,
                url=f"/uploads/assistant/qa-routing-purchase-agreement-{uuid4().hex}.pdf",
                extracted_text="Inspection Contingency Removal is due 2026-05-06.",
            )
        )
        db.commit()


def _seed_open_follow_up_task(*, lead_id: int, team_id: int, user_id: int | None) -> None:
    with SessionLocal() as db:
        create_task(
            db,
            {
                "team_id": team_id,
                "owner_user_id": user_id,
                "title": "Follow-up task",
                "due_date": datetime.now(timezone.utc) + timedelta(hours=4),
                "priority": "medium",
                "status": "open",
                "related_entity_type": "lead",
                "related_entity_id": lead_id,
                "notes": "Runtime routing completion fixture.",
                "origin_type": "assistant",
            },
        )
        db.commit()


def _create_download_fixture(*, team_id: int, user_id: int | None) -> dict[str, str]:
    with SessionLocal() as db:
        old = create_managed_download(
            db,
            filename=f"qa-old-report-{uuid4().hex[:6]}.pdf",
            content=b"%PDF-1.4\n% old",
            mime_type="application/pdf",
            category="pdf",
            source_label="qa-routing",
            team_id=team_id,
            user_id=user_id,
        )
        old.created_at = datetime.now(timezone.utc) - timedelta(days=2)
        pdf = create_managed_download(
            db,
            filename=f"qa-latest-report-{uuid4().hex[:6]}.pdf",
            content=b"%PDF-1.4\n% latest",
            mime_type="application/pdf",
            category="pdf",
            source_label="qa-routing",
            team_id=team_id,
            user_id=user_id,
        )
        spreadsheet = create_managed_download(
            db,
            filename=f"qa-latest-sheet-{uuid4().hex[:6]}.xlsx",
            content=b"spreadsheet",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            category="spreadsheet",
            source_label="qa-routing",
            team_id=team_id,
            user_id=user_id,
        )
        db.commit()
        return {"old": old.id, "pdf": pdf.id, "spreadsheet": spreadsheet.id, "pdf_name": pdf.filename}


def test_natural_language_daily_ops_matrix_routes_to_specific_tools():
    with TestClient(app) as client:
        auth = _register_broker(client)
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        priority_prompts = (
            "What's urgent coming up?",
            "What needs my attention today?",
            "What should I handle first?",
            "Anything urgent?",
            "What's due soon?",
            "What's overdue?",
            "Do I owe anyone anything?",
            "What's waiting on me?",
            "What should I not miss?",
        )
        for prompt in priority_prompts:
            payload = _post_message(client, auth["access_token"], session_id, prompt, {"route": "/command-center"})
            _assert_action(payload, prompt, "getDailyIntelligenceBrief", {"completed"})

        agenda = _post_message(client, auth["access_token"], session_id, "What's on my agenda today?", {"route": "/command-center"})
        _assert_action(agenda, "What's on my agenda today?", "searchCalendarEvents", {"completed"})
        _assert_action(agenda, "What's on my agenda today?", "listTasks", {"completed"})

        week = _post_message(client, auth["access_token"], session_id, "what do i have going on this week", {"route": "/command-center"})
        week_calendar = _assert_action(week, "what do i have going on this week", "searchCalendarEvents", {"completed"})
        week_tasks = _assert_action(week, "what do i have going on this week", "listTasks", {"completed"})
        assert week_calendar["result_payload"]["start_at"]
        assert week_calendar["result_payload"]["end_at"]
        assert "this week" in week["content"].lower()
        assert week_tasks["result_payload"]["items"] is not None

        tasks = _post_message(client, auth["access_token"], session_id, "Show my tasks for today.", {"route": "/command-center"})
        _assert_action(tasks, "Show my tasks for today.", "listTasks", {"completed"})

        calendar = _post_message(client, auth["access_token"], session_id, "What's on my calendar today?", {"route": "/command-center"})
        _assert_action(calendar, "What's on my calendar today?", "listCalendarEvents", {"completed"})


def test_natural_language_tc_and_deal_matrix_routes_with_lead_context():
    with TestClient(app) as client:
        auth = _register_broker(client)
        lead = _create_lead(client, auth["access_token"], f"Joe Matrix {uuid4().hex[:6]}")
        dates = _seed_tc_fixture(lead_id=lead["id"], team_id=auth["user"]["team_id"])
        session_id = _create_session(client, auth["access_token"], route=f"/leads/{lead['id']}", entity_type="lead", entity_id=lead["id"])
        lead_context = {"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]}

        tc_prompts = (
            "What is the TC status for Joe?",
            "What documents appear missing?",
            "What documents are missing for this deal?",
            "What deadlines matter?",
            "When is the inspection contingency removal date for Joe?",
            "What should the transaction coordinator do next?",
            "Prepare this deal for closing.",
            "Handle the transaction side of this lead.",
            "What's the next deadline for Joe?",
            "What date do we remove contingencies?",
            "What docs do we still need from the seller?",
            "What docs do we still need from the buyer?",
            "What needs signatures?",
        )
        for prompt in tc_prompts:
            payload = _post_message(client, auth["access_token"], session_id, prompt, lead_context)
            action = _assert_action(payload, prompt, "getTransactionCoordinatorSnapshot", {"completed"})
            assert action["result_payload"]["lead_id"] == lead["id"], prompt

        date_payload = _post_message(client, auth["access_token"], session_id, "What's the next deadline for Joe?", lead_context)
        assert dates["inspection_date"] in date_payload["content"] or "deadline" in date_payload["content"].lower()

        timeline_prompts = (
            "What's at risk?",
            "What's missing?",
            "What's coming up next?",
            "What have I not done yet?",
            "What should I do next?",
            "Summarize this deal timeline.",
            "What deadlines are approaching?",
            "What deadlines are coming up?",
            "What could go wrong?",
            "What could blow up today?",
            "What's blocking this deal?",
        )
        for prompt in timeline_prompts:
            payload = _post_message(client, auth["access_token"], session_id, prompt, lead_context)
            _assert_action(payload, prompt, "getDealTimeline", {"completed"})


def test_natural_language_document_matrix_routes_with_active_pdf():
    with TestClient(app) as client:
        auth = _register_broker(client)
        lead = _create_lead(client, auth["access_token"], f"Doc Matrix {uuid4().hex[:6]}")
        document_id = _seed_document_fixture(lead_id=lead["id"])
        session_id = _create_session(client, auth["access_token"], route="/command-center")
        _attach_pdf_to_session(session_id=session_id, user_id=auth["user"]["id"], document_id=document_id)

        intelligence_prompts = (
            "Summarize this document.",
            "What kind of document is this?",
            "What are the key dates?",
            "What appears missing or unclear?",
            "Create tasks from this document.",
            "What action items came from this PDF?",
        )
        for prompt in intelligence_prompts:
            payload = _post_message(client, auth["access_token"], session_id, prompt, {"route": "/command-center"})
            _assert_action(payload, prompt, "analyzeDocumentIntelligence", {"completed"})

        comparison_prompts = (
            "Compare this to California real estate knowledge.",
            "Does this mention the inspection contingency?",
        )
        for prompt in comparison_prompts:
            payload = _post_message(client, auth["access_token"], session_id, prompt, {"route": "/command-center"})
            _assert_action(payload, prompt, "compareDocumentToKnowledgeBase", {"completed"})

        empty_session_id = _create_session(client, auth["access_token"], route="/command-center")
        missing_context = _post_message(client, auth["access_token"], empty_session_id, "Summarize this document.", {"route": "/command-center"})
        assert missing_context["actions"] == []
        assert "pdf" in missing_context["content"].lower() or "document" in missing_context["content"].lower()
        _assert_truthful_routing(missing_context, "Summarize this document without a PDF")


def test_natural_language_download_matrix_routes_and_filters_by_type_and_date():
    with TestClient(app) as client:
        auth = _register_broker(client)
        downloads = _create_download_fixture(team_id=auth["user"]["team_id"], user_id=auth["user"]["id"])
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        latest = _post_message(client, auth["access_token"], session_id, "Show me the latest download.", {"route": "/command-center"})
        _assert_action(latest, "Show me the latest download.", "getLatestDownload", {"completed"})

        latest_sheet = _post_message(client, auth["access_token"], session_id, "Show me the latest spreadsheet.", {"route": "/command-center"})
        sheet_action = _assert_action(latest_sheet, "Show me the latest spreadsheet.", "getLatestDownload", {"completed"})
        assert sheet_action["result_payload"]["id"] == downloads["spreadsheet"]
        assert sheet_action["result_payload"]["category"] == "spreadsheet"

        latest_pdf = _post_message(client, auth["access_token"], session_id, "Show me the latest PDF.", {"route": "/command-center"})
        pdf_action = _assert_action(latest_pdf, "Show me the latest PDF.", "getLatestDownload", {"completed"})
        assert pdf_action["result_payload"]["id"] == downloads["pdf"]
        assert pdf_action["result_payload"]["category"] == "pdf"

        today = _post_message(client, auth["access_token"], session_id, "What files did I generate today?", {"route": "/command-center"})
        today_action = _assert_action(today, "What files did I generate today?", "listDownloads", {"completed"})
        today_ids = {item["id"] for item in today_action["result_payload"]["items"]}
        assert downloads["pdf"] in today_ids
        assert downloads["spreadsheet"] in today_ids
        assert downloads["old"] not in today_ids

        review_pdf = _post_message(client, auth["access_token"], session_id, "Review the latest PDF.", {"route": "/command-center"})
        _assert_action(review_pdf, "Review the latest PDF.", "reviewManagedDownload", {"completed"})

        active_context = {
            "route": "/downloads",
            "active_download_id": downloads["pdf"],
            "active_download_name": downloads["pdf_name"],
        }
        active_session_id = _create_session(client, auth["access_token"], route="/downloads", extra_context=active_context)
        important = _post_message(client, auth["access_token"], active_session_id, "Is this file important?", {"route": "/downloads"})
        _assert_action(important, "Is this file important?", "reviewManagedDownload", {"completed"})

        attach_sheet = _post_message(client, auth["access_token"], session_id, "Attach the latest spreadsheet to an email draft.", {"route": "/command-center"})
        attach_action = _assert_action(attach_sheet, "Attach the latest spreadsheet to an email draft.", "attachDownloadToEmail", {"completed"})
        assert attach_action["result_payload"]["download"]["id"] == downloads["spreadsheet"]

        empty_session_id = _create_session(client, auth["access_token"], route="/command-center")
        no_file_context = _post_message(client, auth["access_token"], empty_session_id, "Is this file important?", {"route": "/command-center"})
        assert no_file_context["actions"] == []
        assert "file" in no_file_context["content"].lower()
        _assert_truthful_routing(no_file_context, "Is this file important without active file")


def test_natural_language_crm_memory_and_recent_lead_matrix_routes_to_crm_tools():
    with TestClient(app) as client:
        auth = _register_broker(client)
        lead_id = _seed_memory_lead(
            team_id=auth["user"]["team_id"],
            author_id=auth["user"]["id"],
            note="He has a black dog and a bald head. He wants Fremont schools.",
        )
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        recall_prompts = (
            "Which lead had a black dog?",
            "Who had a dog?",
            "Who was bald?",
            "Who mentioned Fremont schools?",
            "Which lead wanted Fremont schools?",
        )
        for prompt in recall_prompts:
            payload = _post_message(client, auth["access_token"], session_id, prompt, {"route": "/command-center"})
            action = _assert_action(payload, prompt, "searchCRMIntelligence", {"completed"})
            assert lead_id in {item["id"] for item in action["result_payload"]["items"]}, prompt

        add_note = _post_message(client, auth["access_token"], session_id, "Add a note to Joe: wants Fremont schools.", {"route": "/command-center"})
        note_action = _assert_action(add_note, "Add a note to Joe: wants Fremont schools.", "appendLeadNote", {"completed"})
        assert note_action["result_payload"]["lead_id"] == lead_id

        for prompt in ("Find recent leads.", "Show new leads from today."):
            payload = _post_message(client, auth["access_token"], session_id, prompt, {"route": "/command-center"})
            _assert_action(payload, prompt, "listRecentLeads", {"completed"})


def test_natural_language_finance_navigation_and_page_help_matrix_routes_to_tools():
    with TestClient(app) as client:
        auth = _register_broker(client)
        finance_session_id = _create_session(client, auth["access_token"], route="/finance")

        finance_expectations = {
            "Run mortgage scenarios for this property.": "calculateMortgageScenario",
            "Compare 30-year fixed, 15-year fixed, and ARM options.": "calculateMortgageScenario",
            "Show me a mortgage breakdown.": "calculateMortgageScenario",
            "Calculate affordability with $14,500 income and $850 debt.": "calculateAffordability",
            "Estimate closing costs for a $742,500 loan.": "estimateClosingCosts",
            "Calculate LTV for $825,000 value and $742,500 loan.": "calculateLtv",
        }
        for prompt, tool_name in finance_expectations.items():
            payload = _post_message(client, auth["access_token"], finance_session_id, prompt, {"route": "/finance"})
            _assert_action(payload, prompt, tool_name, {"completed"})

        nav_session_id = _create_session(client, auth["access_token"], route="/command-center")
        nav_expectations = {
            "Take me to settings.": "/settings",
            "Open calendar.": "/calendar",
            "Go to downloads.": "/downloads",
            "Open finance.": "/finance",
        }
        for prompt, route in nav_expectations.items():
            payload = _post_message(client, auth["access_token"], nav_session_id, prompt, {"route": "/command-center"})
            action = _assert_action(payload, prompt, "navigateToRoute", {"completed"})
            assert action["result_payload"]["route"] == route

        page_context = {
            "route": "/leads",
            "page_context": {
                "page_key": "leads",
                "page_title": "Leads",
                "page_summary": "Lead list with follow-up status and priority signals.",
                "visible_text": ["Leads needing follow-up and new inbound requests."],
            },
        }
        for prompt in ("What's on this page?", "What matters here?", "What should I do on this screen?"):
            payload = _post_message(client, auth["access_token"], nav_session_id, prompt, page_context)
            _assert_action(payload, prompt, "reviewCurrentPage", {"completed"})


def test_natural_language_task_calendar_and_pending_followups_complete_cleanly():
    with TestClient(app) as client:
        auth = _register_broker(client)
        token = auth["access_token"]
        lead = _create_lead(client, token, f"Joe Pending {uuid4().hex[:6]}")
        _seed_open_follow_up_task(lead_id=lead["id"], team_id=auth["user"]["team_id"], user_id=auth["user"]["id"])
        manual = client.put("/api/assistant/preferences", headers=_auth_headers(token), json={"assistant_auto_mode": "manual"})
        assert manual.status_code == 200
        session_id = _create_session(client, token, route="/command-center")

        create_payload = _post_message(client, token, session_id, "Create a follow-up task for Joe tomorrow at 10am.", {"route": "/command-center"})
        create_action = _assert_action(create_payload, "Create a follow-up task for Joe tomorrow at 10am.", "createTask", {"pending_confirmation"})

        edit_payload = _post_message(client, token, session_id, "Change it to 2pm.", {"route": "/command-center"})
        edit_action = _assert_action(edit_payload, "Change it to 2pm.", "updatePendingAction", {"completed"})
        assert edit_action["result_payload"]["action_id"] == create_action["id"]
        assert "14:00" in edit_action["result_payload"]["updated_payload"]["due_date"]

        confirm_payload = _post_message(client, token, session_id, "Confirm that.", {"route": "/command-center"})
        _assert_action(confirm_payload, "Confirm that.", "confirmPendingAction", {"completed"})

        showing_payload = _post_message(
            client,
            token,
            session_id,
            "Schedule a showing Friday at 3pm.",
            {"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]},
        )
        showing_action = _assert_action(showing_payload, "Schedule a showing Friday at 3pm.", "createCalendarEvent", {"pending_confirmation"})

        move_payload = _post_message(client, token, session_id, "Move that showing to 4pm.", {"route": "/command-center"})
        move_action = _assert_action(move_payload, "Move that showing to 4pm.", "updatePendingAction", {"completed"})
        assert move_action["result_payload"]["action_id"] == showing_action["id"]
        assert "16:00" in move_action["result_payload"]["updated_payload"]["starts_at"]

        cancel_payload = _post_message(client, token, session_id, "Cancel that.", {"route": "/command-center"})
        _assert_action(cancel_payload, "Cancel that.", "cancelPendingAction", {"completed"})

        assist = client.put("/api/assistant/preferences", headers=_auth_headers(token), json={"assistant_auto_mode": "assist"})
        assert assist.status_code == 200

        complete_payload = _post_message(
            client,
            token,
            session_id,
            "Mark the follow-up task complete.",
            {"route": f"/leads/{lead['id']}", "entity_type": "lead", "entity_id": lead["id"]},
        )
        _assert_action(complete_payload, "Mark the follow-up task complete.", "completeLeadTask", {"completed"})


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


def test_unclear_prompt_gets_human_clarification_instead_of_generic_goal_copy():
    with TestClient(app) as client:
        auth = _login(client)
        token = auth["access_token"]
        preference_response = client.put(
            "/api/assistant/preferences",
            headers=_auth_headers(token),
            json={
                "assistant_auto_mode": "assist",
                "preferred_provider": "fallback",
                "preferred_model": "deterministic-fallback",
            },
        )
        assert preference_response.status_code == 200
        session_id = _create_session(client, token, route="/command-center")

        payload = _post_message(client, token, session_id, "zorb the escrow bananas", {"route": "/command-center"})

        assert payload["actions"] == []
        content = payload["content"].lower()
        assert "give me the goal" not in content
        assert "not sure" in content or "i can help" in content
        assert "task" in content
        assert "calendar" in content
        assert "lead" in content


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
        agent_name="Demo Owner",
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


def test_crm_memory_budget_recall_reply_is_human_readable():
    with TestClient(app) as client:
        auth = _login(client)
        lead_id = _seed_memory_lead(
            team_id=auth["user"]["team_id"],
            author_id=auth["user"]["id"],
            note=(
                "Contact buyer@example.com has a big dog and needs a yard and budget is 1 million "
                "in Fremont. Wants a move-in ready home near Fremont schools."
            ),
        )
        session_id = _create_session(client, auth["access_token"], route="/command-center")

        payload = _post_message(
            client,
            auth["access_token"],
            session_id,
            "who has a budget for 1 million",
            {"route": "/command-center"},
        )

        action = _assert_action(payload, "who has a budget for 1 million", "searchCRMIntelligence", {"completed"})
        ids = {item["id"] for item in action["result_payload"]["items"]}
        assert lead_id in ids
        content = payload["content"]
        normalized = content.lower()
        assert "memory joe" in normalized
        assert "budget" in normalized
        assert "1 million" in normalized
        assert "looks like" in normalized or "best match" in normalized
        assert "match reason:" not in content
        assert "CRM note mentioned" not in content
        assert "Note mentioned" not in content
        assert "buyer@example.com" not in content
        assert ".com has" not in content
        assert "score" not in normalized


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
