from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.db import create_lead
from app.db.models import User
from app.models.document import Document
from app.models.managed_download import ManagedDownload


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str = "demo.owner@example.test", password: str = "OpenSourceDemoPass!42") -> dict:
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


def _create_lead_for_email(email: str, *, name: str) -> int:
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).first()
        assert user is not None
        lead = create_lead(
            db,
            {
                "lead_name": name,
                "lead_message": f"{name} needs help tracking a live transaction.",
                "property_address": "123 Fixture Lane",
                "agent_name": user.full_name or user.username or "Fixture Agent",
                "team_id": user.team_id,
                "assigned_agent_id": user.id,
                "assigned_agent_email": user.email,
                "email": f"{uuid4().hex[:8]}@example.com",
                "status": "offer",
                "source": "test",
            },
        )
        return int(lead.id)


def _first_lead_id(headers: dict[str, str]) -> int:
    response = client.get("/api/leads", headers=headers)
    assert response.status_code == 200
    leads = response.json()
    if leads:
        return int(leads[0]["id"])

    return _create_lead_for_email("demo.owner@example.test", name="TC Upload Fixture")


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


def test_download_upload_route_creates_shelf_only_managed_download_without_document():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    response = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("transaction-notes.md", b"# Notes\nNeed escrow update.", "text/markdown"))],
        data={"tags": "tc,notes", "ingest_for_tc": "false"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert item["filename"] == "transaction-notes.md"
    assert item["document_id"] is None
    assert item["tc_ingest_status"] == "not_requested"
    assert item["tags"] == ["tc", "notes"]

    with SessionLocal() as db:
        row = db.query(ManagedDownload).filter(ManagedDownload.id == item["id"]).first()
        assert row is not None
        assert row.document_id is None


def test_download_upload_route_ingests_lead_linked_pdf_for_tc():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    lead_id = _first_lead_id(headers)

    response = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("purchase-agreement.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF", "application/pdf"))],
        data={
            "related_entity_type": "lead",
            "related_entity_id": str(lead_id),
            "ingest_for_tc": "true",
            "tags": "purchase_agreement",
        },
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["related_entity_type"] == "lead"
    assert item["related_entity_id"] == lead_id
    assert item["document_id"]
    assert item["tc_ingest_status"] == "ready"

    with SessionLocal() as db:
        row = db.query(ManagedDownload).filter(ManagedDownload.id == item["id"]).first()
        assert row is not None
        assert row.document_id == item["document_id"]
        document = db.query(Document).filter(Document.id == row.document_id).first()
        assert document is not None
        assert document.lead_id == lead_id
        assert document.filename == "purchase-agreement.pdf"


def test_download_upload_route_marks_unsupported_tc_file_types_without_failing():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    lead_id = _first_lead_id(headers)

    response = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("closing-checklist.xlsx", b"spreadsheet-bytes", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
        data={
            "related_entity_type": "lead",
            "related_entity_id": str(lead_id),
            "ingest_for_tc": "true",
        },
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["filename"] == "closing-checklist.xlsx"
    assert item["document_id"] is None
    assert item["tc_ingest_status"] == "unsupported"


def test_download_upload_route_rejects_cross_team_lead_targets():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    other_team = _register_broker("downloads_scope")
    other_lead_id = _create_lead_for_email(other_team["user"]["email"], name="Private Team Lead")

    response = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("private-packet.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF", "application/pdf"))],
        data={
            "related_entity_type": "lead",
            "related_entity_id": str(other_lead_id),
            "ingest_for_tc": "true",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Lead not found"


def test_download_link_route_promotes_existing_download_into_tc_idempotently():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    lead_id = _first_lead_id(headers)

    upload = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("disclosure-package.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF", "application/pdf"))],
        data={"ingest_for_tc": "false"},
    )
    assert upload.status_code == 200
    item = upload.json()["items"][0]
    assert item["document_id"] is None

    first_link = client.post(
        f"/api/downloads/{item['id']}/link",
        headers=headers,
        json={
            "related_entity_type": "lead",
            "related_entity_id": lead_id,
            "ingest_for_tc": True,
        },
    )
    assert first_link.status_code == 200
    first_payload = first_link.json()
    assert first_payload["related_entity_type"] == "lead"
    assert first_payload["related_entity_id"] == lead_id
    assert first_payload["document_id"]
    assert first_payload["tc_ingest_status"] == "ready"

    second_link = client.post(
        f"/api/downloads/{item['id']}/link",
        headers=headers,
        json={
            "related_entity_type": "lead",
            "related_entity_id": lead_id,
            "ingest_for_tc": True,
        },
    )
    assert second_link.status_code == 200
    second_payload = second_link.json()
    assert second_payload["document_id"] == first_payload["document_id"]
    assert second_payload["tc_ingest_status"] == "ready"

    with SessionLocal() as db:
        documents = db.query(Document).filter(Document.id == first_payload["document_id"]).all()
        assert len(documents) == 1


def test_download_link_route_clears_tc_state_when_relinked_without_ingest():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    first_lead_id = _create_lead_for_email(auth["user"]["email"], name="Original TC Lead")
    second_lead_id = _create_lead_for_email(auth["user"]["email"], name="Relinked Shelf Lead")

    upload = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("timeline.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF", "application/pdf"))],
        data={
            "related_entity_type": "lead",
            "related_entity_id": str(first_lead_id),
            "ingest_for_tc": "true",
        },
    )
    assert upload.status_code == 200
    item = upload.json()["items"][0]
    original_document_id = item["document_id"]
    assert original_document_id

    relink = client.post(
        f"/api/downloads/{item['id']}/link",
        headers=headers,
        json={
            "related_entity_type": "lead",
            "related_entity_id": second_lead_id,
            "ingest_for_tc": False,
        },
    )

    assert relink.status_code == 200
    payload = relink.json()
    assert payload["related_entity_type"] == "lead"
    assert payload["related_entity_id"] == second_lead_id
    assert payload["document_id"] is None
    assert payload["tc_ingest_status"] == "not_requested"

    with SessionLocal() as db:
        document = db.query(Document).filter(Document.id == original_document_id).first()
        assert document is None


def test_delete_download_route_removes_unreferenced_tc_document():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    lead_id = _first_lead_id(headers)

    upload = client.post(
        "/api/downloads/upload",
        headers=headers,
        files=[("files", ("escrow-summary.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF", "application/pdf"))],
        data={
            "related_entity_type": "lead",
            "related_entity_id": str(lead_id),
            "ingest_for_tc": "true",
        },
    )
    assert upload.status_code == 200
    item = upload.json()["items"][0]
    document_id = item["document_id"]
    assert document_id

    delete_response = client.delete(f"/api/downloads/{item['id']}", headers=headers)
    assert delete_response.status_code == 200

    with SessionLocal() as db:
        download = db.query(ManagedDownload).filter(ManagedDownload.id == item["id"]).first()
        document = db.query(Document).filter(Document.id == document_id).first()
        assert download is None
        assert document is None
