from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import insert

from app.main import app
from app.core.database import SessionLocal
from app.models.investment import Investment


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


def _analysis_payload() -> dict:
    return {
        "property_price": 875000,
        "rent_estimate": 3900,
        "expenses": 1400,
        "financing_terms": {
            "down_payment": 175000,
            "loan_term": 30,
            "interest_rate": 6.35,
        },
    }


def test_investment_analysis_persists_owner_and_team_scope():
    login = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    response = client.post(
        "/api/investments/analyze",
        headers=_auth_headers(login["access_token"]),
        json=_analysis_payload(),
    )
    assert response.status_code == 200
    investment_id = response.json()["id"]

    with SessionLocal() as db:
        investment = db.query(Investment).filter(Investment.id == investment_id).first()
        assert investment is not None
        assert investment.team_id == login["user"]["team_id"]
        assert investment.owner_user_id == login["user"]["id"]


def test_investments_are_user_private_within_team():
    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    agent = _login("demo.agent@example.test", "OpenSourceDemoPass!42")

    create_response = client.post(
        "/api/investments/analyze",
        headers=_auth_headers(broker["access_token"]),
        json=_analysis_payload(),
    )
    assert create_response.status_code == 200
    investment_id = create_response.json()["id"]

    broker_list = client.get("/api/investments/", headers=_auth_headers(broker["access_token"]))
    agent_list = client.get("/api/investments/", headers=_auth_headers(agent["access_token"]))
    assert broker_list.status_code == 200
    assert agent_list.status_code == 200
    assert any(item["id"] == investment_id for item in broker_list.json())
    assert all(item["id"] != investment_id for item in agent_list.json())

    foreign_update = client.put(
        f"/api/investments/{investment_id}",
        headers=_auth_headers(agent["access_token"]),
        json={"investment_summary": "Tamper attempt"},
    )
    assert foreign_update.status_code == 404


def test_cross_team_investment_access_is_blocked():
    team_one = _register_broker("invest_alpha")
    team_two = _register_broker("invest_beta")

    create_response = client.post(
        "/api/investments/analyze",
        headers=_auth_headers(team_two["access_token"]),
        json=_analysis_payload(),
    )
    assert create_response.status_code == 200
    investment_id = create_response.json()["id"]

    list_response = client.get("/api/investments/", headers=_auth_headers(team_one["access_token"]))
    assert list_response.status_code == 200
    assert all(item["id"] != investment_id for item in list_response.json())

    update_response = client.put(
        f"/api/investments/{investment_id}",
        headers=_auth_headers(team_one["access_token"]),
        json={"investment_summary": "Cross-team update"},
    )
    assert update_response.status_code == 404


def test_legacy_investments_with_null_ownership_are_hidden():
    login = _login("demo.owner@example.test", "OpenSourceDemoPass!42")

    with SessionLocal() as db:
        db.execute(
            insert(Investment).values(
                property_price=999000,
                rent_estimate=4500,
                expenses=1600,
                down_payment=200000,
                loan_term=30,
                interest_rate=6.1,
                cap_rate=5.4,
                cash_flow=150.0,
                cash_on_cash_return=1.2,
                roi=0.8,
                monthly_mortgage_payment=3200.0,
                net_operating_income=34800.0,
                investment_summary="Legacy row without ownership",
                recommendations=["Review"],
                team_id=None,
                owner_user_id=None,
            )
        )
        db.commit()

    response = client.get("/api/investments/", headers=_auth_headers(login["access_token"]))
    assert response.status_code == 200
    assert all(item["investment_summary"] != "Legacy row without ownership" for item in response.json())
