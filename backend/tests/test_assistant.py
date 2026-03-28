from fastapi.testclient import TestClient

from app.main import app
from app.services import assistant as assistant_service
from app.services import assistant_llm, assistant_tools
from app.core.database import SessionLocal
from app.services.downloads import create_managed_download


client = TestClient(app)


def _build_test_pdf(text: str | None) -> bytes:
    safe_text = (text or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content_stream = f"BT /F1 12 Tf 72 720 Td ({safe_text}) Tj ET" if safe_text else ""
    stream_bytes = content_stream.encode("utf-8")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream_bytes)).encode("utf-8") + b" >>\nstream\n" + stream_bytes + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("utf-8"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_start = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("utf-8"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("utf-8"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF".encode("utf-8")
    )
    return bytes(out)


def test_assistant_chat_with_listing_context():
    listings = client.get("/api/listings")
    assert listings.status_code == 200
    listing_id = listings.json()[0]["id"]

    response = client.post(
        "/api/assistant/chat",
        json={
            "message": "Write MLS listing copy for this property.",
            "context": {"route": "/workspace", "entity_type": "listing", "entity_id": listing_id},
            "history": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["reply"]
    assert payload["session_id"]
    assert payload["provider"]
    assert payload["model"]
    assert payload["context_summary"]
    assert "Listing:" in payload["context_summary"]
    assert isinstance(payload["suggested_prompts"], list)


def test_assistant_session_message_and_confirmation_flow():
    session_response = client.post(
        "/api/assistant/sessions",
        json={"title": "Task flow", "route": "/workspace"},
    )
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create a task to call John tomorrow at 10am",
            "context": {"route": "/workspace"},
        },
    )
    assert message_response.status_code == 200
    message_payload = message_response.json()
    assert message_payload["role"] == "assistant"
    assert message_payload["actions"]

    action = message_payload["actions"][0]
    assert action["status"] == "pending_confirmation"
    assert action["requires_confirmation"] is True

    confirm_response = client.post(
        f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm"
    )
    assert confirm_response.status_code == 200
    confirm_payload = confirm_response.json()
    assert confirm_payload["status"] == "completed"
    assert confirm_payload["requires_confirmation"] is False
    assert confirm_payload["tool_name"] in {"createTask", "createReminder"}
    assert confirm_payload["route"].startswith("/tasks")

    messages_response = client.get(f"/api/assistant/sessions/{session_id}/messages")
    assert messages_response.status_code == 200
    messages = messages_response.json()
    assert len(messages) >= 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"


def test_assistant_stream_endpoint_returns_complete_event():
    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={"content": "Show my tasks for today", "context": {"route": "/workspace"}},
    )

    assert response.status_code == 200
    assert "event: start" in response.text
    assert "event: delta" in response.text
    assert "event: complete" in response.text


def test_assistant_preferences_and_provider_status():
    preferences_response = client.get("/api/assistant/preferences")
    assert preferences_response.status_code == 200
    preferences = preferences_response.json()
    assert preferences["assistant_name"]
    assert preferences["tone_style"]

    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "preferred_provider": "fallback",
            "assistant_name": "Harbor",
            "tone_style": "Concise and executive",
            "confirm_high_risk_actions": True,
        },
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["preferred_provider"] == "fallback"
    assert updated["assistant_name"] == "Harbor"

    status_response = client.get("/api/assistant/providers/status")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["selected_provider"] == "fallback"
    assert status_payload["selected_model"]
    assert isinstance(status_payload["providers"], list)


def test_assistant_provider_status_includes_openrouter(monkeypatch):
    monkeypatch.setattr(assistant_llm.settings, "openrouter_api_key", "test-openrouter-key")

    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "preferred_provider": "openrouter",
            "assistant_name": "Harbor",
            "tone_style": "Concise and executive",
            "confirm_high_risk_actions": True,
        },
    )
    assert update_response.status_code == 200

    status_response = client.get("/api/assistant/providers/status")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    provider_ids = {item["id"] for item in status_payload["providers"]}
    assert "openrouter" in provider_ids
    openrouter = next(item for item in status_payload["providers"] if item["id"] == "openrouter")
    assert openrouter["configured"] is True
    assert openrouter["capabilities"]["supports_streaming"] is True
    provider_ids = {item["id"] for item in status_payload["providers"]}
    assert "openai" not in provider_ids
    assert "moonshot" not in provider_ids


def test_assistant_stream_endpoint_uses_provider_stream(monkeypatch):
    original_provider_is_configured = assistant_service.provider_is_configured

    async def fake_stream_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str):
        assert provider == "openrouter"
        assert model == "qwen/qwen3-next-80b-a3b-instruct:free"
        yield '{"reply":"Hello '
        yield 'from OpenRouter","suggested_prompts":["Next"],"actions":[]}'

    monkeypatch.setattr(assistant_service, "stream_json_response", fake_stream_json_response)
    monkeypatch.setattr(
        assistant_service,
        "provider_is_configured",
        lambda provider: True if provider == "openrouter" else original_provider_is_configured(provider),
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={
            "content": "Write a friendly one-sentence follow-up for an open house lead.",
            "context": {"route": "/workspace"},
            "selected_provider": "openrouter",
            "selected_model": "qwen/qwen3-next-80b-a3b-instruct:free",
        },
    )

    assert response.status_code == 200
    assert "event: delta" in response.text
    assert "Hello from OpenRouter" in response.text
    assert '"provider": "openrouter"' in response.text


def test_assistant_finance_calculator_action():
    session_response = client.post("/api/assistant/sessions", json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Calculate a mortgage payment for $825000 with 10% down at 6.625%",
            "context": {"route": "/finance"},
        },
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    assert payload["actions"]
    action = payload["actions"][0]
    assert action["tool_name"] == "calculateMortgageScenario"
    assert action["status"] == "completed"
    assert action["route"] == "/finance"
    assert action["result_payload"]["loan_amount"] > 0
    assert action["result_payload"]["total_monthly_payment"] > 0


def test_assistant_creates_proposal_spreadsheet_and_draft():
    session_response = client.post("/api/assistant/sessions", json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create a proposal spreadsheet for client@example.com for $825000 with 10% down at 6.625%",
            "context": {"route": "/finance"},
        },
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    action = payload["actions"][0]
    assert action["tool_name"] == "createProposalSpreadsheet"
    assert action["status"] == "completed"
    assert action["route"].startswith("/mail?draft=")
    assert action["result_payload"]["download_url"].startswith("/api/integrations/mail/proposals/")
    assert action["result_payload"]["variant"] == "buyer"


def test_assistant_opens_workspace_with_listing_studio_workflow():
    listings = client.get("/api/listings")
    assert listings.status_code == 200
    listing_id = listings.json()[0]["id"]

    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Open the Zillow Creator for this listing and prefill the draft",
            "context": {"route": "/workspace", "entity_type": "listing", "entity_id": listing_id},
        },
    )

    assert message_response.status_code == 200
    action = message_response.json()["actions"][0]
    assert action["tool_name"] == "navigateToRoute"
    assert action["route"] == "/workspace"
    assert action["result_payload"]["workflow"]["type"] == "workspace.studio"
    assert action["result_payload"]["workflow"]["listing_id"] == listing_id
    assert action["result_payload"]["workflow"]["draft"]["mls_description"]


def test_assistant_send_proposal_requires_confirmation(monkeypatch):
    monkeypatch.setattr(
        assistant_tools,
        "send_email_draft",
        lambda db, draft_id, provider=None, user_id=None: {
            "draft": {"id": draft_id, "status": "sent"},
            "provider": "gmail",
            "account_email": "agent@example.com",
            "external_id": "proposal-1",
            "web_link": "https://mail.google.com",
        },
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Send a refinance proposal email to client@example.com for $825000 at 6.1% with 20% down",
            "context": {"route": "/finance"},
        },
    )

    assert message_response.status_code == 200
    action = message_response.json()["actions"][0]
    assert action["tool_name"] == "sendProposalEmail"
    assert action["status"] == "pending_confirmation"
    assert action["requires_confirmation"] is True

    confirm_response = client.post(f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm")
    assert confirm_response.status_code == 200
    confirmed = confirm_response.json()
    assert confirmed["status"] == "completed"
    assert confirmed["result_payload"]["variant"] == "refinance"


def test_assistant_attachment_upload_and_message_linking():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("listing-packet.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "image/png")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]
    assert attachment["kind"] == "image"
    assert attachment["url"].endswith(".png")

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Review this attachment and summarize it.",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert payload["role"] == "assistant"

    messages_response = client.get(f"/api/assistant/sessions/{session_id}/messages")
    assert messages_response.status_code == 200
    messages = messages_response.json()
    assert messages[0]["role"] == "user"
    assert len(messages[0]["attachments"]) == 1
    assert messages[0]["attachments"][0]["id"] == attachment["id"]


def test_assistant_session_rename_and_delete():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center", "title": "Original"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    update_response = client.put(f"/api/assistant/sessions/{session_id}", json={"title": "Renamed thread"})
    assert update_response.status_code == 200
    assert update_response.json()["title"] == "Renamed thread"

    delete_response = client.delete(f"/api/assistant/sessions/{session_id}")
    assert delete_response.status_code == 200
    assert delete_response.json()["ok"] is True

    missing_response = client.get(f"/api/assistant/sessions/{session_id}")
    assert missing_response.status_code == 404


def test_assistant_auto_reads_uploaded_pdf_and_calls_document_tool():
    pdf_bytes = _build_test_pdf("Purchase contract for 123 Main St. Close date is 2026-04-15.")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("contract.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]
    assert attachment["kind"] == "pdf"

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Summarize this PDF",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert "cannot read pdf" not in payload["content"].lower()
    assert "cannot extract content from pdf attachments" not in payload["content"].lower()

    doc_actions = [a for a in payload["actions"] if a["tool_name"] == "analyzeDocumentIntelligence"]
    assert doc_actions
    action = doc_actions[0]
    assert action["status"] == "completed"
    assert action["result_payload"]["document_type"] in {"purchase_agreement", "unknown"}
    assert action["result_payload"]["summary"]
    assert action["result_payload"]["document_id"]


def test_assistant_pdf_scanned_fallback_message():
    pdf_bytes = _build_test_pdf(None)

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("scanned.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Please summarize this document",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    doc_actions = [a for a in payload["actions"] if a["tool_name"] == "analyzeDocumentIntelligence"]
    assert doc_actions
    action = doc_actions[0]
    assert action["status"] == "completed"
    assert "scanned or empty" in action["description"].lower()
    assert action["result_payload"]["ocr_required"] is True


def test_assistant_uses_type_aware_document_analysis_for_summary():
    pdf_bytes = _build_test_pdf(
        "Loan Estimate Loan Terms Loan Amount $821,000 Interest Rate 6.5% Annual Percentage Rate APR 6.73% Cash to Close $118,400 Closing Costs $12,800"
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("loan_estimate.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "What kind of document is this and what fees stand out?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    analysis_actions = [a for a in payload["actions"] if a["tool_name"] == "analyzeDocumentIntelligence"]
    assert analysis_actions
    analysis = analysis_actions[0]
    assert analysis["status"] == "completed"
    assert analysis["result_payload"]["document_type"] == "loan_estimate"
    assert analysis["result_payload"]["document_type_label"] == "Loan Estimate"
    assert analysis["result_payload"]["key_highlights"]


def test_assistant_document_analysis_can_stage_tasks():
    pdf_bytes = _build_test_pdf(
        "Residential Purchase Agreement Buyer Jane Buyer Seller Sam Seller Purchase Price $925,000 Initial Deposit $25,000 Inspection Contingency Removal 04/12/2026 Close of Escrow 2026-04-30"
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("purchase_agreement.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create tasks from this document",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert any(action["tool_name"] == "analyzeDocumentIntelligence" for action in payload["actions"])
    task_actions = [action for action in payload["actions"] if action["tool_name"] == "createTask"]
    assert task_actions
    assert all(action["status"] == "pending_confirmation" for action in task_actions)


def test_assistant_compares_uploaded_document_against_ca_kb():
    pdf_bytes = _build_test_pdf(
        "Disclosure package includes Transfer Disclosure Statement, Seller Property Questionnaire, and agency relationship disclosure. "
        "Buyer received material facts discussion. No natural hazard disclosure is referenced in this excerpt."
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("disclosures.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Does this disclosure package cover what California usually requires?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    compare_actions = [a for a in payload["actions"] if a["tool_name"] == "compareDocumentToKnowledgeBase"]
    assert compare_actions
    comparison = compare_actions[0]["result_payload"]
    assert comparison["type"] == "document_kb_comparison"
    assert "informational, not legal advice" in payload["content"].lower()
    coverage = {item["concept"]: item for item in comparison["coverage"]}
    assert coverage["Transfer Disclosure Statement"]["status"] == "found"
    assert coverage["Seller Property Questionnaire"]["status"] in {"found", "likely_found"}
    assert any(item["tool_name"] == "getDocumentContent" for item in payload["actions"])


def test_assistant_document_comparison_can_stage_review_tasks():
    pdf_bytes = _build_test_pdf(
        "Packet references Transfer Disclosure Statement and agency relationship disclosure. "
        "There is no clear natural hazard disclosure or seller property questionnaire in this excerpt."
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("packet.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Compare this PDF to California disclosure concepts and create tasks for anything important that seems missing or unclear",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert any(action["tool_name"] == "compareDocumentToKnowledgeBase" for action in payload["actions"])
    task_actions = [action for action in payload["actions"] if action["tool_name"] == "createTask"]
    assert task_actions
    assert all(action["status"] == "pending_confirmation" for action in task_actions)


def test_assistant_document_comparison_without_attachment_requests_document():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Compare this PDF to California disclosure requirements",
            "context": {"route": "/command-center"},
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert "need a pdf or document attached" in payload["content"].lower()
    assert not any(action["tool_name"] == "compareDocumentToKnowledgeBase" for action in payload["actions"])


def test_assistant_compares_financing_document_concepts():
    pdf_bytes = _build_test_pdf(
        "Loan Estimate shows annual percentage rate of 6.75 percent, loan to value of 80 percent, "
        "and debt to income ratio of 35 percent for the proposed mortgage."
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("loan-estimate.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "What concepts in this loan estimate should I pay attention to?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    compare_action = next(action for action in payload["actions"] if action["tool_name"] == "compareDocumentToKnowledgeBase")
    coverage = {item["concept"]: item for item in compare_action["result_payload"]["coverage"]}
    assert coverage["APR"]["status"] in {"found", "likely_found"}
    assert any(concept in coverage for concept in {"LTV", "DTI"})


def test_calculate_mortgage_supports_multi_scenario_payload():
    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "calculateMortgageScenario",
            {
                "home_price": 1200000,
                "down_payment": 379000,
                "annual_rate_percent": 6.5,
                "term_years": 30,
                "annual_taxes": 0,
                "annual_insurance": 0,
                "monthly_pmi": 0,
                "monthly_hoa": 0,
                "comparison_scenarios": [
                    {"label": "30-Year Fixed", "annual_rate_percent": 6.5, "term_years": 30, "scenario_type": "fixed"},
                    {"label": "15-Year Fixed", "annual_rate_percent": 6.1, "term_years": 15, "scenario_type": "fixed"},
                    {"label": "5/6 ARM", "annual_rate_percent": 5.75, "term_years": 30, "scenario_type": "arm", "arm_note": "May adjust later."},
                ],
            },
            {},
            confirmed=True,
        )
    assert result.status == "completed"
    assert result.result_payload["type"] == "finance_scenarios"
    scenarios = result.result_payload["scenarios"]
    assert len(scenarios) == 3
    assert scenarios[0]["label"] == "30-Year Fixed"
    assert scenarios[1]["label"] == "15-Year Fixed"
    assert scenarios[2]["scenario_type"] == "arm"


def test_assistant_download_tools_can_resolve_and_attach_latest_file():
    with SessionLocal() as db:
        download = create_managed_download(
            db,
            filename="mortgage-report.pdf",
            original_filename="mortgage-report.pdf",
            content=b"%PDF-1.4 managed",
            mime_type="application/pdf",
            category="pdf",
            source_label="finance_export",
            created_by="assistant",
            team_id=1,
            user_id=1,
        )
        latest = assistant_tools.execute_tool(
            db,
            "getLatestDownload",
            {"category": "pdf"},
            {"team_id": 1, "user_id": 1},
            confirmed=True,
        )
        assert latest.status == "completed"
        assert latest.result_payload["id"] == download.id

        attached = assistant_tools.execute_tool(
            db,
            "attachDownloadToEmail",
            {"download_id": download.id, "to_email": "client@example.com"},
            {"team_id": 1, "user_id": 1, "entity_type": "lead", "entity_id": 1},
            confirmed=True,
        )
        assert attached.status == "completed"
        assert attached.result_payload["draft_id"]
        assert attached.result_payload["download"]["id"] == download.id
        assert attached.route.startswith("/mail?draft=")
