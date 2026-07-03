import atexit
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db import create_listing
from app.main import app
from app.api.routes import assistant as assistant_route
from app.models.assistant_attachment import AssistantAttachment
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_email_draft import AssistantEmailDraft
from app.models.assistant_preference import AssistantPreference
from app.models.assistant_session import AssistantSession
from app.models.lead import Lead
from app.models.lead_interaction import LeadInteraction
from app.models.listing import Listing
from app.models.assistant_message import AssistantMessage
from app.models.task import Task
from app.schemas.assistant import AssistantContext
from app.services import assistant as assistant_service
from app.services import assistant_llm
from app.services import assistant_tools
from app.services import intelligence_service
from app.core.database import SessionLocal
from app.services.california_real_estate_kb import build_grounded_ca_real_estate_answer, search_ca_real_estate_kb
from app.services.document_intelligence import analyze_document_text, build_document_intelligence_answer
from app.services.downloads import create_managed_download


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


client = TestClient(app)
client.__enter__()
atexit.register(lambda: client.__exit__(None, None, None))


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


_AUTH = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
client.headers.update(_auth_headers(_AUTH["access_token"]))


def _build_test_pdf(text: str | None) -> bytes:
    safe_text = (text or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content_stream = f"BT /F1 12 Tf 72 720 Td ({safe_text}) Tj ET" if safe_text else ""
    stream_bytes = content_stream.encode("utf-8")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream_bytes)).encode("utf-8") + b" >>\nstream\n" + stream_bytes + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("utf-8"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_start = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("utf-8"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("utf-8"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF".encode("utf-8")
    )
    return bytes(out)


def _create_test_listing() -> int:
    suffix = uuid4().hex[:8]
    with SessionLocal() as db:
        listing = create_listing(
            db,
            {
            "address": f"123 Test Listing {suffix} Way",
            "price": 1250000,
            "property_type": "Single-family home",
            "bedrooms": 3,
            "bathrooms": 2.5,
            "square_feet": 1800,
            "city": "Fremont",
            "neighborhood": "Mission",
            "status": "available",
            "image_url": "https://example.com/listing-test.jpg",
            "gallery_images": ["https://example.com/listing-test.jpg"],
            "description": "Well-presented listing for assistant coverage.",
            "features": ["Updated kitchen"],
            "upgrades": ["New flooring"],
            "neighborhood_highlights": ["Top-rated schools"],
            "hoa_information": "No HOA",
            },
        )
        return listing.id


def _create_direct_listing(
    *,
    address: str,
    team_id: int,
    city: str = "Fremont",
    neighborhood: str = "Mission",
    description: str = "Listing created for assistant search coverage.",
) -> int:
    with SessionLocal() as db:
        listing = create_listing(
            db,
            {
                "address": address,
                "price": 1250000,
                "property_type": "Single-family home",
                "bedrooms": 3,
                "bathrooms": 2.5,
                "square_feet": 1800,
                "city": city,
                "neighborhood": neighborhood,
                "status": "available",
                "image_url": "https://example.com/listing-test.jpg",
                "gallery_images": ["https://example.com/listing-test.jpg"],
                "description": description,
                "features": ["Updated kitchen"],
                "upgrades": ["New flooring"],
                "neighborhood_highlights": ["Top-rated schools"],
                "hoa_information": "No HOA",
                "team_id": team_id,
            },
        )
        return listing.id


def _create_test_lead(name: str, *, email: str | None = None) -> int:
    response = client.post(
        "/api/leads",
        json={
            "name": name,
            "lead_message": "Assistant deterministic CRM lookup test",
            "property_address": "",
            "agent_name": "Broker",
            "email": email,
            "stage": "new",
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()["id"]


def _create_direct_lead(name: str, *, team_id: int, email: str | None = None, status: str = "new") -> int:
    with SessionLocal() as db:
        lead = Lead(
            lead_name=name,
            lead_message="Assistant appointment coverage test",
            property_address="",
            agent_name="Broker",
            email=email,
            status=status,
            source="website",
            team_id=team_id,
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        return lead.id


def test_assistant_chat_with_listing_context():
    listing_id = _create_test_listing()

    response = client.post(
        "/api/assistant/chat",
        json={
            "message": "Write MLS listing copy for this property.",
            "context": {"route": "/workspace", "entity_type": "listing", "entity_id": listing_id},
            "history": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["reply"]
    assert payload["session_id"]
    assert payload["provider"]
    assert payload["model"]
    assert payload["context_summary"]
    assert "Listing:" in payload["context_summary"]
    assert isinstance(payload["suggested_prompts"], list)


def test_assistant_session_message_and_confirmation_flow():
    preferences_response = client.put(
        "/api/assistant/preferences",
        json={"assistant_auto_mode": "assist", "preferred_provider": "ollama"},
    )
    assert preferences_response.status_code == 200

    session_response = client.post(
        "/api/assistant/sessions",
        json={"title": "Task flow", "route": "/workspace"},
    )
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create a task to call John tomorrow at 10am",
            "context": {"route": "/workspace"},
        },
    )
    assert message_response.status_code == 200
    message_payload = message_response.json()
    assert message_payload["role"] == "assistant"
    assert message_payload["actions"]

    action = message_payload["actions"][0]
    assert action["status"] == "completed"
    assert action["requires_confirmation"] is False
    assert action["tool_name"] in {"createTask", "createReminder"}
    assert action["route"].startswith("/tasks")
    assert action["result_payload"]["execution"]["auto_executed"] is True
    assert action["result_payload"]["execution"]["auto_mode"] == "assist"

    messages_response = client.get(f"/api/assistant/sessions/{session_id}/messages")
    assert messages_response.status_code == 200
    messages = messages_response.json()
    assert len(messages) >= 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"


def test_assistant_manual_mode_keeps_task_creation_pending_confirmation():
    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "assistant_auto_mode": "manual",
        },
    )
    assert update_response.status_code == 200

    session_response = client.post(
        "/api/assistant/sessions",
        json={"title": "Manual task flow", "route": "/workspace"},
    )
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create a task to call John tomorrow at 10am",
            "context": {"route": "/workspace"},
        },
    )
    assert message_response.status_code == 200
    action = message_response.json()["actions"][0]
    assert action["tool_name"] in {"createTask", "createReminder"}
    assert action["status"] == "pending_confirmation"
    assert action["requires_confirmation"] is True
    assert action["result_payload"]["execution"]["risk"] == "low"
    assert action["result_payload"]["execution"]["auto_mode"] == "manual"
    assert action["result_payload"]["execution"]["auto_executed"] is False

    reset_response = client.put(
        "/api/assistant/preferences",
        json={
            "assistant_auto_mode": "assist",
        },
    )
    assert reset_response.status_code == 200


def test_assistant_stream_endpoint_returns_complete_event():
    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={"content": "Show my tasks for today", "context": {"route": "/workspace"}},
    )

    assert response.status_code == 200
    assert "event: start" in response.text
    assert "event: delta" in response.text
    assert "event: complete" in response.text


def test_assistant_stream_consultation_short_circuits_to_calendar_confirmation():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={
            "content": "Schedule a consultation with Jordan Avery Friday at 3pm",
            "context": {"route": "/command-center"},
        },
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    assert "createCalendarEvent" in response.text
    assert "pending_confirmation" in response.text
    assert "Buyer consultation with Jordan Avery" in response.text
    assert "Ziza is thinking..." not in response.text


def test_assistant_stream_cancel_endpoint_returns_ok(monkeypatch):
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    called: dict[str, object] = {}

    def fake_cancel_streaming_session_message(db, target_session_id: str, *, user_id=None, team_id=None):
        called["session_id"] = target_session_id
        called["user_id"] = user_id
        called["team_id"] = team_id
        return True

    monkeypatch.setattr(assistant_route, "cancel_streaming_session_message", fake_cancel_streaming_session_message)

    response = client.post(f"/api/assistant/sessions/{session_id}/messages/cancel")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "cancelled": True}
    assert called["session_id"] == session_id


def test_assistant_stream_create_email_phrase_short_circuits_to_pending_email_confirmation():
    session_response = client.post("/api/assistant/sessions", json={"route": "/dashboard"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={
            "content": "create a email for rzwan aziz saying: another test cmon!!",
            "context": {"route": "/dashboard"},
        },
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    assert "sendLeadMessage" in response.text
    assert "pending_confirmation" in response.text
    assert "I prepared that email." in response.text
    assert "Ziza is thinking..." not in response.text


def test_assistant_name_only_prompt_short_circuits_to_crm_lookup():
    suffix = uuid4().hex[:6]
    lead_name = f"Marin Buyer {suffix}"
    lead_id = _create_test_lead(lead_name, email=f"marin.{suffix}@example.com")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={"content": "Marin", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    payload = response.json()
    search_action = next(action for action in payload["actions"] if action["tool_name"] == "searchCRMIntelligence")
    assert search_action["status"] == "completed"
    assert payload["provider"] == "fallback"
    assert payload["model"] == "deterministic-fallback"
    assert 'CRM matches for "Marin"' in payload["content"]
    assert any(item["id"] == lead_id for item in search_action["result_payload"]["items"])


def test_assistant_stream_name_only_prompt_short_circuits_to_crm_lookup():
    suffix = uuid4().hex[:6]
    _create_test_lead(f"Marin Seller {suffix}", email=f"seller.{suffix}@example.com")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={"content": "Marin", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    assert "searchCRMIntelligence" in response.text
    assert 'CRM matches for \\"Marin\\"' in response.text
    assert "deterministic-fallback" in response.text
    assert "Ziza is thinking..." not in response.text


def test_assistant_new_leads_prompt_short_circuits_to_recent_leads_tool():
    suffix = uuid4().hex[:6]
    lead_id = _create_test_lead(f"Recent Lead {suffix}", email=f"recent.{suffix}@example.com")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={"content": "Any new leads?", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    payload = response.json()
    lead_actions = [action for action in payload["actions"] if action["tool_name"] == "listRecentLeads"]
    assert len(lead_actions) == 1
    search_action = lead_actions[0]
    assert search_action["status"] == "completed"
    assert payload["provider"] == "fallback"
    assert payload["model"] == "deterministic-fallback"
    assert "new leads" in payload["content"].lower()
    assert any(item["id"] == lead_id for item in search_action["result_payload"]["items"])


def test_assistant_answers_lead_status_question_from_crm():
    suffix = uuid4().hex[:6]
    lead_name = f"Status Lead {suffix}"
    lead_id = _create_direct_lead(lead_name, team_id=1, status="contacted")
    with SessionLocal() as db:
        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        assert lead is not None
        lead.heat_score = "warm"
        lead.ai_summary = "Status lead is focused on Fremont and wants a quick next step."
        lead.next_best_actions = [
            {
                "title": "Send pre-approval checklist",
                "reason": "Financing status is not confirmed.",
                "priority": "medium",
            }
        ]
        db.commit()

        plan = assistant_service._deterministic_plan(
            db,
            f"What's the status of {lead_name}?",
            {"route": "/command-center", "team_id": 1},
        )

    assert lead_name in plan["reply"]
    assert "contacted" in plan["reply"].lower()
    assert "warm" in plan["reply"].lower()
    assert "Send pre-approval checklist" in plan["reply"]
    assert plan["actions"][0]["tool_name"] == "searchCRMIntelligence"
    assert plan["actions"][0]["arguments"]["query"] == lead_name


def test_assistant_answers_lead_portfolio_status_question_from_crm():
    suffix = uuid4().hex[:6]
    hot_name = f"Portfolio Hot {suffix}"
    nurture_name = f"Portfolio Nurture {suffix}"
    hot_lead_id = _create_direct_lead(hot_name, team_id=1, status="contacted")
    nurture_lead_id = _create_direct_lead(nurture_name, team_id=1, status="nurturing")
    with SessionLocal() as db:
        hot_lead = db.query(Lead).filter(Lead.id == hot_lead_id).first()
        nurture_lead = db.query(Lead).filter(Lead.id == nurture_lead_id).first()
        assert hot_lead is not None
        assert nurture_lead is not None
        hot_lead.heat_score = "hot"
        hot_lead.next_best_actions = [{"title": "Call this afternoon", "priority": "high"}]
        nurture_lead.heat_score = "warm"
        db.commit()

        plan = assistant_service._deterministic_plan(
            db,
            "What's the status of my leads?",
            {"route": "/command-center", "team_id": 1},
        )

    assert "lead" in plan["reply"].lower()
    assert "contacted" in plan["reply"].lower()
    assert "nurturing" in plan["reply"].lower()
    assert hot_name in plan["reply"]
    assert "Call this afternoon" in plan["reply"]
    assert plan["actions"] == []


def test_assistant_answers_hot_leads_question_from_crm():
    suffix = uuid4().hex[:6]
    hot_name = f"Hot Buyer {suffix}"
    cold_name = f"Cold Buyer {suffix}"
    hot_lead_id = _create_direct_lead(hot_name, team_id=1, status="qualified")
    cold_lead_id = _create_direct_lead(cold_name, team_id=1, status="new")
    with SessionLocal() as db:
        hot_lead = db.query(Lead).filter(Lead.id == hot_lead_id).first()
        cold_lead = db.query(Lead).filter(Lead.id == cold_lead_id).first()
        assert hot_lead is not None
        assert cold_lead is not None
        hot_lead.heat_score = "hot"
        cold_lead.heat_score = "cold"
        db.commit()

        plan = assistant_service._deterministic_plan(
            db,
            "Who are my hot leads?",
            {"route": "/command-center", "team_id": 1},
        )

    assert hot_name in plan["reply"]
    assert cold_name not in plan["reply"]
    assert "hot" in plan["reply"].lower()
    assert plan["actions"] == []


def test_assistant_answers_follow_up_leads_question_from_crm():
    suffix = uuid4().hex[:6]
    due_name = f"Due Followup {suffix}"
    idle_name = f"Idle Followup {suffix}"
    due_lead_id = _create_direct_lead(due_name, team_id=1, status="contacted")
    idle_lead_id = _create_direct_lead(idle_name, team_id=1, status="new")
    with SessionLocal() as db:
        due_lead = db.query(Lead).filter(Lead.id == due_lead_id).first()
        idle_lead = db.query(Lead).filter(Lead.id == idle_lead_id).first()
        assert due_lead is not None
        assert idle_lead is not None
        due_lead.heat_score = "warm"
        due_lead.next_follow_up_at = datetime.now(timezone.utc) - timedelta(hours=2)
        due_lead.next_best_actions = [{"title": "Confirm showing window", "priority": "medium"}]
        idle_lead.heat_score = "cold"
        db.commit()

        plan = assistant_service._deterministic_plan(
            db,
            "Which leads need follow up?",
            {"route": "/command-center", "team_id": 1},
        )

    assert due_name in plan["reply"]
    assert idle_name not in plan["reply"]
    assert "Confirm showing window" in plan["reply"]
    assert "follow" in plan["reply"].lower()
    assert plan["actions"] == []


def test_assistant_stream_new_leads_prompt_short_circuits_to_recent_leads_tool():
    suffix = uuid4().hex[:6]
    _create_test_lead(f"Stream Recent Lead {suffix}", email=f"stream.recent.{suffix}@example.com")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={"content": "Any new leads?", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    assert "listRecentLeads" in response.text
    assert "deterministic-fallback" in response.text
    assert "Ziza is thinking..." not in response.text


def test_assistant_agenda_prompt_short_circuits_to_combined_daily_ops():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={"content": "What's on my agenda for today?", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    payload = response.json()
    tool_names = [action["tool_name"] for action in payload["actions"]]
    assert tool_names.count("searchCalendarEvents") == 1
    assert tool_names.count("listTasks") == 1
    assert payload["provider"] == "fallback"
    assert payload["model"] == "deterministic-fallback"
    assert "agenda" in payload["content"].lower()


def test_assistant_stream_agenda_prompt_short_circuits_to_combined_daily_ops():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={"content": "What's on my agenda for today?", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    assert "searchCalendarEvents" in response.text
    assert "listTasks" in response.text
    assert "deterministic-fallback" in response.text
    assert "Ziza is thinking..." not in response.text


def test_assistant_page_review_prompt_returns_structured_page_review_card():
    listing_id = _create_test_listing()
    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "what's on this page",
            "context": {
                "route": "/workspace",
                "entity_type": "listing",
                "entity_id": listing_id,
                "page_context": {
                    "page_key": "workspace",
                    "page_title": "Workspace",
                    "page_summary": "Workspace is focused on 555 Studio Lane with the listing studio open.",
                    "selected_entities": [
                        {"type": "listing", "id": listing_id, "label": "555 Studio Lane", "route": f"/listings/{listing_id}"}
                    ],
                    "panels": [
                        {"id": "listing-context", "title": "Listing context", "summary": "555 Studio Lane · Fremont"},
                        {"id": "draft-workspace", "title": "Draft workspace", "summary": "Draft copy is ready for review."},
                    ],
                    "visible_actions": ["Generate Draft", "Save to Inventory", "Ask Assistant"],
                    "visible_text": ["555 Studio Lane", "Reusable listing assets", "Good studio listing."],
                    "route_hints": ["workspace", "listing studio"],
                },
            },
        },
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    assert "reviewed the current screen" in payload["content"].lower()
    action = next(item for item in payload["actions"] if item["tool_name"] == "reviewCurrentPage")
    assert action["status"] == "completed"
    assert action["result_payload"]["type"] == "page_review"
    assert action["result_payload"]["page"]["title"] == "Workspace"
    assert action["result_payload"]["page"]["focus"] == "555 Studio Lane"
    assert "555 studio lane" in action["result_payload"]["assistant_answer"].lower()
    assert "What matters:" in action["result_payload"]["assistant_answer"]
    assert "Next steps:" in action["result_payload"]["assistant_answer"]
    assert action["result_payload"]["recommended_next_steps"]
    assert any(prompt["prompt"] == "Prepare listing copy from what is on this page." for prompt in action["result_payload"]["suggested_prompts"])


def test_assistant_page_review_prompt_routes_what_matters_most_on_this_page():
    listing_id = _create_test_listing()
    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    page_context = {
        "page_key": "workspace",
        "page_title": "Workspace",
        "page_summary": "Workspace is focused on 555 Studio Lane with the listing studio open.",
        "selected_entities": [
            {"type": "listing", "id": listing_id, "label": "555 Studio Lane", "route": f"/listings/{listing_id}"}
        ],
        "panels": [
            {"id": "listing-context", "title": "Listing context", "summary": "555 Studio Lane · Fremont"},
            {"id": "draft-workspace", "title": "Draft workspace", "summary": "Draft copy is ready for review."},
        ],
        "visible_actions": ["Generate Draft", "Save to Inventory", "Ask Assistant"],
        "visible_text": ["555 Studio Lane", "Reusable listing assets", "Good studio listing."],
        "route_hints": ["workspace", "listing studio"],
    }

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "What matters most on this page?",
            "context": {
                "route": "/workspace",
                "entity_type": "listing",
                "entity_id": listing_id,
                "page_context": page_context,
            },
        },
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    assert "reviewed the current screen" in payload["content"].lower()
    action = next(item for item in payload["actions"] if item["tool_name"] == "reviewCurrentPage")
    assert action["status"] == "completed"
    assert action["result_payload"]["type"] == "page_review"
    assert action["result_payload"]["page"]["title"] == "Workspace"
    assert "555 studio lane" in action["result_payload"]["assistant_answer"].lower()


def test_assistant_stream_page_review_routes_what_matters_most_on_this_page():
    listing_id = _create_test_listing()
    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={
            "content": "What matters most on this page?",
            "context": {
                "route": "/workspace",
                "entity_type": "listing",
                "entity_id": listing_id,
                "page_context": {
                    "page_key": "workspace",
                    "page_title": "Workspace",
                    "page_summary": "Workspace is focused on 555 Studio Lane with the listing studio open.",
                    "selected_entities": [
                        {"type": "listing", "id": listing_id, "label": "555 Studio Lane", "route": f"/listings/{listing_id}"}
                    ],
                    "panels": [
                        {"id": "listing-context", "title": "Listing context", "summary": "555 Studio Lane · Fremont"},
                    ],
                    "visible_actions": ["Generate Draft", "Save to Inventory", "Ask Assistant"],
                    "visible_text": ["555 Studio Lane", "Reusable listing assets"],
                    "route_hints": ["workspace", "listing studio"],
                },
            },
        },
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    assert "reviewCurrentPage" in response.text
    assert '"type":"page_review"' in response.text.replace(" ", "")
    assert "I can help with tasks, reminders" not in response.text


def test_assistant_llm_prompt_includes_operator_policy_and_disclaimer_rules():
    preference = AssistantPreference(
        assistant_name="Ziza",
        tone_style="confident",
        confirm_high_risk_actions=True,
        assistant_auto_mode="assist",
    )

    system_prompt, user_prompt = assistant_service._llm_prompt(
        preference,
        "Workspace is focused on 555 Studio Lane.",
        [],
        "Handle this lead",
    )

    assert "AI Operator" in system_prompt
    assert "Treat every user input as a goal" in system_prompt
    assert "Never fabricate missing data." in system_prompt
    assert "Never claim you cannot read PDFs" in system_prompt
    assert "This is informational, not legal advice." in system_prompt
    assert "Today's explicit date is" in system_prompt
    assert "Handle this lead" in user_prompt


def test_document_intelligence_answer_uses_operator_sections_and_exact_disclaimer():
    result = analyze_document_text(
        document_id="doc-1",
        filename="dummy-disclosure-package.pdf",
        raw_text="Transfer Disclosure Statement Seller Property Questionnaire Natural Hazard Disclosure Agency Relationship Disclosure",
    )

    answer = build_document_intelligence_answer(result, query="Review this document", tasks_staged=True)

    assert "What matters:" in answer
    assert "Next steps:" in answer
    assert "This is informational, not legal advice." in answer
    assert "cannot read pdfs" not in answer.lower()


def test_california_kb_grounded_answer_includes_exact_disclaimer():
    matches = search_ca_real_estate_kb("What is dual agency in California?", top_k=3)

    answer = build_grounded_ca_real_estate_answer("What is dual agency in California?", matches)

    assert "What matters:" in answer
    assert "This is informational, not legal advice." in answer


def test_assistant_preferences_and_provider_status():
    preferences_response = client.get("/api/assistant/preferences")
    assert preferences_response.status_code == 200
    preferences = preferences_response.json()
    assert preferences["assistant_name"]
    assert preferences["tone_style"]
    assert preferences["assistant_auto_mode"] in {"manual", "assist", "auto"}

    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "preferred_provider": "ollama",
            "assistant_name": "Harbor",
            "tone_style": "Concise and executive",
            "confirm_high_risk_actions": True,
            "assistant_auto_mode": "auto",
        },
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["preferred_provider"] == "ollama"
    assert updated["assistant_name"] == "Harbor"
    assert updated["assistant_auto_mode"] == "auto"

    reset_response = client.put(
        "/api/assistant/preferences",
        json={
            "assistant_auto_mode": "assist",
        },
    )
    assert reset_response.status_code == 200

    status_response = client.get("/api/assistant/providers/status")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["selected_provider"] == "ollama"
    assert status_payload["selected_model"]
    assert isinstance(status_payload["providers"], list)


def test_assistant_provider_models_lists_installed_ollama_models(monkeypatch):
    def fake_get(url, timeout):
        assert url.endswith("/api/tags")

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "models": [
                        {"name": "glm-4.7-flash:latest"},
                        {"name": "gemma4:31b-xl-q8_0"},
                        {"name": "qwen3:14b"},
                    ]
                }

        return FakeResponse()

    monkeypatch.setattr(assistant_llm.httpx, "get", fake_get)

    response = client.get("/api/assistant/providers/models")

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "ollama"
    assert payload["models"] == ["glm-4.7-flash:latest", "gemma4:31b-xl-q8_0", "qwen3:14b"]


def test_assistant_nvidia_provider_preferences_status_and_models(monkeypatch):
    nvidia_model = "stepfun-ai/step-3.5-flash"
    monkeypatch.setattr(assistant_llm.settings, "ai_provider", "nvidia")
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_api_key", "test-key")
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_base_url", "https://integrate.api.nvidia.com/v1")
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_model", nvidia_model)
    monkeypatch.setattr(assistant_llm, "ollama_health_check", lambda: True)

    try:
        update_response = client.put(
            "/api/assistant/preferences",
            json={
                "preferred_provider": "nvidia",
                "preferred_model": nvidia_model,
                "assistant_name": "Harbor",
                "tone_style": "Concise and executive",
                "confirm_high_risk_actions": True,
            },
        )

        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["preferred_provider"] == "nvidia"
        assert updated["preferred_model"] == nvidia_model

        status_response = client.get("/api/assistant/providers/status")
        assert status_response.status_code == 200
        status_payload = status_response.json()
        assert status_payload["selected_provider"] == "nvidia"
        assert status_payload["selected_model"] == nvidia_model
        assert any(
            item["id"] == "nvidia" and item["label"] == "NVIDIA NIM" and item["model"] == nvidia_model
            for item in status_payload["providers"]
        )

        models_response = client.get("/api/assistant/providers/models?provider=nvidia")
        assert models_response.status_code == 200
        assert models_response.json() == {"provider": "nvidia", "models": [nvidia_model]}
    finally:
        client.put(
            "/api/assistant/preferences",
            json={
                "preferred_provider": "ollama",
                "preferred_model": "glm-4.7-flash:latest",
                "assistant_name": "Harbor",
                "tone_style": "Concise and executive",
                "confirm_high_risk_actions": True,
            },
        )


def test_assistant_preferences_persist_selected_ollama_model():
    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "preferred_provider": "ollama",
            "preferred_model": "gemma4:31b-xl-q8_0",
            "assistant_name": "Harbor",
            "tone_style": "Concise and executive",
            "confirm_high_risk_actions": True,
        },
    )

    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["preferred_provider"] == "ollama"
    assert updated["preferred_model"] == "gemma4:31b-xl-q8_0"

    preferences_response = client.get("/api/assistant/preferences")
    assert preferences_response.status_code == 200
    assert preferences_response.json()["preferred_model"] == "gemma4:31b-xl-q8_0"

    status_response = client.get("/api/assistant/providers/status")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["selected_model"] == "gemma4:31b-xl-q8_0"
    assert any(
        item["id"] == "ollama" and item["model"] == "gemma4:31b-xl-q8_0"
        for item in status_payload["providers"]
    )


def test_assistant_provider_status_normalizes_legacy_provider_to_ollama(monkeypatch):
    monkeypatch.setattr(assistant_llm.settings, "ai_provider", "ollama")
    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "preferred_provider": "legacy-remote",
            "preferred_model": "legacy-remote-model",
            "assistant_name": "Harbor",
            "tone_style": "Concise and executive",
            "confirm_high_risk_actions": True,
        },
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["preferred_provider"] == "ollama"
    assert updated["preferred_model"] == "glm-4.7-flash:latest"

    status_response = client.get("/api/assistant/providers/status")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    provider_ids = {item["id"] for item in status_payload["providers"]}
    assert "legacy-remote" not in provider_ids
    assert status_payload["selected_provider"] == "ollama"
    assert status_payload["selected_model"] == "glm-4.7-flash:latest"


def test_assistant_provider_status_retires_previous_default_model():
    update_response = client.put(
        "/api/assistant/preferences",
        json={
            "preferred_provider": "ollama",
            "preferred_model": "qwen3.6:27b-q4_K_M",
            "preferred_ollama_model": "qwen3.6:27b-q4_K_M",
            "assistant_name": "Harbor",
            "tone_style": "Concise and executive",
            "confirm_high_risk_actions": True,
        },
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["preferred_provider"] == "ollama"
    assert updated["preferred_model"] == "glm-4.7-flash:latest"
    assert updated["preferred_ollama_model"] == "glm-4.7-flash:latest"

    status_response = client.get("/api/assistant/providers/status")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["selected_model"] == "glm-4.7-flash:latest"
    assert any(
        item["id"] == "ollama" and item["model"] == "glm-4.7-flash:latest"
        for item in status_payload["providers"]
    )


def test_assistant_stream_endpoint_uses_provider_stream(monkeypatch):
    monkeypatch.setattr(assistant_llm.settings, "ai_provider", "ollama")

    async def fake_stream_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str, should_cancel=None):
        assert provider == "ollama"
        assert model == "glm-4.7-flash:latest"
        yield '{"reply":"Hello '
        yield 'from local AI","suggested_prompts":["Next"],"actions":[]}'

    monkeypatch.setattr(assistant_service, "stream_json_response", fake_stream_json_response)

    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={
            "content": "Write a friendly one-sentence reply for an open house lead.",
            "context": {"route": "/workspace"},
            "selected_provider": "legacy-remote",
            "selected_model": "legacy-remote-model",
        },
    )

    assert response.status_code == 200
    assert "event: delta" in response.text
    assert "Hello from local AI" in response.text
    assert '"provider": "ollama"' in response.text


def test_assistant_stream_route_recovers_when_stream_aborts(monkeypatch):
    async def broken_stream_session_message(*args, **kwargs):
        yield {"event": "start", "payload": {"session_id": "broken"}}
        yield {"event": "delta", "payload": {"content": "partial"}}
        raise RuntimeError("simulated stream failure")

    monkeypatch.setattr(assistant_route, "stream_session_message", broken_stream_session_message)

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages/stream",
        json={"content": "Marin", "context": {"route": "/command-center"}},
    )

    assert response.status_code == 200
    assert "event: start" in response.text
    assert "event: delta" in response.text
    assert "event: complete" in response.text
    assert "temporary stream error" in response.text.lower()


def test_assistant_finance_calculator_action():
    session_response = client.post("/api/assistant/sessions", json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Calculate a mortgage payment for $825000 with 10% down at 6.625%",
            "context": {"route": "/finance"},
        },
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    assert payload["actions"]
    action = payload["actions"][0]
    assert action["tool_name"] == "calculateMortgageScenario"
    assert action["status"] == "completed"
    assert action["route"] == "/finance"
    assert action["result_payload"]["loan_amount"] > 0
    assert action["result_payload"]["total_monthly_payment"] > 0


def test_assistant_searches_connected_inbox_for_sender(monkeypatch):
    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "Do I have any emails from Unbreen Farooqui?",
        {"route": "/command-center"},
    )
    assert "connected inbox" in plan["reply"].lower()
    assert plan["actions"][0]["tool_name"] == "searchInboxMessages"
    assert plan["actions"][0]["arguments"]["query"] == "Unbreen Farooqui"

    monkeypatch.setattr(
        assistant_tools,
        "fetch_messages",
        lambda db, provider=None, limit=12, user_id=None, search_query=None: {
            "provider": "gmail",
            "account_email": "ziza.mailer@gmail.com",
            "messages": [
                {
                    "id": "msg-1",
                    "thread_id": "thr-1",
                    "from": "Unbreen Farooqui <unbreen@gmail.com>",
                    "subject": "Re: ziza-dev - email tester",
                    "preview": "I love my hubby very much too Thank you, and have a great day.",
                    "received_at": "Mon, 30 Mar 2026 12:10:25 PM",
                    "web_link": "https://mail.google.com/mail/u/0/#inbox/msg-1",
                }
            ],
            "search_query": search_query,
        },
    )

    result = assistant_tools.execute_tool(
        SessionLocal(),
        "searchInboxMessages",
        {"query": "Unbreen Farooqui", "limit": 5},
        {"route": "/command-center", "user_id": 42, "team_id": 1, "assistant_auto_mode": "assist"},
    )

    assert result.route == "/mail"
    assert result.status == "completed"
    assert result.result_payload["items"][0]["from"] == "Unbreen Farooqui <unbreen@gmail.com>"


def test_assistant_searches_connected_inbox_for_sender_with_inbox_phrase():
    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "Is there an email from Unbreen Farooqui in my inbox?",
        {"route": "/command-center"},
    )
    assert "connected inbox" in plan["reply"].lower()
    assert plan["actions"][0]["tool_name"] == "searchInboxMessages"
    assert plan["actions"][0]["arguments"]["query"] == "Unbreen Farooqui"


def test_assistant_searches_connected_calendar_for_day_question():
    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "What meetings are scheduled Friday?",
        {"route": "/command-center"},
    )
    assert "connected calendar" in plan["reply"].lower()
    assert plan["actions"][0]["tool_name"] == "searchCalendarEvents"
    assert plan["actions"][0]["arguments"]["start_at"]
    assert plan["actions"][0]["arguments"]["end_at"]


def test_assistant_searches_connected_calendar_for_person_question(monkeypatch):
    monkeypatch.setattr(
        assistant_tools,
        "fetch_calendar_events",
        lambda db, provider=None, limit=10, user_id=None, team_id=None, start_at=None, end_at=None, search_query=None: {
            "provider": "gmail",
            "account_email": "ziza.mailer@gmail.com",
            "events": [
                {
                    "id": "evt-1",
                    "title": "Buyer consultation",
                    "starts_at": "2026-04-03T18:00:00+00:00",
                    "ends_at": "2026-04-03T18:30:00+00:00",
                    "location": "Google Meet",
                    "who": "Unbreen Farooqui",
                    "web_link": "https://calendar.google.com/calendar/event?eid=evt-1",
                }
            ],
        },
    )

    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "Who am I meeting with on Friday?",
        {"route": "/command-center"},
    )
    assert plan["actions"][0]["tool_name"] == "searchCalendarEvents"
    assert plan["actions"][0]["arguments"]["start_at"]
    assert plan["actions"][0]["arguments"]["end_at"]

    result = assistant_tools.execute_tool(
        SessionLocal(),
        "searchCalendarEvents",
        {"query": "Unbreen Farooqui", "limit": 5},
        {"route": "/command-center", "user_id": 42, "team_id": 1, "assistant_auto_mode": "assist"},
    )
    assert result.route == "/calendar"
    assert result.status == "completed"
    assert result.result_payload["items"][0]["who"] == "Unbreen Farooqui"


def test_assistant_creates_calendar_event_from_natural_language_request():
    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "Create a calendar event for tomorrow a meeting with Jordan Avery at 2pm",
        {"route": "/command-center"},
    )
    assert "prepared meeting with rzwan aziz" in plan["reply"].lower()
    assert plan["actions"][0]["tool_name"] == "createCalendarEvent"
    assert plan["actions"][0]["arguments"]["title"] == "Meeting with Jordan Avery"
    assert plan["actions"][0]["arguments"]["lead_reference"] == "Jordan Avery"
    assert "T14:00:00" in plan["actions"][0]["arguments"]["starts_at"]
    assert plan["actions"][0]["arguments"]["starts_at"].endswith("-07:00")


def test_assistant_creates_calendar_event_with_duration_and_location():
    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "Create a calendar event for tomorrow a meeting with Jordan Avery at the office at 2pm for 30 minutes",
        {"route": "/command-center"},
    )
    assert plan["actions"][0]["tool_name"] == "createCalendarEvent"
    assert plan["actions"][0]["arguments"]["title"] == "Meeting with Jordan Avery"
    assert plan["actions"][0]["arguments"]["location"] == "the office"
    assert "T14:30:00" in plan["actions"][0]["arguments"]["ends_at"]


def test_assistant_creates_consultation_event_from_natural_language_request():
    plan = assistant_service._deterministic_plan(
        SessionLocal(),
        "Schedule a consultation with Jordan Avery Friday at 3pm",
        {"route": "/command-center"},
    )
    assert "prepared buyer consultation with rzwan aziz" in plan["reply"].lower()
    assert plan["actions"][0]["tool_name"] == "createCalendarEvent"
    assert plan["actions"][0]["arguments"]["title"] == "Buyer consultation with Jordan Avery"
    assert plan["actions"][0]["arguments"]["lead_reference"] == "Jordan Avery"
    assert "T15:00:00" in plan["actions"][0]["arguments"]["starts_at"]


def test_assistant_creates_proposal_spreadsheet_and_draft():
    session_response = client.post("/api/assistant/sessions", json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create a proposal spreadsheet for client@example.com for $825000 with 10% down at 6.625%",
            "context": {"route": "/finance"},
        },
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    action = payload["actions"][0]
    assert action["tool_name"] == "createProposalSpreadsheet"
    assert action["status"] == "completed"
    assert action["route"].startswith("/mail?draft=")
    assert action["result_payload"]["download_url"].startswith("/api/integrations/mail/proposals/")
    assert action["result_payload"]["variant"] == "buyer"


def test_assistant_opens_workspace_with_listing_studio_workflow(monkeypatch):
    listing_id = _create_test_listing()
    monkeypatch.setattr(
        assistant_service,
        "_plan_assistant_turn",
        lambda *args, **kwargs: (
            "fallback",
            "deterministic-fallback",
            {
                "reply": "Opening the Zillow Creator draft now.",
                "actions": [
                    {
                        "tool_name": "navigateToRoute",
                        "arguments": {
                            "route": f"/listings/{listing_id}",
                            "label": f"Zillow Creator - {listing_id}",
                            "workflow": {"type": "zillow_creator", "listing_id": listing_id},
                        },
                    }
                ],
                "suggested_prompts": [],
            },
        ),
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/workspace"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Open the Zillow Creator for this listing and prefill the draft",
            "context": {"route": "/workspace", "entity_type": "listing", "entity_id": listing_id},
        },
    )

    assert message_response.status_code == 200
    action = message_response.json()["actions"][0]
    assert action["tool_name"] == "navigateToRoute"
    assert isinstance(action["route"], str) and action["route"].startswith("/")
    assert action["result_payload"]["route"] == action["route"]


def test_assistant_send_proposal_requires_confirmation(monkeypatch):
    monkeypatch.setattr(
        assistant_tools,
        "send_email_draft",
        lambda db, draft_id, provider=None, user_id=None: {
            "draft": {"id": draft_id, "status": "sent"},
            "provider": "gmail",
            "account_email": "agent@example.com",
            "external_id": "proposal-1",
            "web_link": "https://mail.google.com",
        },
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Send a refinance proposal email to client@example.com for $825000 at 6.1% with 20% down",
            "context": {"route": "/finance"},
        },
    )

    assert message_response.status_code == 200
    action = message_response.json()["actions"][0]
    assert action["tool_name"] == "sendProposalEmail"
    assert action["status"] == "pending_confirmation"
    assert action["requires_confirmation"] is True

    confirm_response = client.post(f"/api/assistant/sessions/{session_id}/actions/{action['id']}/confirm")
    assert confirm_response.status_code == 200
    confirmed = confirm_response.json()
    assert confirmed["status"] == "completed"
    assert confirmed["result_payload"]["variant"] == "refinance"


def test_assistant_attachment_upload_and_message_linking():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("listing-packet.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "image/png")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]
    assert attachment["kind"] == "image"
    assert f"/api/assistant/sessions/{session_id}/attachments/{attachment['id']}/file" in attachment["url"]

    attachment_path = attachment["url"].replace("http://testserver", "")
    file_response = client.get(attachment_path)
    assert file_response.status_code == 200
    assert file_response.content.startswith(b"\x89PNG")

    blocked_file_response = client.get(attachment_path, headers={"Authorization": ""})
    assert blocked_file_response.status_code == 401

    public_static_response = client.get(f"/uploads/assistant/{attachment['stored_filename']}")
    assert public_static_response.status_code == 404

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Review this attachment and summarize it.",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert payload["role"] == "assistant"

    messages_response = client.get(f"/api/assistant/sessions/{session_id}/messages")
    assert messages_response.status_code == 200
    messages = messages_response.json()
    assert messages[0]["role"] == "user"
    assert len(messages[0]["attachments"]) == 1
    assert messages[0]["attachments"][0]["id"] == attachment["id"]


def test_assistant_session_rename_and_delete():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center", "title": "Original"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    update_response = client.put(f"/api/assistant/sessions/{session_id}", json={"title": "Renamed thread"})
    assert update_response.status_code == 200
    assert update_response.json()["title"] == "Renamed thread"

    delete_response = client.delete(f"/api/assistant/sessions/{session_id}")
    assert delete_response.status_code == 200
    assert delete_response.json()["ok"] is True

    missing_response = client.get(f"/api/assistant/sessions/{session_id}")
    assert missing_response.status_code == 404


def test_assistant_auto_reads_uploaded_pdf_and_calls_document_tool():
    pdf_bytes = _build_test_pdf("Purchase contract for 123 Main St. Close date is 2026-04-15.")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("contract.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]
    assert attachment["kind"] == "pdf"

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Summarize this PDF",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert "cannot read pdf" not in payload["content"].lower()
    assert "cannot extract content from pdf attachments" not in payload["content"].lower()

    doc_actions = [a for a in payload["actions"] if a["tool_name"] == "analyzeDocumentIntelligence"]
    assert doc_actions
    action = doc_actions[0]
    assert action["status"] == "completed"
    assert action["result_payload"]["document_type"] in {"purchase_agreement", "unknown"}
    assert action["result_payload"]["summary"]
    assert action["result_payload"]["document_id"]


def test_assistant_pdf_upload_truncates_display_caption_and_keeps_analysis_working():
    long_pdf_text = " ".join(
        [
            "Residential Purchase Agreement closing date 2026-04-15 inspection contingency 2026-04-08 loan contingency 2026-04-10."
            for _ in range(8)
        ]
    )
    pdf_bytes = _build_test_pdf(long_pdf_text)

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("long-contract.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]
    assert attachment["kind"] == "pdf"
    assert attachment["caption"]
    assert len(attachment["caption"]) <= 255

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "What deadlines matter in this document?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    analysis = next(action for action in payload["actions"] if action["tool_name"] == "analyzeDocumentIntelligence")
    assert analysis["status"] == "completed"
    assert analysis["result_payload"]["document_id"]
    assert analysis["result_payload"]["deadlines"]


def test_assistant_attachment_upload_returns_structured_backend_error(monkeypatch):
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    async def _boom(*args, **kwargs):
        raise SQLAlchemyError("boom")

    monkeypatch.setattr(assistant_route, "create_attachment", _boom)

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("contract.pdf", _build_test_pdf("hello"), "application/pdf")},
    )
    assert upload_response.status_code == 500
    assert upload_response.json() == {
        "detail": {
            "code": "assistant_attachment_upload_failed",
            "message": "We couldn't upload this file for analysis. Please retry.",
        }
    }


def test_assistant_pdf_scanned_fallback_message():
    pdf_bytes = _build_test_pdf(None)

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("scanned.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Please summarize this document",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    doc_actions = [a for a in payload["actions"] if a["tool_name"] == "analyzeDocumentIntelligence"]
    assert doc_actions
    action = doc_actions[0]
    assert action["status"] == "completed"
    assert "scanned or empty" in action["description"].lower()
    assert action["result_payload"]["ocr_required"] is True


def test_assistant_uses_type_aware_document_analysis_for_summary():
    pdf_bytes = _build_test_pdf(
        "Loan Estimate Loan Terms Loan Amount $821,000 Interest Rate 6.5% Annual Percentage Rate APR 6.73% Cash to Close $118,400 Closing Costs $12,800"
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("loan_estimate.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "What kind of document is this and what fees stand out?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    analysis_actions = [a for a in payload["actions"] if a["tool_name"] == "analyzeDocumentIntelligence"]
    assert analysis_actions
    analysis = analysis_actions[0]
    assert analysis["status"] == "completed"
    assert analysis["result_payload"]["document_type"] == "loan_estimate"
    assert analysis["result_payload"]["document_type_label"] == "Loan Estimate"
    assert analysis["result_payload"]["key_highlights"]


def test_assistant_document_analysis_can_stage_tasks():
    pdf_bytes = _build_test_pdf(
        "Residential Purchase Agreement close of escrow 2026-04-30 inspection contingency 2026-04-12 initial deposit $25,000 purchase price $925,000 Buyer Jane Buyer Seller Sam Seller"
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("purchase_agreement.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create tasks from this document",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert any(action["tool_name"] == "analyzeDocumentIntelligence" for action in payload["actions"])
    task_actions = [action for action in payload["actions"] if action["tool_name"] == "createTask"]
    assert task_actions
    assert all(action["status"] == "completed" for action in task_actions)
    assert all(action["result_payload"]["execution"]["auto_executed"] is True for action in task_actions)


def test_assistant_compares_uploaded_document_against_ca_kb():
    pdf_bytes = _build_test_pdf(
        "Disclosure package includes Transfer Disclosure Statement, Seller Property Questionnaire, and agency relationship disclosure. "
        "Buyer received material facts discussion. No natural hazard disclosure is referenced in this excerpt."
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("disclosures.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Does this disclosure package cover what California usually requires?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    compare_actions = [a for a in payload["actions"] if a["tool_name"] == "compareDocumentToKnowledgeBase"]
    assert compare_actions
    comparison = compare_actions[0]["result_payload"]
    assert comparison["type"] == "document_kb_comparison"
    assert "informational, not legal advice" in payload["content"].lower()
    coverage = {item["concept"]: item for item in comparison["coverage"]}
    assert coverage["Transfer Disclosure Statement"]["status"] == "found"
    assert coverage["Seller Property Questionnaire"]["status"] in {"found", "likely_found"}
    assert any(item["tool_name"] == "getDocumentContent" for item in payload["actions"])


def test_assistant_document_comparison_can_stage_review_tasks():
    pdf_bytes = _build_test_pdf(
        "Transfer Disclosure Statement. No natural hazard disclosure. No seller property questionnaire. Agency relationship disclosure."
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("packet.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Compare this PDF to California disclosure concepts and create tasks for anything important that seems missing or unclear",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert any(action["tool_name"] == "compareDocumentToKnowledgeBase" for action in payload["actions"])
    task_actions = [action for action in payload["actions"] if action["tool_name"] == "createTask"]
    assert task_actions
    assert all(action["status"] == "completed" for action in task_actions)
    assert all(action["result_payload"]["execution"]["auto_executed"] is True for action in task_actions)


def test_assistant_document_requests_require_disambiguation_with_multiple_pdfs():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    first_upload = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("purchase_agreement.pdf", _build_test_pdf("Purchase Agreement close of escrow 2026-04-30"), "application/pdf")},
    )
    second_upload = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("disclosures.pdf", _build_test_pdf("Disclosure Package Transfer Disclosure Statement"), "application/pdf")},
    )
    assert first_upload.status_code == 200
    assert second_upload.status_code == 200

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={"content": "Summarize this document", "context": {"route": "/command-center"}},
    )

    assert message_response.status_code == 200
    payload = message_response.json()
    assert "multiple pdfs" in payload["content"].lower()
    assert not any(action["tool_name"] == "analyzeDocumentIntelligence" for action in payload["actions"])


def test_assistant_document_task_failures_are_visible_and_do_not_poison_later_turns(monkeypatch):
    pdf_bytes = _build_test_pdf("Residential Purchase Agreement close of escrow 2026-04-30")

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("purchase_agreement.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    original_analyze = assistant_service.analyze_document_intelligence

    def _broken_analysis(*args, **kwargs):
        result = original_analyze(*args, **kwargs)
        broken_actions = list(result.recommended_actions)
        broken_actions[0] = {
            "tool_name": "createTask",
            "arguments": {
                **broken_actions[0]["arguments"],
                "source_document_id": result.document_id,
                "due_date": "2026-99-40",
            },
        }
        return result.__class__(**{**result.__dict__, "recommended_actions": tuple(broken_actions)})

    monkeypatch.setattr(assistant_service, "analyze_document_intelligence", _broken_analysis)

    failed_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create tasks from this document",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )

    assert failed_response.status_code == 200
    failed_payload = failed_response.json()
    failed_actions = [action for action in failed_payload["actions"] if action["tool_name"] == "createTask"]
    assert any(action["status"] == "failed" for action in failed_actions)
    assert "did not complete cleanly" in failed_payload["content"].lower()

    follow_up = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={"content": "Show my tasks for today", "context": {"route": "/command-center"}},
    )

    assert follow_up.status_code == 200
    assert any(action["tool_name"] == "listTasks" for action in follow_up.json()["actions"])


def test_assistant_repeated_document_task_requests_prevent_duplicates():
    pdf_bytes = _build_test_pdf(
        "Residential Purchase Agreement close of escrow 2026-04-30 inspection contingency 2026-04-12 initial deposit $25,000 purchase price $925,000"
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("purchase_agreement.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    first = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Create tasks from this document",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={"content": "Create tasks from this document", "context": {"route": "/command-center"}},
    )
    assert second.status_code == 200
    second_payload = second.json()

    duplicate_prevented = [
        action for action in second_payload["actions"]
        if action["tool_name"] == "createTask" and action["result_payload"].get("duplicate_prevented") is True
    ]
    assert duplicate_prevented

    with SessionLocal() as db:
        tasks = db.query(Task).filter(Task.origin_type == "document_finding").all()
        origin_ids = [task.origin_id for task in tasks]
    assert len(origin_ids) == len(set(origin_ids))


def test_background_document_sync_failure_is_visible(monkeypatch):
    lead_id = _create_test_lead(f"Document Sync {uuid4().hex[:6]}", email=f"sync.{uuid4().hex[:8]}@example.com")
    session_response = client.post(
        "/api/assistant/sessions",
        json={"route": f"/leads/{lead_id}", "entity_context": {"entity_type": "lead", "entity_id": lead_id}},
    )
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("notes.pdf", _build_test_pdf("General real estate notes"), "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    monkeypatch.setattr(assistant_service, "sync_document_intelligence", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("sync exploded")))

    response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Review this attachment and summarize it.",
            "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            "attachment_ids": [attachment["id"]],
        },
    )

    assert response.status_code == 200
    assert "background document sync failed" in response.json()["content"].lower()


def test_sync_document_intelligence_rolls_back_failed_document_task_batch(monkeypatch):
    lead_id = _create_test_lead(f"Rollback Lead {uuid4().hex[:6]}", email=f"rollback.{uuid4().hex[:8]}@example.com")

    with SessionLocal() as db:
        session = AssistantSession(id=uuid4().hex, user_id=None, team_id=None, title="Rollback", route="/command-center", entity_context={})
        db.add(session)
        db.flush()
        attachment = AssistantAttachment(
            id=uuid4().hex,
            session_id=session.id,
            document_id=None,
            original_filename="broken.pdf",
            stored_filename=f"broken-{uuid4().hex}.pdf",
            file_kind="pdf",
            content_type="application/pdf",
            size_bytes=12,
            url="/tmp/broken.pdf",
            extracted_text="Broken deadline document",
        )
        db.add(attachment)
        db.commit()
        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        assert lead is not None

        monkeypatch.setattr(
            intelligence_service,
            "extract_document_intelligence",
            lambda db, text: {
                "deadlines": [{"title": "Close of Escrow", "date": "2026-99-40", "description": "Broken"}],
                "action_items": [{"title": "Call escrow", "description": "Should not persist after rollback", "priority": "high"}],
            },
        )

        try:
            intelligence_service.sync_document_intelligence(db, lead=lead, attachments=[attachment])
            assert False, "Expected sync_document_intelligence to fail"
        except Exception as exc:
            assert "invalid due date" in str(exc).lower()
        assert db.query(Task).filter(Task.origin_type == "document_finding", Task.related_entity_id == lead_id).count() == 0
        db.refresh(attachment)
        assert "doc_intel_" not in (attachment.caption or "")


def test_document_origin_task_requires_due_date_for_deadlines():
    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "createTask",
            {
                "title": "Close of Escrow",
                "priority": "high",
                "related_entity_type": "lead",
                "related_entity_id": 1,
                "source_document_id": "doc-1",
                "source_document_name": "purchase_agreement.pdf",
                "source_finding_type": "deadline",
                "source_finding_key": "Close of Escrow:missing",
                "require_due_date": True,
            },
            {"team_id": 1, "user_id": 1, "assistant_auto_mode": "assist"},
        )

        assert result.status == "failed"
        assert "usable due date" in result.description.lower()


def test_assistant_document_comparison_without_attachment_requests_document():
    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "Compare this PDF to California disclosure requirements",
            "context": {"route": "/command-center"},
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    assert "need a pdf or document attached" in payload["content"].lower()
    assert not any(action["tool_name"] == "compareDocumentToKnowledgeBase" for action in payload["actions"])


def test_assistant_compares_financing_document_concepts():
    pdf_bytes = _build_test_pdf(
        "Loan Estimate shows annual percentage rate of 6.75 percent, loan to value of 80 percent, "
        "and debt to income ratio of 35 percent for the proposed mortgage."
    )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    upload_response = client.post(
        f"/api/assistant/sessions/{session_id}/attachments",
        files={"file": ("loan-estimate.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 200
    attachment = upload_response.json()["attachment"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "What concepts in this loan estimate should I pay attention to?",
            "context": {"route": "/command-center"},
            "attachment_ids": [attachment["id"]],
        },
    )
    assert message_response.status_code == 200
    payload = message_response.json()
    compare_action = next(action for action in payload["actions"] if action["tool_name"] == "compareDocumentToKnowledgeBase")
    coverage = {item["concept"]: item for item in compare_action["result_payload"]["coverage"]}
    assert coverage["APR Basics"]["status"] in {"found", "likely_found"}
    assert any("loan" in concept.lower() for concept in coverage)
    assert any("escrow" in concept.lower() or "closing" in concept.lower() for concept in coverage)


def test_calculate_mortgage_supports_multi_scenario_payload():
    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "calculateMortgageScenario",
            {
                "home_price": 1200000,
                "down_payment": 379000,
                "annual_rate_percent": 6.5,
                "term_years": 30,
                "annual_taxes": 0,
                "annual_insurance": 0,
                "monthly_pmi": 0,
                "monthly_hoa": 0,
                "comparison_scenarios": [
                    {"label": "30-Year Fixed", "annual_rate_percent": 6.5, "term_years": 30, "scenario_type": "fixed"},
                    {"label": "15-Year Fixed", "annual_rate_percent": 6.1, "term_years": 15, "scenario_type": "fixed"},
                    {"label": "5/6 ARM", "annual_rate_percent": 5.75, "term_years": 30, "scenario_type": "arm", "arm_note": "May adjust later."},
                ],
            },
            {},
            confirmed=True,
        )
    assert result.status == "completed"
    assert result.result_payload["type"] == "finance_scenarios"
    scenarios = result.result_payload["scenarios"]
    assert len(scenarios) == 3
    assert scenarios[0]["label"] == "30-Year Fixed"
    assert scenarios[1]["label"] == "15-Year Fixed"
    assert scenarios[2]["scenario_type"] == "arm"


def test_search_properties_returns_same_team_listing_only():
    term = f"TeamScope-{uuid4().hex[:8]}"
    listing_id = _create_direct_listing(
        address=f"123 {term} Avenue",
        team_id=_AUTH["user"]["team_id"],
        description=f"{term} listing for the current team.",
    )

    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "searchProperties",
            {"query": term},
            {"team_id": _AUTH["user"]["team_id"], "user_id": _AUTH["user"]["id"]},
            confirmed=True,
        )

    assert result.status == "completed"
    assert result.result_payload["items"] == [
        {"id": listing_id, "address": f"123 {term} Avenue", "route": f"/listings/{listing_id}"}
    ]


def test_search_properties_hides_cross_team_listings():
    term = f"SharedScope-{uuid4().hex[:8]}"
    own_listing_id = _create_direct_listing(
        address=f"500 {term} Court",
        team_id=_AUTH["user"]["team_id"],
        description=f"{term} listing for the current team.",
    )
    foreign_broker = _register_broker("listing_scope")
    _create_direct_listing(
        address=f"900 {term} Court",
        team_id=foreign_broker["user"]["team_id"],
        description=f"{term} listing for a foreign team.",
    )

    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "searchProperties",
            {"query": term},
            {"team_id": _AUTH["user"]["team_id"], "user_id": _AUTH["user"]["id"]},
            confirmed=True,
        )

    assert result.status == "completed"
    assert result.result_payload["items"] == [
        {"id": own_listing_id, "address": f"500 {term} Court", "route": f"/listings/{own_listing_id}"}
    ]


def test_build_context_summary_scopes_counts_and_hides_foreign_entities():
    own_team_id = _AUTH["user"]["team_id"]
    own_user_id = _AUTH["user"]["id"]
    foreign_broker = _register_broker("context_scope")
    foreign_team_id = foreign_broker["user"]["team_id"]

    own_listing_id = _create_direct_listing(
        address=f"111 Scope Lane {uuid4().hex[:6]}",
        team_id=own_team_id,
        description="Current-team listing for summary coverage.",
    )
    foreign_listing_id = _create_direct_listing(
        address=f"999 Foreign Lane {uuid4().hex[:6]}",
        team_id=foreign_team_id,
        description="Foreign-team listing for summary coverage.",
    )
    own_lead_id = _create_direct_lead(f"Own Scope Lead {uuid4().hex[:6]}", team_id=own_team_id)
    foreign_lead_id = _create_direct_lead(f"Foreign Scope Lead {uuid4().hex[:6]}", team_id=foreign_team_id)

    with SessionLocal() as db:
        db.add_all(
            [
                Task(
                    team_id=own_team_id,
                    owner_user_id=own_user_id,
                    title="Own team open task",
                    due_date=datetime.now(timezone.utc) + timedelta(days=1),
                    priority="high",
                    status="open",
                    related_entity_type="lead",
                    related_entity_id=own_lead_id,
                ),
                Task(
                    team_id=foreign_team_id,
                    owner_user_id=foreign_broker["user"]["id"],
                    title="Foreign team open task",
                    due_date=datetime.now(timezone.utc) + timedelta(days=1),
                    priority="high",
                    status="open",
                    related_entity_type="lead",
                    related_entity_id=foreign_lead_id,
                ),
                AssistantEmailDraft(
                    id=uuid4().hex,
                    team_id=own_team_id,
                    user_id=own_user_id,
                    subject="Own draft",
                    body="Own draft body",
                    status="draft",
                ),
                AssistantEmailDraft(
                    id=uuid4().hex,
                    team_id=foreign_team_id,
                    user_id=foreign_broker["user"]["id"],
                    subject="Foreign draft",
                    body="Foreign draft body",
                    status="draft",
                ),
                AssistantCalendarEvent(
                    id=uuid4().hex,
                    team_id=own_team_id,
                    user_id=own_user_id,
                    related_entity_type="lead",
                    related_entity_id=own_lead_id,
                    title="Own event",
                    starts_at=datetime.now(timezone.utc) + timedelta(days=1),
                    ends_at=datetime.now(timezone.utc) + timedelta(days=1, hours=1),
                    status="confirmed",
                    appointment_type="showing",
                    source="test",
                ),
                AssistantCalendarEvent(
                    id=uuid4().hex,
                    team_id=foreign_team_id,
                    user_id=foreign_broker["user"]["id"],
                    related_entity_type="lead",
                    related_entity_id=foreign_lead_id,
                    title="Foreign event",
                    starts_at=datetime.now(timezone.utc) + timedelta(days=1),
                    ends_at=datetime.now(timezone.utc) + timedelta(days=1, hours=1),
                    status="confirmed",
                    appointment_type="showing",
                    source="test",
                ),
                ]
            )
        db.commit()

        expected_listing_count = db.query(Listing).filter(Listing.team_id == own_team_id).count()
        expected_lead_count = db.query(Lead).filter(Lead.team_id == own_team_id).count()
        expected_task_count = db.query(Task).filter(Task.team_id == own_team_id, Task.status != "completed").count()
        expected_draft_count = (
            db.query(AssistantEmailDraft)
            .filter(
                AssistantEmailDraft.team_id == own_team_id,
                AssistantEmailDraft.user_id == own_user_id,
                AssistantEmailDraft.status == "draft",
            )
            .count()
        )
        expected_calendar_count = (
            db.query(AssistantCalendarEvent)
            .filter(AssistantCalendarEvent.team_id == own_team_id)
            .count()
        )

        workspace_summary, _ = assistant_service._build_context_summary(
            db,
            AssistantContext(route="/workspace", entity_type="listing", entity_id=foreign_listing_id),
            team_id=own_team_id,
            user_id=own_user_id,
        )
        lead_summary, _ = assistant_service._build_context_summary(
            db,
            AssistantContext(route=f"/leads/{foreign_lead_id}", entity_type="lead", entity_id=foreign_lead_id),
            team_id=own_team_id,
            user_id=own_user_id,
        )
        tasks_summary, _ = assistant_service._build_context_summary(
            db,
            AssistantContext(route="/tasks"),
            team_id=own_team_id,
            user_id=own_user_id,
        )
        mail_summary, _ = assistant_service._build_context_summary(
            db,
            AssistantContext(route="/mail"),
            team_id=own_team_id,
            user_id=own_user_id,
        )
        calendar_summary, _ = assistant_service._build_context_summary(
            db,
            AssistantContext(route="/calendar"),
            team_id=own_team_id,
            user_id=own_user_id,
        )

    assert workspace_summary is not None
    assert f"/workspace" in workspace_summary
    assert "Foreign Lane" not in workspace_summary
    assert (
        f"Workspace overview: {expected_listing_count} listings and {expected_lead_count} leads are loaded in the app."
        in workspace_summary
    )
    assert f"{foreign_listing_id}" not in workspace_summary
    assert lead_summary is not None
    assert "Lead:" not in lead_summary
    assert f"Tasks view: {expected_task_count} open tasks in the system." in tasks_summary
    assert f"Mail view: {expected_draft_count} saved email drafts are available." in mail_summary
    assert f"Calendar view: {expected_calendar_count} assistant-managed events are available." in calendar_summary


def test_finalize_assistant_turn_skips_foreign_team_lead_context(monkeypatch):
    foreign_broker = _register_broker("finalize_scope")
    foreign_lead_id = _create_direct_lead(
        f"Foreign Finalize Lead {uuid4().hex[:6]}",
        team_id=foreign_broker["user"]["team_id"],
    )
    sync_calls: list[int] = []
    monkeypatch.setattr(
        assistant_service,
        "sync_lead_intelligence",
        lambda _db, *, lead, messages: sync_calls.append(lead.id),
    )

    with SessionLocal() as db:
        session = AssistantSession(
            id=uuid4().hex,
            user_id=_AUTH["user"]["id"],
            team_id=_AUTH["user"]["team_id"],
            title="Finalize scope",
            route="/command-center",
            entity_context={},
        )
        db.add(session)
        db.commit()
        message = AssistantMessage(
            id=uuid4().hex,
            session_id=session.id,
            user_id=_AUTH["user"]["id"],
            role="assistant",
            content="Scoped finalize test",
        )
        db.add(message)
        db.commit()

        assistant_service._finalize_assistant_turn(
            db,
            session,
            message,
            {"entity_type": "lead", "entity_id": foreign_lead_id},
        )

    assert sync_calls == []


def test_propose_appointment_slots_resolves_same_team_lead_reference():
    lead_name = f"Appointment Lead {uuid4().hex[:8]}"
    lead_id = _create_direct_lead(lead_name, team_id=_AUTH["user"]["team_id"])

    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "proposeAppointmentSlots",
            {
                "lead_reference": lead_name,
                "title": "Initial Showing",
                "appointment_type": "showing",
                "slots": [
                    {
                        "start": "2026-04-16T17:00:00Z",
                        "end": "2026-04-16T18:00:00Z",
                    }
                ],
            },
            {"team_id": _AUTH["user"]["team_id"], "user_id": _AUTH["user"]["id"]},
            confirmed=True,
        )

        assert result.status == "completed"
        event = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == result.entity_id).first()
        assert event is not None
        assert event.related_entity_id == lead_id
        assert event.team_id == _AUTH["user"]["team_id"]


def test_propose_appointment_slots_rejects_cross_team_lead_reference():
    foreign_broker = _register_broker("appt_scope")
    foreign_lead_name = f"Foreign Appointment Lead {uuid4().hex[:8]}"
    foreign_lead_id = _create_direct_lead(
        foreign_lead_name,
        team_id=foreign_broker["user"]["team_id"],
    )

    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "proposeAppointmentSlots",
            {
                "lead_reference": foreign_lead_name,
                "title": "Cross-Team Showing",
                "appointment_type": "showing",
                "slots": [
                    {
                        "start": "2026-04-16T19:00:00Z",
                        "end": "2026-04-16T20:00:00Z",
                    }
                ],
            },
            {"team_id": _AUTH["user"]["team_id"], "user_id": _AUTH["user"]["id"]},
            confirmed=True,
        )

        assert result.status == "failed"
        assert "could not resolve lead" in result.description.lower()
        assert (
            db.query(AssistantCalendarEvent)
            .filter(AssistantCalendarEvent.related_entity_id == foreign_lead_id)
            .count()
            == 0
        )


def test_confirm_appointment_rejects_forged_foreign_team_lead_event():
    foreign_broker = _register_broker("confirm_scope")
    foreign_lead_id = _create_direct_lead(
        f"Foreign Confirm Lead {uuid4().hex[:8]}",
        team_id=foreign_broker["user"]["team_id"],
    )

    with SessionLocal() as db:
        forged_event = AssistantCalendarEvent(
            id=uuid4().hex,
            team_id=_AUTH["user"]["team_id"],
            user_id=_AUTH["user"]["id"],
            related_entity_type="lead",
            related_entity_id=foreign_lead_id,
            title="Forged Appointment",
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=1, hours=1),
            status="proposed",
            appointment_type="showing",
            proposal_metadata={
                "slots": [
                    {
                        "start": "2026-04-16T21:00:00Z",
                        "end": "2026-04-16T22:00:00Z",
                    }
                ]
            },
            source="test",
        )
        db.add(forged_event)
        db.commit()

        result = assistant_tools.execute_tool(
            db,
            "confirmAppointment",
            {"event_id": forged_event.id, "selected_slot_index": 0},
            {"team_id": _AUTH["user"]["team_id"], "user_id": _AUTH["user"]["id"]},
            confirmed=True,
        )

        assert result.status == "failed"
        db.refresh(forged_event)
        assert forged_event.status == "proposed"
        foreign_lead = db.query(Lead).filter(Lead.id == foreign_lead_id).first()
        assert foreign_lead is not None
        assert foreign_lead.status == "new"
        assert (
            db.query(LeadInteraction)
            .filter(
                LeadInteraction.lead_id == foreign_lead_id,
                LeadInteraction.interaction_type == "appointment_confirmed",
            )
            .count()
            == 0
        )


def test_assistant_download_tools_can_resolve_and_attach_latest_file():
    with SessionLocal() as db:
        download = create_managed_download(
            db,
            filename="mortgage-report.pdf",
            original_filename="mortgage-report.pdf",
            content=b"%PDF-1.4 managed",
            mime_type="application/pdf",
            category="pdf",
            source_label="finance_export",
            created_by="assistant",
            team_id=1,
            user_id=1,
        )
        latest = assistant_tools.execute_tool(
            db,
            "getLatestDownload",
            {"category": "pdf"},
            {"team_id": 1, "user_id": 1},
            confirmed=True,
        )
        assert latest.status == "completed"
        assert latest.result_payload["id"] == download.id

        attached = assistant_tools.execute_tool(
            db,
            "attachDownloadToEmail",
            {"download_id": download.id, "to_email": "client@example.com"},
            {"team_id": 1, "user_id": 1, "entity_type": "lead", "entity_id": 1},
            confirmed=True,
        )
        assert attached.status == "completed"
        assert attached.result_payload["draft_id"]
        assert attached.result_payload["download"]["id"] == download.id
        assert attached.route.startswith("/mail?draft=")


def test_review_managed_download_reads_matching_pdf_summary():
    suffix = uuid4().hex[:8]
    with SessionLocal() as db:
        download = create_managed_download(
            db,
            filename=f"dummy-disclosure-{suffix}.pdf",
            original_filename=f"dummy-disclosure-{suffix}.pdf",
            content=_build_test_pdf(
                "Disclosure package includes Transfer Disclosure Statement, Seller Property Questionnaire, and agency relationship disclosure."
            ),
            mime_type="application/pdf",
            category="pdf",
            source_label="test_fixture",
            created_by="assistant",
            team_id=1,
            user_id=1,
        )
        result = assistant_tools.execute_tool(
            db,
            "reviewManagedDownload",
            {"query": f"what did you find in the dummy disclosure {suffix}"},
            {"team_id": 1, "user_id": 1, "assistant_auto_mode": "assist"},
            confirmed=True,
        )

    assert result.status == "completed"
    assert result.entity_type == "download"
    assert result.entity_id == download.id
    assert result.route == f"/downloads?download={download.id}&preview=1"
    assert result.result_payload["type"] == "download_review"
    assert result.result_payload["download"]["filename"] == f"dummy-disclosure-{suffix}.pdf"
    assert "disclosure package" in result.result_payload["assistant_answer"].lower()


def test_review_managed_download_returns_candidate_shortlist_for_ambiguous_matches():
    suffix = uuid4().hex[:8]
    with SessionLocal() as db:
        create_managed_download(
            db,
            filename=f"dummy-disclosure-package-{suffix}.pdf",
            original_filename=f"dummy-disclosure-package-{suffix}.pdf",
            content=_build_test_pdf("Transfer Disclosure Statement"),
            mime_type="application/pdf",
            category="pdf",
            source_label="test_fixture",
            created_by="assistant",
            team_id=1,
            user_id=1,
        )
        create_managed_download(
            db,
            filename=f"dummy-disclosure-package-{suffix}.xml",
            original_filename=f"dummy-disclosure-package-{suffix}.xml",
            content=b"<packet><disclosure>Transfer Disclosure Statement</disclosure></packet>",
            mime_type="application/xml",
            category="document",
            source_label="test_fixture",
            created_by="assistant",
            team_id=1,
            user_id=1,
        )
        result = assistant_tools.execute_tool(
            db,
            "reviewManagedDownload",
            {"query": f"review dummy disclosure package {suffix}"},
            {"team_id": 1, "user_id": 1, "assistant_auto_mode": "assist"},
            confirmed=True,
        )

    assert result.status == "completed"
    assert result.result_payload["type"] == "download_match_candidates"
    assert len(result.result_payload["candidates"]) >= 2


def test_review_managed_download_fails_cleanly_when_no_match_exists():
    query = f"review managed download no-match-{uuid4().hex}"
    with SessionLocal() as db:
        result = assistant_tools.execute_tool(
            db,
            "reviewManagedDownload",
            {"query": query},
            {"team_id": 1, "user_id": 1, "assistant_auto_mode": "assist"},
            confirmed=True,
        )

    assert result.status == "failed"
    assert result.title == "Document not found"


def test_assistant_reviews_managed_download_and_follow_up_can_attach_that_to_email():
    suffix = uuid4().hex[:8]
    with SessionLocal() as db:
        download = create_managed_download(
            db,
            filename=f"dummy-disclosure-{suffix}.pdf",
            original_filename=f"dummy-disclosure-{suffix}.pdf",
            content=_build_test_pdf(
                "Disclosure package includes Transfer Disclosure Statement and agency relationship disclosure."
            ),
            mime_type="application/pdf",
            category="pdf",
            source_label="test_fixture",
            created_by="assistant",
            team_id=1,
            user_id=1,
        )

    session_response = client.post("/api/assistant/sessions", json={"route": "/command-center"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    first_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": f"what did you find in the dummy disclosure {suffix}",
            "context": {"route": "/command-center"},
        },
    )
    assert first_response.status_code == 200
    first_payload = first_response.json()
    review_action = next(action for action in first_payload["actions"] if action["tool_name"] == "reviewManagedDownload")
    assert review_action["status"] == "completed"
    assert review_action["entity_id"] == download.id
    assert review_action["result_payload"]["type"] == "download_review"
    assert "reviewing the matching managed download" in first_payload["content"].lower()
    assert "disclosure package" in review_action["result_payload"]["assistant_answer"].lower()

    second_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        json={
            "content": "attach that to an email draft",
            "context": {"route": "/command-center"},
        },
    )
    assert second_response.status_code == 200
    second_payload = second_response.json()
    attach_action = next(action for action in second_payload["actions"] if action["tool_name"] == "attachDownloadToEmail")
    assert attach_action["status"] == "completed"
    assert attach_action["result_payload"]["download"]["id"] == download.id
