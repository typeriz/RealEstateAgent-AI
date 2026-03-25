from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_dashboard_stats():
    response = client.get("/api/dashboard/stats")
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
