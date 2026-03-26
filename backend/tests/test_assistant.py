from fastapi.testclient import TestClient

from app.main import app
from app.services import assistant as assistant_service
from app.services import assistant_llm, assistant_tools


client = TestClient(app)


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
            "content": "Show my tasks for today",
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
        lambda db, draft_id: {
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
