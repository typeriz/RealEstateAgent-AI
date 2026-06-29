from fastapi.testclient import TestClient
from app.main import app
from datetime import datetime, timedelta, timezone
import json

client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


client.headers.update(_auth_headers(_login("demo.owner@example.test", "OpenSourceDemoPass!42")["access_token"]))

def test_search_crm_intelligence_endpoint():
    # 1. Ensure we have some test data via the API or direct DB if needed
    # For integration tests, we can use the leads endpoint to see what's there or create one
    
    # Create a test lead
    lead_data = {
        "name": "Test Search Lead",
        "email": "search_test@example.com",
        "phone": "555-0199",
        "stage": "new",
        "budget": 950000,
        "notes": "Interested in a modern house with a pool and a big garden for their golden retriever dog."
    }
    create_res = client.post("/api/leads/", json=lead_data)
    assert create_res.status_code == 200
    lead_id = create_res.json()["id"]

    # 2. Test the assistant search flow
    session_res = client.post("/api/assistant/sessions", json={"route": "/leads"})
    session_id = session_res.json()["id"]

    # Ask the assistant
    search_query = "Which lead has a dog?"
    message_res = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": search_query,
            "context": {"route": "/leads"}
        }
    )
    assert message_res.status_code == 200
    payload = message_res.json()
    
    # Verify that the searchCRMIntelligence tool was called
    actions = payload.get("actions", [])
    assert any(a["tool_name"] == "searchCRMIntelligence" for a in actions)
    
    search_action = next(a for a in actions if a["tool_name"] == "searchCRMIntelligence")
    items = search_action["result_payload"].get("items", [])
    assert len(items) > 0
    assert any("dog" in item["explanation"].lower() for item in items)
    assert any(item["id"] == lead_id for item in items)

def test_search_crm_intelligence_budget_filter():
    # Ask about budget
    session_res = client.post("/api/assistant/sessions", json={"route": "/leads"})
    session_id = session_res.json()["id"]

    search_query = "Show me leads with budget over 900k"
    message_res = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": search_query,
            "context": {"route": "/leads"}
        }
    )
    assert message_res.status_code == 200
    payload = message_res.json()
    
    actions = payload.get("actions", [])
    search_action = next(a for a in actions if a["tool_name"] == "searchCRMIntelligence")
    items = search_action["result_payload"].get("items", [])
    
    # Should find our test lead from the previous test or any other > 900k
    assert len(items) > 0
    assert all(item["id"] is not None for item in items)
