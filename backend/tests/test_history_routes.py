import json

from fastapi.testclient import TestClient

from app.main import app
from app.db import history as history_db


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


client.headers.update(_auth_headers(_login("demo.owner@example.test", "OpenSourceDemoPass!42")["access_token"]))


def test_recent_history_supports_kind_and_search_filters(tmp_path, monkeypatch):
    monkeypatch.setattr(history_db, "HISTORY_DIR", tmp_path)
    tmp_path.mkdir(exist_ok=True)

    entries = [
        {
            "kind": "listing",
            "input": {"address": "123 Ocean View Ave", "city": "Long Beach"},
            "output": {"headline": "Oceanfront listing"},
            "created_at": "2026-03-24T12:00:00",
        },
        {
            "kind": "lead",
            "input": {"lead_name": "Jamie Carter", "question": "Need a condo near downtown"},
            "output": {"reply": "Let's book a tour."},
            "created_at": "2026-03-24T11:00:00",
        },
        {
            "kind": "investment",
            "input": {"property_price": 850000, "address": "55 Hill St"},
            "output": {"summary": "Strong cap rate in Long Beach"},
            "created_at": "2026-03-24T10:00:00",
        },
    ]

    for index, entry in enumerate(entries):
        (tmp_path / f"entry-{index}.json").write_text(json.dumps(entry), encoding="utf-8")

    response = client.get("/api/history/recent?kind=listing&search=ocean&limit=10")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["kind"] == "listing"
    assert payload[0]["input"]["address"] == "123 Ocean View Ave"


def test_recent_history_search_matches_output_payload(tmp_path, monkeypatch):
    monkeypatch.setattr(history_db, "HISTORY_DIR", tmp_path)
    tmp_path.mkdir(exist_ok=True)

    entry = {
        "kind": "investment",
        "input": {"property_price": 925000},
        "output": {"summary": "Value-add duplex with room for ADU upside"},
        "created_at": "2026-03-24T09:00:00",
    }
    (tmp_path / "investment.json").write_text(json.dumps(entry), encoding="utf-8")

    response = client.get("/api/history/recent?search=adu")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["kind"] == "investment"
