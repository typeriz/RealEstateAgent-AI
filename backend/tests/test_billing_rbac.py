from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.models.usage_record import UsageRecord
from app.services.billing import (
    METRIC_AI_MESSAGES,
    PLAN_FREE,
    PLAN_TEAM_BROKER,
    get_or_create_subscription,
)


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


def test_seeded_broker_team_has_team_plan_on_billing_overview():
    login = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    response = client.get("/api/billing/overview", headers=_auth_headers(login["access_token"]))
    assert response.status_code == 200
    overview = response.json()
    assert overview["subscription"]["plan_type"] == PLAN_TEAM_BROKER
    assert overview["feature_access"]["team_control"] is True
    assert overview["subscription"]["seat_count"] >= 4


def test_free_broker_cannot_open_team_control_or_automation():
    broker = _register_broker("billing_guard")

    team_response = client.get("/api/team/control-center", headers=_auth_headers(broker["access_token"]))
    assert team_response.status_code == 402

    automation_response = client.get("/api/automation/provider-status", headers=_auth_headers(broker["access_token"]))
    assert automation_response.status_code == 402

    billing_response = client.get("/api/billing/overview", headers=_auth_headers(broker["access_token"]))
    assert billing_response.status_code == 200
    assert billing_response.json()["subscription"]["plan_type"] == PLAN_FREE


def test_team_lead_can_open_team_control():
    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    invite_response = client.post(
        "/api/auth/invites",
        headers=_auth_headers(broker["access_token"]),
        json={"email": f"lead.{uuid4().hex[:8]}@example.com", "role": "team_lead"},
    )
    assert invite_response.status_code == 200
    invite_token = invite_response.json()["invite_url"].rsplit("/", 1)[-1]

    accept_response = client.post(
        f"/api/auth/invites/{invite_token}/accept",
        json={
            "full_name": "Tina Team Lead",
            "username": f"team_lead_{uuid4().hex[:6]}",
            "password": "OpenSourceDemoPass!42",
        },
    )
    assert accept_response.status_code == 200

    response = client.get("/api/team/control-center", headers=_auth_headers(accept_response.json()["access_token"]))
    assert response.status_code == 200


def test_free_team_ai_limit_is_enforced():
    broker = _register_broker("ai_limit")
    team_id = broker["user"]["team_id"]

    with SessionLocal() as db:
        subscription = get_or_create_subscription(db, team_id)
        record = UsageRecord(
            team_id=team_id,
            metric_key=METRIC_AI_MESSAGES,
            period_start=subscription.current_period_start,
            period_end=subscription.current_period_end,
            used_count=25,
            metadata_json={},
        )
        db.add(record)
        db.commit()

    response = client.post(
        "/api/assistant/chat",
        headers=_auth_headers(broker["access_token"]),
        json={"message": "Summarize my top priorities.", "context": {"route": "/dashboard"}},
    )
    assert response.status_code == 402
    assert "limit reached" in response.text.lower()
