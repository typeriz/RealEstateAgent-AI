from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def test_dashboard_stats():
    login = _login("riz@northstarrealty.ai", "Password123!")
    response = client.get("/api/dashboard/stats", headers=_auth_headers(login["access_token"]))
    assert response.status_code == 200
    data = response.json()
    assert "metrics" in data
    assert "featured_listings" in data
    assert "recent_leads" in data
    assert "due_today_tasks" in data
    assert "pipeline_items" in data
    assert "recent_activity" in data
    assert "active_listings" in data["metrics"]
    assert "tasks_due_today" in data["metrics"]
    assert "total_listings" in data
    assert "total_leads" in data
    assert "total_investments" in data
    assert "recent_entries" in data
    assert "activity_by_day" in data
    assert "investment_summary" in data


def test_dashboard_stats_only_count_owned_investments():
    broker = _login("riz@northstarrealty.ai", "Password123!")
    agent = _login("marcus@northstarrealty.ai", "Password123!")

    baseline_broker = client.get("/api/dashboard/stats", headers=_auth_headers(broker["access_token"]))
    baseline_agent = client.get("/api/dashboard/stats", headers=_auth_headers(agent["access_token"]))
    assert baseline_broker.status_code == 200
    assert baseline_agent.status_code == 200
    broker_before = baseline_broker.json()["total_investments"]
    agent_before = baseline_agent.json()["total_investments"]

    analyze_payload = {
        "property_price": 925000,
        "rent_estimate": 4200,
        "expenses": 1500,
        "financing_terms": {
            "down_payment": 185000,
            "loan_term": 30,
            "interest_rate": 6.5,
        },
    }
    broker_create = client.post(
        "/api/investments/analyze",
        headers=_auth_headers(broker["access_token"]),
        json=analyze_payload,
    )
    assert broker_create.status_code == 200

    agent_create = client.post(
        "/api/investments/analyze",
        headers=_auth_headers(agent["access_token"]),
        json=analyze_payload,
    )
    assert agent_create.status_code == 200

    broker_stats = client.get("/api/dashboard/stats", headers=_auth_headers(broker["access_token"]))
    agent_stats = client.get("/api/dashboard/stats", headers=_auth_headers(agent["access_token"]))
    assert broker_stats.status_code == 200
    assert agent_stats.status_code == 200

    assert broker_stats.json()["total_investments"] == broker_before + 1
    assert agent_stats.json()["total_investments"] == agent_before + 1
