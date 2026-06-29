from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.services.assistant_llm import AssistantLLMResult


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login_token() -> str:
    response = client.post(
        "/api/auth/login",
        json={"email": "demo.owner@example.test", "password": "OpenSourceDemoPass!42"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


client.headers.update(_auth_headers(_login_token()))


def _seed_reference_lead() -> int:
    response = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Reference Lead",
                "email": f"reference-{uuid4().hex[:8]}@example.com",
                "phone": "5557070707",
                "message": "Is this still available? We may need help understanding financing and next steps.",
            },
        },
    )
    assert response.status_code == 200
    return response.json()["id"]


def test_leads_list_returns_conversion_fields():
    lead_id = _seed_reference_lead()
    response = client.get("/api/leads")
    assert response.status_code == 200
    payload = response.json()
    lead = next(item for item in payload if item["id"] == lead_id)
    assert "ai_summary" in lead
    assert "tags" in lead
    assert "score_details" in lead
    assert "latest_message_preview" in lead
    assert "reply_needed" in lead


def test_lead_detail_returns_conversion_snapshot_and_thread():
    lead_id = _seed_reference_lead()

    response = client.get(f"/api/leads/{lead_id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["qualification_summary"]
    assert payload["follow_up_sequence"]
    assert payload["appointment_intent"]
    assert isinstance(payload["next_best_actions"], list)
    assert isinstance(payload["conversation_messages"], list)


def test_smart_draft_generation_returns_email_or_text_draft():
    lead_id = _seed_reference_lead()

    response = client.post(
        f"/api/leads/{lead_id}/smart-drafts/generate",
        json={"channel": "text", "tone": "friendly", "draft_kind": "appointment_booking"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "followup"
    assert payload["channel"] == "text"
    assert payload["template"] == "appointment_booking"
    assert payload["body"]


def test_lead_studio_draft_generation_uses_canonical_simple_reply_and_persists_metadata():
    lead_id = _seed_reference_lead()

    response = client.post(
        f"/api/leads/{lead_id}/studio-drafts/generate",
        json={"draft_kind": "simple_reply", "tone": "professional", "goal": "Get a quick response"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "email"
    assert payload["channel"] == "email"
    assert payload["template"] == "lead_studio_simple_reply"
    assert payload["metadata"]["origin"] == "lead_studio"
    assert payload["metadata"]["studio_draft_kind"] == "simple_reply"

    detail = client.get(f"/api/leads/{lead_id}")
    assert detail.status_code == 200
    saved = detail.json()["followup_drafts"]
    assert any(
        draft.get("template") == "lead_studio_simple_reply"
        and (draft.get("metadata") or {}).get("studio_draft_kind") == "simple_reply"
        for draft in saved
    )


def test_lead_studio_fallback_draft_uses_goal_as_private_guidance(monkeypatch):
    monkeypatch.setattr("app.services.lead_communications.provider_is_configured", lambda provider: False)
    lead_id = _seed_reference_lead()

    response = client.post(
        f"/api/leads/{lead_id}/studio-drafts/generate",
        json={
            "draft_kind": "simple_reply",
            "tone": "friendly",
            "goal": "Answer the lead naturally and move the conversation forward.",
            "extra_instructions": "Use a short, calm CTA.",
        },
    )

    assert response.status_code == 200
    body = response.json()["body"]
    assert "Goal:" not in body
    assert "Tone:" not in body
    assert "Style:" not in body
    assert "Draft kind:" not in body
    assert "Extra instructions:" not in body
    assert "Answer the lead naturally and move the conversation forward." not in body
    assert "Use a short, calm CTA." not in body


def test_lead_studio_ai_draft_sanitizes_picker_metadata(monkeypatch):
    def fake_generate_json_response(*, provider, model, system_prompt, user_prompt):
        return AssistantLLMResult(
            provider=provider,
            model=model,
            content=(
                '{"subject":"Reply to lead","body":"Style: friendly\\nTone: friendly\\nGoal: Answer the lead naturally and move the conversation forward.\\n\\n'
                'Hi Reference Lead,\\n\\nThanks for reaching out. I can help with the property details and next steps.\\n\\nBest,\\nAgent"}'
            ),
        )

    monkeypatch.setattr("app.services.lead_communications.configured_provider_name", lambda: "nvidia")
    monkeypatch.setattr("app.services.lead_communications.fallback_provider_name", lambda: "fallback")
    monkeypatch.setattr("app.services.lead_communications.provider_is_configured", lambda provider: provider == "nvidia")
    monkeypatch.setattr("app.services.lead_communications.model_for_provider", lambda provider: "test-model")
    monkeypatch.setattr("app.services.lead_communications.generate_json_response", fake_generate_json_response)
    lead_id = _seed_reference_lead()

    response = client.post(
        f"/api/leads/{lead_id}/studio-drafts/generate",
        json={
            "draft_kind": "simple_reply",
            "tone": "friendly",
            "goal": "Answer the lead naturally and move the conversation forward.",
        },
    )

    assert response.status_code == 200
    body = response.json()["body"]
    assert "Tone:" not in body
    assert "Style:" not in body
    assert "Goal:" not in body
    assert "Answer the lead naturally and move the conversation forward." not in body
    assert "Hi Reference Lead" in body


def test_lead_studio_preset_suggestions_return_structured_cards():
    lead_id = _seed_reference_lead()

    response = client.get(f"/api/leads/{lead_id}/studio-presets")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 3
    assert {item["id"] for item in payload} == {"fast-reply", "new-intro", "representation"}
    assert all(item["draft_kind"] in {"simple_reply", "new_lead_intro", "right_to_represent"} for item in payload)
    assert all(item["preview_subject"] for item in payload)
    assert all("reason" in item for item in payload)


def test_lead_studio_events_are_logged_for_preset_and_mail_actions():
    lead_id = _seed_reference_lead()

    response = client.post(
        f"/api/leads/{lead_id}/studio-events",
        json={
            "event_type": "preset_selected",
            "preset_id": "fast-reply",
            "draft_kind": "simple_reply",
            "tone": "urgent",
            "metadata": {"source": "preset-card"},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["event_type"] == "preset_selected"
    assert payload["preset_id"] == "fast-reply"

    response = client.post(
        f"/api/leads/{lead_id}/studio-events",
        json={
            "event_type": "mail_opened",
            "preset_id": "fast-reply",
            "draft_kind": "simple_reply",
            "tone": "urgent",
            "metadata": {"source": "generate-open-mail"},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["event_type"] == "mail_opened"
    assert payload["metadata"]["source"] == "generate-open-mail"

    detail = client.get(f"/api/leads/{lead_id}")
    assert detail.status_code == 200


def test_lead_studio_metrics_roll_up_acceptance_events():
    lead_id = _seed_reference_lead()

    for payload in [
        {"event_type": "preset_selected", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"},
        {"event_type": "mail_opened", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"},
        {"event_type": "draft_sent", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"},
    ]:
        response = client.post(f"/api/leads/{lead_id}/studio-events", json=payload)
        assert response.status_code == 200

    response = client.get(f"/api/leads/{lead_id}/studio-metrics")
    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert payload[0]["preset_id"] == "fast-reply"
    assert payload[0]["selected_count"] == 1
    assert payload[0]["mail_opened_count"] == 1
    assert payload[0]["sent_count"] == 1
    assert payload[0]["mail_open_rate"] == 1.0
    assert payload[0]["sent_rate"] == 1.0


def test_global_lead_studio_metrics_aggregate_across_leads():
    lead_a = _seed_reference_lead()
    lead_b = _seed_reference_lead()

    client.post(f"/api/leads/{lead_a}/studio-events", json={"event_type": "preset_selected", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"})
    client.post(f"/api/leads/{lead_a}/studio-events", json={"event_type": "mail_opened", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"})
    client.post(f"/api/leads/{lead_b}/studio-events", json={"event_type": "preset_selected", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"})
    client.post(f"/api/leads/{lead_b}/studio-events", json={"event_type": "draft_sent", "preset_id": "fast-reply", "draft_kind": "simple_reply", "tone": "urgent"})

    response = client.get("/api/leads/analytics/studio-metrics")
    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert payload[0]["preset_id"] == "fast-reply"
    assert payload[0]["lead_count"] >= 2
    assert payload[0]["selected_count"] >= 2
    assert payload[0]["mail_opened_count"] >= 1
    assert payload[0]["sent_count"] >= 1


def test_reply_suggestions_are_generated_from_thread_context():
    response = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Taylor Followup",
                "email": "taylor@example.com",
                "phone": "555-818-2222",
                "message": "Is this still available? We want to move in 2 months and need help understanding affordability.",
                "budget": 875000,
                "property_address": "42 Harbor View",
            },
        },
    )
    assert response.status_code == 200
    lead_id = response.json()["id"]

    suggestions = client.post(
        f"/api/leads/{lead_id}/reply-suggestions",
        json={"tone": "friendly", "strategy": "auto", "count": 3},
    )
    assert suggestions.status_code == 200
    payload = suggestions.json()
    assert len(payload) >= 2
    assert all(item["text"] for item in payload)
    assert any(item["strategy"] in {"qualify", "finance"} for item in payload)
    assert any("available" in item["source_context_summary"].lower() or "financing" in item["source_context_summary"].lower() for item in payload)


def test_reply_suggestions_respect_selected_strategy():
    leads = client.get("/api/leads")
    lead_id = leads.json()[0]["id"]

    suggestions = client.post(
        f"/api/leads/{lead_id}/reply-suggestions",
        json={"tone": "professional", "strategy": "finance", "count": 3},
    )
    assert suggestions.status_code == 200
    payload = suggestions.json()
    assert payload
    assert all(item["strategy"] == "finance" for item in payload[:1]) or any(item["strategy"] == "finance" for item in payload)


def test_inbound_lead_intake_creates_lead_with_sequence_and_draft():
    response = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Avery Buyer",
                "email": "avery@example.com",
                "phone": "555-111-2222",
                "message": "Is this home still available? We want to move soon.",
                "budget": 950000,
            },
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "website"
    assert payload["follow_up_sequence"]["template"]
    assert payload["conversation_messages"]
    assert payload["followup_drafts"]


def test_sequence_templates_list_and_update():
    list_response = client.get("/api/leads/sequence-templates")
    assert list_response.status_code == 200
    templates = list_response.json()
    assert templates
    template_id = templates[0]["id"]

    update_response = client.put(
        f"/api/leads/sequence-templates/{template_id}",
        json={"description": "Updated from test"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["description"] == "Updated from test"


def test_source_webhook_ingests_lead_and_run_automation_advances_sequence():
    webhook_response = client.post(
        "/api/leads/webhooks/zillow",
        json={
            "full_name": "Jordan Zillow",
            "email": "jordan@example.com",
            "phone": "5553334444",
            "message": "Is this still available? We want to tour it this week.",
            "budget": 1100000,
        },
    )
    assert webhook_response.status_code == 200
    payload = webhook_response.json()
    lead_id = payload["id"]
    assert payload["follow_up_sequence"]["template_id"] == "new-lead-speed-to-lead"

    update_response = client.put(
        f"/api/leads/{lead_id}",
        json={"next_follow_up_at": "2026-03-20T10:00:00+00:00"},
    )
    assert update_response.status_code == 200

    with client as run_client:
        response = run_client.post("/api/leads/automation/run?limit=100", json={})
    assert response.status_code == 200
    summary = response.json()
    assert summary["processed_leads"] >= 1

    detail_response = client.get(f"/api/leads/{lead_id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["followup_drafts"]
    assert detail["follow_up_sequence"]["execution_status"] in {"draft_ready", "completed", "sent", "queued_for_review"}


def test_source_webhook_secret_validation(monkeypatch):
    monkeypatch.setattr(settings, "lead_webhook_secret", "top-secret")
    response = client.post(
        "/api/leads/webhooks/website",
        headers={"X-Webhook-Secret": "wrong-secret"},
        json={"name": "Blocked Lead", "message": "Hello"},
    )
    assert response.status_code == 401
    monkeypatch.setattr(settings, "lead_webhook_secret", None)


def test_automation_guardrails_queue_financing_sensitive_followup_for_review():
    client.put(
        "/api/automation/preferences",
        json={
            "automation_mode": "review_before_send",
            "safe_auto_send_enabled": False,
            "human_review_on_financing": True,
        },
    )
    intake = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Morgan Financing",
                "email": "morgan@example.com",
                "phone": "5551119999",
                "message": "Can you help explain mortgage rates and whether we should get pre-approved first?",
            },
        },
    )
    assert intake.status_code == 200
    lead_id = intake.json()["id"]

    run_response = client.post("/api/leads/automation/run?limit=100", json={})
    assert run_response.status_code == 200
    summary = run_response.json()
    assert summary["review_queued"] >= 1

    detail = client.get(f"/api/leads/{lead_id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["follow_up_sequence"]["review_required"] is True
    assert payload["follow_up_sequence"]["execution_status"] == "queued_for_review"
    assert any((draft.get("metadata") or {}).get("approval_state") == "review_required" for draft in payload["followup_drafts"])


def test_review_queue_item_can_be_discarded_and_lead_can_be_paused():
    client.put("/api/automation/preferences", json={"automation_mode": "review_before_send"})
    intake = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Queue Review Lead",
                "phone": "5551010101",
                "message": "Can you explain lender options before we decide?",
            },
        },
    )
    assert intake.status_code == 200
    lead_id = intake.json()["id"]

    client.post("/api/leads/automation/run?limit=100", json={})
    queue = client.get("/api/automation/review-queue").json()
    item = next(row for row in queue if row["lead_id"] == lead_id)

    discard = client.post(f"/api/leads/{lead_id}/followup-drafts/{item['draft_id']}/review", json={"action": "discard"})
    assert discard.status_code == 200

    pause = client.put(f"/api/leads/{lead_id}/automation-state", json={"enabled": False, "pause_reason": "Paused from test"})
    assert pause.status_code == 200
    assert pause.json()["follow_up_sequence"]["status"] == "paused"


def test_review_queue_item_supports_manual_handoff_and_pause_actions():
    client.put("/api/automation/preferences", json={"automation_mode": "review_before_send"})

    intake_manual = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Manual Handoff Lead",
                "phone": "5553030303",
                "message": "Can you explain financing options before we choose a lender?",
            },
        },
    )
    assert intake_manual.status_code == 200
    manual_lead_id = intake_manual.json()["id"]

    client.post("/api/leads/automation/run?limit=100", json={})
    manual_queue = client.get("/api/automation/review-queue").json()
    manual_item = next(row for row in manual_queue if row["lead_id"] == manual_lead_id)

    mark_manual = client.post(
        f"/api/leads/{manual_lead_id}/followup-drafts/{manual_item['draft_id']}/review",
        json={"action": "mark_manual"},
    )
    assert mark_manual.status_code == 200
    manual_payload = mark_manual.json()["follow_up_sequence"]
    assert manual_payload["force_manual"] is True
    assert manual_payload["execution_status"] == "manual_only"
    assert manual_payload["review_required"] is False
    assert manual_payload["metrics"]["last_outcome_summary"] == "Lead moved to manual handling from the review queue."

    intake_pause = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Pause Review Lead",
                "phone": "5554040404",
                "message": "Please walk me through lender choices before we move forward.",
            },
        },
    )
    assert intake_pause.status_code == 200
    pause_lead_id = intake_pause.json()["id"]

    client.post("/api/leads/automation/run?limit=100", json={})
    pause_queue = client.get("/api/automation/review-queue").json()
    pause_item = next(row for row in pause_queue if row["lead_id"] == pause_lead_id)

    pause_review = client.post(
        f"/api/leads/{pause_lead_id}/followup-drafts/{pause_item['draft_id']}/review",
        json={"action": "pause_automation"},
    )
    assert pause_review.status_code == 200
    pause_payload = pause_review.json()["follow_up_sequence"]
    assert pause_payload["status"] == "paused"
    assert pause_payload["execution_status"] == "paused"
    assert pause_payload["pause_reason"] == "Paused from review queue"
    assert pause_payload["review_required"] is False
    assert pause_payload["metrics"]["last_outcome_summary"] == "Lead automation paused from the review queue."

    performance = client.get("/api/automation/performance")
    assert performance.status_code == 200
    manual_row = next(item for item in performance.json() if item["lead_id"] == manual_lead_id)
    assert manual_row["performance_status"] == "Manual"

    performance = client.get("/api/automation/performance")
    pause_row = next(item for item in performance.json() if item["lead_id"] == pause_lead_id)
    assert pause_row["performance_status"] == "Paused"


def test_review_queue_approval_uses_template_delay_and_clears_review_state():
    token = _login_token()
    headers = _auth_headers(token)
    client.put("/api/automation/preferences", headers=headers, json={"automation_mode": "review_before_send"})
    intake = client.post(
        "/api/leads/intake",
        headers=headers,
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Approved Review Lead",
                "phone": "5555050505",
                "message": "Can you explain lender options before we decide?",
            },
        },
    )
    assert intake.status_code == 200
    lead_id = intake.json()["id"]

    client.post("/api/leads/automation/run?limit=100", headers=headers, json={})
    queue = client.get("/api/automation/review-queue", headers=headers).json()
    item = next(row for row in queue if row["lead_id"] == lead_id)

    approved = client.post(
        f"/api/leads/{lead_id}/followup-drafts/{item['draft_id']}/review",
        headers=headers,
        json={"action": "approve_send"},
    )
    assert approved.status_code == 200
    payload = approved.json()
    sequence = payload["follow_up_sequence"]
    scheduled_for = datetime.fromisoformat(sequence["scheduled_for"].replace("Z", "+00:00"))
    assert sequence["current_step"] == "Same-day follow-up"
    assert sequence["execution_status"] == "sent"
    assert sequence["review_required"] is False
    assert sequence["metrics"]["last_outcome_summary"] == "Agent approved and sent queued automation draft."
    assert scheduled_for - datetime.now(timezone.utc) > timedelta(hours=3, minutes=30)

    performance = client.get("/api/automation/performance", headers=headers)
    assert performance.status_code == 200
    row = next(item for item in performance.json() if item["lead_id"] == lead_id)
    assert row["performance_status"] in {"Active", "Replied"}
    assert row["review_required_count"] == 0
    assert row["last_outcome_summary"] == "Agent approved and sent queued automation draft."
    last_run_at = datetime.fromisoformat(row["last_automation_run_at"].replace("Z", "+00:00"))
    assert datetime.now(timezone.utc) - last_run_at < timedelta(minutes=1)



def test_automation_workflow_end_to_end_status_transitions_and_reporting():
    token = _login_token()
    headers = _auth_headers(token)
    client.put(
        "/api/automation/preferences",
        headers=headers,
        json={
            "automation_mode": "review_before_send",
            "safe_auto_send_enabled": False,
            "human_review_on_financing": True,
        },
    )
    intake = client.post(
        "/api/leads/intake",
        headers=headers,
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Workflow Validation Lead",
                "phone": "5556060606",
                "message": "Can you explain lender options and rates before we tour homes?",
            },
        },
    )
    assert intake.status_code == 200
    lead_id = intake.json()["id"]

    run_response = client.post("/api/leads/automation/run?limit=100", headers=headers, json={})
    assert run_response.status_code == 200

    queue = client.get("/api/automation/review-queue", headers=headers)
    assert queue.status_code == 200
    item = next(row for row in queue.json() if row["lead_id"] == lead_id)
    assert item["safety_decision"] == "review_required"
    assert "review" in item["review_reason"].lower()

    analytics = client.get("/api/automation/analytics", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["holds"] >= 1

    performance_before = client.get("/api/automation/performance", headers=headers)
    assert performance_before.status_code == 200
    before_row = next(row for row in performance_before.json() if row["lead_id"] == lead_id)
    assert before_row["performance_status"] == "Awaiting review"
    assert before_row["review_required_count"] >= 1

    approved = client.post(
        f"/api/leads/{lead_id}/followup-drafts/{item['draft_id']}/review",
        headers=headers,
        json={"action": "approve_send"},
    )
    assert approved.status_code == 200
    approved_payload = approved.json()["follow_up_sequence"]
    assert approved_payload["review_required"] is False
    assert approved_payload["execution_status"] == "sent"
    assert approved_payload["current_step"] == "Same-day follow-up"
    assert approved_payload["metrics"]["sent"] >= 1
    assert approved_payload["metrics"]["last_outcome_summary"] == "Agent approved and sent queued automation draft."

    detail = client.get(f"/api/leads/{lead_id}", headers=headers)
    assert detail.status_code == 200
    assert any(
        (entry.get("channel") or "").lower() in {"email", "text"}
        and (entry.get("direction") or "").lower() == "outbound"
        for entry in detail.json()["interactions"]
    )

    performance_after = client.get("/api/automation/performance", headers=headers)
    assert performance_after.status_code == 200
    after_row = next(row for row in performance_after.json() if row["lead_id"] == lead_id)
    assert after_row["performance_status"] in {"Active", "Replied"}
    assert after_row["review_required_count"] == 0
    assert after_row["last_outcome_summary"] == "Agent approved and sent queued automation draft."
    assert after_row["next_scheduled_run_at"]
    assert after_row["last_automation_run_at"]


def test_review_queue_approval_rejects_sms_send_when_phone_is_missing():
    token = _login_token()
    headers = _auth_headers(token)
    client.put("/api/automation/preferences", headers=headers, json={"automation_mode": "review_before_send"})
    intake = client.post(
        "/api/leads/intake",
        headers=headers,
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Missing Phone Review Lead",
                "message": "Text me the next steps when you can.",
            },
        },
    )
    assert intake.status_code == 200
    lead_id = intake.json()["id"]

    run_response = client.post("/api/leads/automation/run?limit=100", headers=headers, json={})
    assert run_response.status_code == 200

    queue = client.get("/api/automation/review-queue", headers=headers)
    assert queue.status_code == 200
    item = next(row for row in queue.json() if row["lead_id"] == lead_id)

    approved = client.post(
        f"/api/leads/{lead_id}/followup-drafts/{item['draft_id']}/review",
        headers=headers,
        json={"action": "approve_send"},
    )
    assert approved.status_code == 422
    assert "phone number" in approved.json()["detail"].lower()



def test_lead_automation_state_supports_mode_override_and_template_reassignment():
    intake = client.post(
        "/api/leads/intake",
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Override Sequence Lead",
                "phone": "5552020202",
                "message": "We want to see a few options next month.",
            },
        },
    )
    assert intake.status_code == 200
    lead_id = intake.json()["id"]

    update = client.put(
        f"/api/leads/{lead_id}/automation-state",
        json={
            "automation_mode": "manual_only",
            "sequence_template_id": "long-term-nurture",
        },
    )
    assert update.status_code == 200
    payload = update.json()
    assert payload["follow_up_sequence"]["template_id"] == "long-term-nurture"
    assert payload["follow_up_sequence"]["template"] == "Long-Term Nurture"
    assert payload["follow_up_sequence"]["mode_override"] == "manual_only"
    assert payload["follow_up_sequence"]["current_step"] == "Market pulse"

    performance = client.get("/api/automation/performance")
    assert performance.status_code == 200
    row = next(item for item in performance.json() if item["lead_id"] == lead_id)
    assert row["sequence_template_id"] == "long-term-nurture"
    assert row["sequence_template_name"] == "Long-Term Nurture"
    assert row["automation_mode_override"] == "manual_only"
