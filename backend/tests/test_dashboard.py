from fastapi.testclient import TestClient
from app.main import app
from uuid import uuid4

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


def _create_lead(headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/leads",
        headers=headers,
        json={
            "name": f"Dashboard Tenant Lead {uuid4().hex[:6]}",
            "lead_message": "Need a private tour this week.",
            "property_address": f"{uuid4().hex[:8]} Dashboard Lane",
            "agent_name": "Dashboard Broker",
            "email": f"dashboard.{uuid4().hex[:8]}@example.com",
            "stage": "new",
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_listing(headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/listings/",
        headers=headers,
        json={
            "address": f"77 Dashboard Listing {uuid4().hex[:6]} Ave",
            "price": 850000,
            "property_type": "Condo",
            "bedrooms": 2,
            "bathrooms": 2,
            "square_feet": 1320,
            "city": "Newport Beach",
            "neighborhood": "Balboa Peninsula",
            "status": "available",
            "gallery_images": ["https://example.com/dashboard-listing.jpg"],
            "hoa_information": "Managed building",
        },
    )
    assert response.status_code == 200
    return response.json()


def test_dashboard_stats():
    login = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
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
    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    agent = _login("demo.agent@example.test", "OpenSourceDemoPass!42")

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


def test_dashboard_stats_excludes_other_team_operational_data():
    team_one = _register_broker("dash_alpha")
    team_two = _register_broker("dash_beta")
    team_one_headers = _auth_headers(team_one["access_token"])
    team_two_headers = _auth_headers(team_two["access_token"])

    baseline = client.get("/api/dashboard/stats", headers=team_one_headers)
    assert baseline.status_code == 200
    baseline_data = baseline.json()

    other_lead = _create_lead(team_two_headers)
    other_listing = _create_listing(team_two_headers)
    other_pipeline = client.post(
        "/api/pipeline",
        headers=team_two_headers,
        json={
            "title": "Other team dashboard deal",
            "stage": "lead",
            "deal_value": 640000,
            "lead_id": other_lead["id"],
            "listing_id": other_listing["id"],
        },
    )
    assert other_pipeline.status_code == 200
    other_mls = client.post(
        "/api/mls/opportunities/track",
        headers=team_two_headers,
        json={
            "mls_id": f"dash-{uuid4().hex[:8]}",
            "address": "122 Other Team MLS",
            "city": "Houston",
            "state": "Texas",
            "status": "Active",
            "property_type": "Residential",
            "list_price": 725000,
            "lead_ids": [other_lead["id"]],
            "source_payload": {"provider": "test"},
        },
    )
    assert other_mls.status_code == 200

    after = client.get("/api/dashboard/stats", headers=team_one_headers)
    assert after.status_code == 200
    data = after.json()

    assert data["total_leads"] == baseline_data["total_leads"]
    assert data["total_listings"] == baseline_data["total_listings"]
    assert all(item["id"] != other_lead["id"] for item in data["recent_leads"])
    assert all(item["id"] != other_listing["id"] for item in data["featured_listings"])
    assert all(item["id"] != other_pipeline.json()["id"] for item in data["pipeline_items"])
    assert all(item.get("mls_id") != other_mls.json()["mls_id"] for item in data["mls_buyer_matches"])
