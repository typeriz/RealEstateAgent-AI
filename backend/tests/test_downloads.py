from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.db.models import User
from app.models.managed_download import ManagedDownload


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str = "riz@northstarrealty.ai", password: str = "Password123!") -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def test_downloads_route_lists_managed_finance_exports():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    proposal = client.post(
        "/api/integrations/mail/proposals",
        headers=headers,
        json={
            "client_name": "Morgan Buyer",
            "to_email": "morgan@example.com",
            "title": "Managed downloads proposal",
            "variant": "buyer",
            "home_price": 725000,
            "down_payment": 145000,
            "annual_rate_percent": 6.2,
            "term_years": 30,
            "annual_taxes": 0,
            "annual_insurance": 0,
            "monthly_pmi": 0,
            "monthly_hoa": 0,
            "fixed30_rate": 6.2,
            "arm5_rate": 5.5,
            "arm7_rate": 5.7,
            "arm10_rate": 5.9,
        },
    )
    assert proposal.status_code == 200

    downloads = client.get("/api/downloads?source=finance_export", headers=headers)
    assert downloads.status_code == 200
    items = downloads.json()["items"]
    assert items
    assert any(item["category"] == "spreadsheet" for item in items)
    assert any(item["category"] == "pdf" for item in items)


def test_download_attach_route_adds_managed_file_to_draft():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    proposal = client.post(
        "/api/integrations/mail/proposals",
        headers=headers,
        json={
            "client_name": "Taylor Agent",
            "to_email": "taylor@example.com",
            "title": "Attach download flow",
            "variant": "buyer",
            "home_price": 710000,
            "down_payment": 142000,
            "annual_rate_percent": 6.0,
            "term_years": 30,
            "annual_taxes": 0,
            "annual_insurance": 0,
            "monthly_pmi": 0,
            "monthly_hoa": 0,
            "fixed30_rate": 6.0,
            "arm5_rate": 5.3,
            "arm7_rate": 5.5,
            "arm10_rate": 5.8,
        },
    )
    assert proposal.status_code == 200
    draft_id = proposal.json()["draft_id"]

    downloads = client.get("/api/downloads?category=spreadsheet", headers=headers)
    assert downloads.status_code == 200
    download_id = downloads.json()["items"][0]["id"]

    attach_response = client.post(f"/api/downloads/{download_id}/attach", headers=headers, json={"draft_id": draft_id})
    assert attach_response.status_code == 200
    payload = attach_response.json()
    assert payload["id"] == draft_id
    assert any(item["id"] == download_id for item in payload["download_attachments"])


def test_download_file_route_blocks_invalid_storage_path():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    unsafe_id = f"unsafe-{uuid4().hex}"
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == auth["user"]["email"]).first()
        assert user is not None
        row = ManagedDownload(
            id=unsafe_id,
            team_id=user.team_id,
            user_id=user.id,
            filename="unsafe.pdf",
            original_filename="unsafe.pdf",
            mime_type="application/pdf",
            file_size=5,
            category="pdf",
            source_label="assistant_generated",
            created_by="assistant",
            storage_path="../../outside.pdf",
            assistant_accessible=True,
            created_at=datetime.now(timezone.utc),
        )
        db.add(row)
        db.commit()

    response = client.get(f"/api/downloads/{unsafe_id}/file", headers=headers)
    assert response.status_code == 400
    with SessionLocal() as db:
        db.query(ManagedDownload).filter(ManagedDownload.id == unsafe_id).delete()
        db.commit()
