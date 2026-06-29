from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


client.headers.update(_auth_headers(_login("demo.owner@example.test", "OpenSourceDemoPass!42")["access_token"]))


def test_automation_provider_status_and_worker_shape():
    provider_response = client.get("/api/automation/provider-status")
    assert provider_response.status_code == 200
    provider_payload = provider_response.json()
    assert "shared_webhook_secret_configured" in provider_payload
    assert "endpoints" in provider_payload
    assert provider_payload["endpoints"]["twilio_sms"].endswith("/api/integrations/sms/twilio/webhook")

    worker_response = client.get("/api/automation/worker-status")
    assert worker_response.status_code == 200
    worker_payload = worker_response.json()
    assert "interval_seconds" in worker_payload
    assert "last_sequence_summary" in worker_payload


def test_automation_worker_updates_and_performance_route():
    update_response = client.put("/api/automation/worker-status", json={"enabled": True, "interval_seconds": 900})
    assert update_response.status_code == 200
    payload = update_response.json()
    assert payload["enabled"] is True
    assert payload["interval_seconds"] == 900

    performance_response = client.get("/api/automation/performance")
    assert performance_response.status_code == 200
    performance_rows = performance_response.json()
    assert isinstance(performance_rows, list)
    if performance_rows:
        row = performance_rows[0]
        assert "sequence_template_id" in row
        assert "sequence_template_name" in row
        assert "automation_mode_override" in row


def test_automation_preferences_and_review_queue_shape():
    preferences_response = client.put(
        "/api/automation/preferences",
        json={
            "automation_mode": "review_before_send",
            "safe_auto_send_enabled": True,
            "max_unanswered_outbound": 2,
            "human_review_on_financing": True,
        },
    )
    assert preferences_response.status_code == 200
    payload = preferences_response.json()
    assert payload["automation_mode"] == "review_before_send"
    assert payload["safe_auto_send_enabled"] is True

    queue_response = client.get("/api/automation/review-queue")
    assert queue_response.status_code == 200
    assert isinstance(queue_response.json(), list)


def test_automation_analytics_counts_guardrail_holds():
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
                "name": "Analytics Hold Lead",
                "phone": "5559090909",
                "message": "Can you explain lender options and mortgage rates?",
            },
        },
    )
    assert intake.status_code == 200

    run_response = client.post("/api/leads/automation/run?limit=100", json={})
    assert run_response.status_code == 200

    analytics_response = client.get("/api/automation/analytics")
    assert analytics_response.status_code == 200
    assert analytics_response.json()["holds"] >= 1
