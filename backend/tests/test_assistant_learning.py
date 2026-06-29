from __future__ import annotations

import atexit

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.agent_learning import ActionFeedbackEvent
from app.services.assistant_learning import can_auto_execute_with_learning


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


client = TestClient(app)
client.__enter__()
atexit.register(lambda: client.__exit__(None, None, None))


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


_AUTH = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
client.headers.update(_auth_headers(_AUTH["access_token"]))


def test_assistant_learning_preferences_and_insights_reset_flow():
    preferences_response = client.get("/api/assistant/preferences")
    assert preferences_response.status_code == 200
    preferences = preferences_response.json()
    assert preferences["learning_enabled"] is True

    disable_response = client.put(
        "/api/assistant/preferences",
        json={"learning_enabled": False},
    )
    assert disable_response.status_code == 200
    assert disable_response.json()["learning_enabled"] is False

    insights_response = client.get("/api/assistant/learning/insights")
    assert insights_response.status_code == 200
    insights = insights_response.json()
    assert insights["learning_enabled"] is False
    assert "summary" in insights

    enable_response = client.put(
        "/api/assistant/preferences",
        json={"learning_enabled": True},
    )
    assert enable_response.status_code == 200
    assert enable_response.json()["learning_enabled"] is True

    reset_response = client.post("/api/assistant/learning/reset")
    assert reset_response.status_code == 200
    reset_payload = reset_response.json()
    assert reset_payload["learning_enabled"] is True
    assert reset_payload["sample_count"] == 0


def test_learning_auto_gate_keeps_base_auto_execution_without_samples():
    with SessionLocal() as db:
        decision = can_auto_execute_with_learning(
            db,
            team_id=9991,
            user_id=9992,
            action_type="createTask",
            payload={"title": "Follow up with Jamie Buyer"},
            context={"team_id": 9991, "user_id": 9992, "assistant_auto_mode": "assist"},
            base_allowed=True,
        )

    assert decision.allowed is True
    assert decision.explanation is None
    assert decision.confidence is None


def test_recommendation_feedback_bridge_records_learning_event():
    recommendation_id = "learning-feedback-check"
    response = client.put(
        f"/api/recommendations/{recommendation_id}/state",
        json={
            "status": "done",
            "recommendation_type": "follow_up_recommendation",
            "title": "Call Jamie Buyer",
            "reason": "Lead has gone quiet for 3 days.",
            "related_entity_type": "lead",
            "related_entity_id": 1,
            "entity_label": "Jamie Buyer",
            "suggested_prompt": "Create a follow-up task",
            "source_signals": ["overdue_followup", "lead_hot"],
        },
    )
    assert response.status_code == 200

    with SessionLocal() as db:
        event = (
            db.query(ActionFeedbackEvent)
            .filter(ActionFeedbackEvent.recommendation_id == recommendation_id)
            .order_by(ActionFeedbackEvent.created_at.desc())
            .first()
        )

    assert event is not None
    assert event.signal == "recommendation_done"
    assert event.action_type == "follow_up_recommendation"
