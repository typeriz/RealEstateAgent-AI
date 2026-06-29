from fastapi.testclient import TestClient
from uuid import uuid4

from app.main import app


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _register_broker(prefix: str) -> dict:
    suffix = uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"{prefix}_{suffix}",
            "full_name": f"{prefix.title()} Broker",
            "email": f"{prefix}.{suffix}@example.com",
            "password": "OpenSourceDemoPass!42",
            "team_name": f"{prefix.title()} Realty",
            "role": "admin",
        },
    )
    assert response.status_code == 200
    return response.json()


def test_proactive_recommendations_for_lead_and_snooze():
    auth = _register_broker("proactive")
    headers = _auth_headers(auth["access_token"])
    created = client.post(
        "/api/leads/intake",
        headers=headers,
        json={
            "source": "website",
            "payload": {
                "name": "Proactive Buyer",
                "email": "proactive@example.com",
                "budget": 925000,
                "message": "Is this still available? We want to move in 2 months and need help understanding affordability.",
                "property_address": "123 Test Avenue",
            },
            "sequence_template_id": "new-lead-speed-to-lead",
        },
    )
    assert created.status_code == 200
    lead = created.json()

    response = client.get(
        f"/api/proactive/recommendations?surface=leads&entity_type=lead&entity_id={lead['id']}",
        headers=headers,
    )
    assert response.status_code == 200
    recommendations = response.json()
    assert recommendations
    assert any(item["related_entity_type"] == "lead" for item in recommendations)
    assert any(item["recommendation_type"] in {"lead_follow_up", "finance_question", "qualification_gap"} for item in recommendations)

    recommendation = recommendations[0]
    update = client.put(
        f"/api/recommendations/{recommendation['id']}/state",
        headers=headers,
        json={
            "status": "snoozed",
            "snooze_hours": 4,
            "recommendation_type": recommendation.get("recommendation_type"),
            "title": recommendation["title"],
            "reason": recommendation["reason"],
            "related_entity_type": recommendation.get("related_entity_type"),
            "related_entity_id": recommendation.get("related_entity_id"),
            "entity_label": recommendation.get("entity_label"),
            "action_path": recommendation.get("action_path"),
            "suggested_prompt": recommendation.get("suggested_prompt"),
            "source_signals": recommendation.get("source_signals", []),
        },
    )
    assert update.status_code == 200

    refreshed = client.get(
        f"/api/proactive/recommendations?surface=leads&entity_type=lead&entity_id={lead['id']}",
        headers=headers,
    )
    assert refreshed.status_code == 200
    refreshed_ids = {item["id"] for item in refreshed.json()}
    assert recommendation["id"] not in refreshed_ids


def test_dashboard_stats_include_proactive_recommendations():
    auth = _register_broker("dashboard")
    response = client.get("/api/dashboard/stats", headers=_auth_headers(auth["access_token"]))
    assert response.status_code == 200
    payload = response.json()
    assert "recommendations" in payload
    if payload["recommendations"]:
        first = payload["recommendations"][0]
        assert "recommendation_type" in first
        assert "source_signals" in first
