from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal, initialize_database
from app.models.listing import Listing


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


client.headers.update(_auth_headers(_login("riz@northstarrealty.ai", "Password123!")["access_token"]))


def _unique(text: str) -> str:
    return f"{text} {uuid4().hex[:8]}"


def _create_lead(*, name: str, stage: str = "new") -> dict:
    slug = uuid4().hex[:8]
    response = client.post(
        "/api/leads",
        json={
            "name": name,
            "phone": f"555-{slug[:4]}",
            "email": f"{slug}@example.com",
            "source": "manual",
            "stage": stage,
            "notes": "Test lead fixture.",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_listing() -> dict:
    response = client.post(
        "/api/listings/",
        json={
            "address": _unique("123 Harbor View Ave"),
            "price": 925000,
            "property_type": "Condo",
            "bedrooms": 2,
            "bathrooms": 2,
            "square_feet": 1280,
            "city": "Long Beach",
            "neighborhood": "Belmont Shore",
            "status": "available",
            "gallery_images": ["https://example.com/listing.jpg"],
            "notes": "Fresh listing for route coverage.",
            "hoa_information": "HOA includes exterior maintenance.",
        },
    )
    assert response.status_code == 200
    return response.json()


def _register_broker(prefix: str) -> dict:
    slug = uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"{prefix}_{slug}",
            "full_name": f"{prefix.title()} Broker",
            "email": f"{prefix}.{slug}@example.com",
            "password": "Password123!",
            "team_name": f"{prefix.title()} Realty",
            "role": "admin",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_task(*, lead_id: int, title: str, due_date: str | None = None, recurring_rule: str = "none") -> dict:
    response = client.post(
        "/api/tasks",
        json={
            "title": title,
            "due_date": due_date or "2026-03-25T18:00:00Z",
            "priority": "high",
            "status": "open",
            "review_state": "new",
            "recurring_rule": recurring_rule,
            "related_entity_type": "lead",
            "related_entity_id": lead_id,
            "notes": "Task fixture for product route coverage.",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_overdue_recommendation() -> dict:
    lead = _create_lead(name=_unique("Recommendation Lead"))
    task_title = _unique("Urgent transaction task")
    overdue = _create_task(
        lead_id=lead["id"],
        title=task_title,
        due_date=(datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(),
    )
    recommendations = client.get("/api/proactive/recommendations?surface=dashboard&limit=40")
    assert recommendations.status_code == 200
    recommendation = next(item for item in recommendations.json() if item["title"] == f"{task_title} is overdue")
    recommendation["_fixture_lead_id"] = lead["id"]
    recommendation["_fixture_task_id"] = overdue["id"]
    return recommendation


def test_listing_detail_route():
    listing = _create_listing()

    listings = client.get("/api/listings")
    assert listings.status_code == 200
    assert any(item["id"] == listing["id"] for item in listings.json())

    response = client.get(f"/api/listings/{listing['id']}")
    assert response.status_code == 200
    payload = response.json()
    assert "gallery_images" in payload
    assert "notes" in payload


def test_listing_routes_require_authentication():
    listing = _create_listing()
    unauthenticated = TestClient(app)

    list_response = unauthenticated.get("/api/listings")
    assert list_response.status_code == 401

    detail_response = unauthenticated.get(f"/api/listings/{listing['id']}")
    assert detail_response.status_code == 401

    create_response = unauthenticated.post(
        "/api/listings/",
        json={
            "address": _unique("401 Auth Required Lane"),
            "price": 810000,
            "property_type": "Condo",
            "bedrooms": 2,
            "bathrooms": 2,
            "square_feet": 1180,
            "city": "Long Beach",
            "neighborhood": "Belmont Shore",
            "status": "available",
            "gallery_images": ["https://example.com/auth-required.jpg"],
            "notes": "Should require authentication.",
            "hoa_information": "HOA covers landscaping.",
        },
    )
    assert create_response.status_code == 401


def test_lead_reply_route_requires_authentication():
    unauthenticated = TestClient(app)

    response = unauthenticated.post(
        "/api/leads/reply",
        json={
            "lead_name": "Unauthenticated Lead",
            "lead_message": "Need a showing this week.",
            "property_address": "77 Private Tour Ave",
            "agent_name": "Public Agent",
            "email": "public@example.com",
        },
    )

    assert response.status_code == 401


def test_authenticated_agent_reply_route_stamps_team_and_assignment():
    agent = _login("marcus@northstarrealty.ai", "Password123!")
    response = client.post(
        "/api/leads/reply",
        headers=_auth_headers(agent["access_token"]),
        json={
            "lead_name": "Stamped Reply Lead",
            "lead_message": "Can I see this property tomorrow evening?",
            "property_address": "88 Showing Request Blvd",
            "agent_name": "Ignored Agent Name",
            "email": "reply.lead@example.com",
            "phone": "555-0199",
            "source": "website",
            "notes": "Generated from reply route.",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["reply"]
    assert payload["id"] is not None

    lead_response = client.get(f"/api/leads/{payload['id']}", headers=_auth_headers(agent["access_token"]))
    assert lead_response.status_code == 200
    lead = lead_response.json()
    assert lead["team_id"] == agent["user"]["team_id"]
    assert lead["assigned_agent_id"] == agent["user"]["id"]
    assert lead["assigned_agent_email"] == agent["user"]["email"]
    assert lead["name"] == "Stamped Reply Lead"


def test_lead_list_filters_stage_search_and_agent_scope():
    broker = _login("riz@northstarrealty.ai", "Password123!")
    broker_headers = _auth_headers(broker["access_token"])
    agent = _login("marcus@northstarrealty.ai", "Password123!")
    agent_headers = _auth_headers(agent["access_token"])
    other_team = _register_broker("leadscope")

    own_matching = client.post(
        "/api/leads",
        headers=broker_headers,
        json={
            "name": _unique("Needle Lead"),
            "lead_message": "Need the next showing slot.",
            "property_address": "101 Filter Match St",
            "agent_name": "Broker User",
            "email": f"needle-{uuid4().hex[:6]}@example.com",
            "stage": "new",
            "source": "website",
        },
    )
    assert own_matching.status_code == 200
    matching_id = own_matching.json()["id"]

    other_stage = client.post(
        "/api/leads",
        headers=broker_headers,
        json={
            "name": _unique("Needle Followup"),
            "lead_message": "Already in follow-up.",
            "property_address": "102 Filter Stage St",
            "agent_name": "Broker User",
            "email": f"followup-{uuid4().hex[:6]}@example.com",
            "stage": "contacted",
            "source": "website",
        },
    )
    assert other_stage.status_code == 200

    agent_owned = client.post(
        "/api/leads",
        headers=agent_headers,
        json={
            "name": _unique("Agent Needle"),
            "lead_message": "Assigned to Marcus.",
            "property_address": "103 Agent Scope St",
            "agent_name": "Marcus Hill",
            "email": f"agent-{uuid4().hex[:6]}@example.com",
            "stage": "new",
            "source": "website",
        },
    )
    assert agent_owned.status_code == 200
    agent_id = agent_owned.json()["id"]

    other_team_create = client.post(
        "/api/leads",
        headers=_auth_headers(other_team["access_token"]),
        json={
            "name": _unique("Needle Other Team"),
            "lead_message": "Different tenant.",
            "property_address": "104 Tenant Scope St",
            "agent_name": "Other Team",
            "email": f"tenant-{uuid4().hex[:6]}@example.com",
            "stage": "new",
            "source": "website",
        },
    )
    assert other_team_create.status_code == 200

    filtered = client.get("/api/leads?stage=new&search=Needle", headers=broker_headers)
    assert filtered.status_code == 200
    filtered_ids = {item["id"] for item in filtered.json()}
    assert matching_id in filtered_ids
    assert agent_id in filtered_ids
    assert other_stage.json()["id"] not in filtered_ids
    assert other_team_create.json()["id"] not in filtered_ids

    agent_view = client.get("/api/leads?search=Needle", headers=agent_headers)
    assert agent_view.status_code == 200
    agent_ids = {item["id"] for item in agent_view.json()}
    assert agent_id in agent_ids
    assert matching_id not in agent_ids


def test_initialize_database_backfills_listing_team_ids_for_existing_rows():
    broker = _login("riz@northstarrealty.ai", "Password123!")
    default_team_id = broker["user"]["team_id"]

    with SessionLocal() as db:
        listing = Listing(
            address=_unique("Null Team Listing"),
            price=730000,
            property_type="Townhome",
            bedrooms=3,
            bathrooms=2.5,
            square_feet=1620,
            city="Costa Mesa",
            neighborhood="Eastside",
            status="available",
            image_url="https://example.com/null-team.jpg",
            gallery_images=["https://example.com/null-team.jpg"],
            hoa_information="Community managed",
            team_id=None,
        )
        db.add(listing)
        db.commit()
        listing_id = listing.id

    initialize_database()

    with SessionLocal() as db:
        refreshed = db.query(Listing).filter(Listing.id == listing_id).first()
        assert refreshed is not None
        assert refreshed.team_id == default_team_id


def test_leads_tasks_and_pipeline_routes():
    created = _create_lead(name="Morgan Lee")

    leads = client.get("/api/leads")
    assert leads.status_code == 200
    listed = next(item for item in leads.json() if item["id"] == created["id"])
    assert listed["stage"] == "new"
    assert created["name"] == "Morgan Lee"

    tasks = client.get("/api/tasks")
    assert tasks.status_code == 200

    task_payload = _create_task(
        lead_id=created["id"],
        title="Call seller about pricing update",
    )
    assert task_payload["title"] == "Call seller about pricing update"

    updated_task = client.put(
        f"/api/tasks/{task_payload['id']}",
        json={"status": "completed"},
    )
    assert updated_task.status_code == 200
    assert updated_task.json()["status"] == "completed"

    deleted_task = client.delete(f"/api/tasks/{task_payload['id']}")
    assert deleted_task.status_code == 200

    pipeline = client.get("/api/pipeline")
    assert pipeline.status_code == 200


def test_mls_tracking_and_lead_attachment_routes():
    lead = _create_lead(name=_unique("MLS Lead"))
    lead_id = lead["id"]
    mls_id = f"sandbox-{uuid4().hex[:6]}"

    tracked = client.post(
        "/api/mls/opportunities/track",
        json={
            "mls_id": mls_id,
            "address": "1001 Demo Avenue",
            "city": "Houston",
            "state": "Texas",
            "status": "Active",
            "property_type": "Residential",
            "list_price": 725000,
            "bedrooms": 3,
            "bathrooms": 2,
            "sqft": 1840,
            "photo": "https://example.com/photo.jpg",
            "source_payload": {"photos": ["https://example.com/photo.jpg"], "status": "Active"},
            "lead_ids": [lead_id],
        },
    )
    assert tracked.status_code == 200
    payload = tracked.json()
    assert payload["score"] >= 0
    assert lead_id in payload["attached_lead_ids"]

    attached = client.get(f"/api/mls/opportunities?lead_id={lead_id}")
    assert attached.status_code == 200
    assert any(item["mls_id"] == mls_id for item in attached.json())

    promote = client.post(
        f"/api/mls/opportunities/{payload['id']}/promote",
        json={"lead_id": lead_id, "stage": "lead", "next_action": "Review and reach out"},
    )
    assert promote.status_code == 200
    promoted_payload = promote.json()
    assert promoted_payload["ok"] is True
    assert promoted_payload["pipeline_item_id"] > 0


def test_mls_watch_evaluation_and_outreach_draft():
    lead_id = _create_lead(name=_unique("Watch Lead"))["id"]
    saved = client.post(
        "/api/workspace/views",
        json={
            "name": _unique("Houston active watch"),
            "route": "mls",
            "filters": {"city": "Houston", "status": "Active"},
        },
    )
    assert saved.status_code == 200
    watch_id = saved.json()["id"]

    watch_eval = client.get("/api/mls/watches/evaluate")
    assert watch_eval.status_code == 200
    refresh = client.post(f"/api/mls/watches/{watch_id}/refresh")
    assert refresh.status_code == 200

    matches = client.get(f"/api/mls/lead-matches/{lead_id}")
    assert matches.status_code == 200

    history = client.get("/api/mls/watches/history")
    assert history.status_code == 200

    if matches.json():
        first_match = matches.json()[0]
        outreach = client.post(
            "/api/mls/outreach-draft",
            json={
                "lead_id": lead_id,
                "mls_id": first_match["mls_id"],
                "address": first_match["address"],
                "city": first_match.get("city"),
                "state": first_match.get("state"),
                "list_price": first_match.get("list_price"),
                "bedrooms": first_match.get("bedrooms"),
                "bathrooms": first_match.get("bathrooms"),
                "sqft": first_match.get("sqft"),
                "tone": "warm",
            },
        )
        assert outreach.status_code == 200
        assert "MLS match" in outreach.json()["subject"]

    lead_activity = client.get(f"/api/mls/lead-activity/{lead_id}")
    assert lead_activity.status_code == 200


def test_recommendation_state_route():
    recommendation = _create_overdue_recommendation()
    recommendation_id = recommendation["id"]

    updated = client.put(
        f"/api/recommendations/{recommendation_id}/state",
        json={
            "status": "snoozed",
            "snooze_hours": 2,
            "title": recommendation["title"],
            "reason": recommendation["reason"],
            "related_entity_type": recommendation.get("related_entity_type"),
            "related_entity_id": recommendation.get("related_entity_id"),
            "action_path": recommendation.get("action_path"),
        },
    )
    assert updated.status_code == 200
    payload = updated.json()
    assert payload["status"] == "snoozed"

    refreshed = client.get("/api/dashboard/recommendations")
    assert refreshed.status_code == 200
    assert all(item["id"] != recommendation_id for item in refreshed.json())

    reopened = client.put(
        f"/api/recommendations/{recommendation_id}/state",
        json={"status": "open"},
    )
    assert reopened.status_code == 200

    history = client.get("/api/recommendations/history")
    assert history.status_code == 200
    assert any(item["id"] == recommendation_id for item in history.json())


def test_task_completion_resolves_linked_recommendation():
    recommendation = _create_overdue_recommendation()

    created_task = client.post(
        "/api/tasks",
        json={
            "title": f"Handle {recommendation['title']}",
            "due_date": "2026-03-25T18:00:00Z",
            "priority": "high",
            "status": "open",
            "review_state": "new",
            "related_entity_type": "lead",
            "related_entity_id": recommendation.get("related_entity_id") or recommendation["_fixture_lead_id"],
            "origin_type": "recommendation",
            "origin_id": recommendation["id"],
            "origin_title": recommendation["title"],
            "origin_action_path": recommendation.get("action_path"),
            "notes": recommendation["reason"],
        },
    )
    assert created_task.status_code == 200
    task_payload = created_task.json()
    assert task_payload["origin_type"] == "recommendation"

    completed = client.put(
        f"/api/tasks/{task_payload['id']}",
        json={"status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    history = client.get("/api/recommendations/history")
    assert history.status_code == 200
    linked = next(item for item in history.json() if item["id"] == recommendation["id"])
    assert linked["resolved_task_id"] == task_payload["id"]
    assert linked["resolved_task_title"] == task_payload["title"]

    reopened = client.put(
        f"/api/tasks/{task_payload['id']}",
        json={"status": "open"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"

    history_after_reopen = client.get("/api/recommendations/history")
    assert history_after_reopen.status_code == 200
    reopened_entry = next(item for item in history_after_reopen.json() if item["id"] == recommendation["id"])
    assert reopened_entry["status"] == "open"
    assert reopened_entry["resolved_task_id"] is None


def test_batch_task_update_route():
    lead = _create_lead(name=_unique("Batch Lead"))
    first = _create_task(lead_id=lead["id"], title="Batch task one")
    second = _create_task(lead_id=lead["id"], title="Batch task two")

    batch = client.post(
        "/api/tasks/batch-update",
        json={
            "task_ids": [first["id"], second["id"]],
            "review_state": "reviewed",
            "snooze_hours": 24,
        },
    )
    assert batch.status_code == 200
    payload = batch.json()
    assert len(payload) == 2
    assert all(item["review_state"] == "reviewed" for item in payload)


def test_recurring_task_completion_spawns_successor():
    lead = _create_lead(name=_unique("Recurring Lead"))
    created = _create_task(lead_id=lead["id"], title="Daily nurture follow-up", recurring_rule="daily")
    task_id = created["id"]

    completed = client.put(f"/api/tasks/{task_id}", json={"status": "completed"})
    assert completed.status_code == 200

    tasks = client.get("/api/tasks")
    assert tasks.status_code == 200
    assert any(item["title"] == "Daily nurture follow-up" and item["status"] == "open" and item["id"] != task_id for item in tasks.json())


def test_dashboard_creates_sla_follow_up_tasks():
    override = client.put(
        "/api/automation/preferences",
        json={
            "quiet_hours_enabled": False,
            "sla_enabled": True,
            "allow_weekend_automation": True,
        },
    )
    assert override.status_code == 200

    lead = _create_lead(name=_unique("SLA Lead"), stage="new")
    dashboard = client.get("/api/dashboard/stats")
    assert dashboard.status_code == 200

    tasks = client.get(f"/api/tasks?related_entity_type=lead&related_entity_id={lead['id']}")
    assert tasks.status_code == 200
    assert any(item["recurring_rule"] == "sla_followup" for item in tasks.json())

    restored = client.put(
        "/api/automation/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "21:00",
            "quiet_hours_end": "07:00",
            "sla_enabled": True,
            "allow_weekend_automation": True,
            "automation_aggressiveness": "balanced",
            "escalation_delay_hours": 24,
            "recurring_task_generation_enabled": True,
            "stage_sla_hours": {
                "new": 4,
                "contacted": 24,
                "touring": 12,
                "offer": 8,
                "pending": 24,
            },
        },
    )
    assert restored.status_code == 200


def test_automation_preferences_route():
    response = client.get("/api/automation/preferences")
    assert response.status_code == 200
    payload = response.json()
    assert payload["automation_aggressiveness"] in {"conservative", "balanced", "aggressive"}

    updated = client.put(
        "/api/automation/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "00:00",
            "quiet_hours_end": "23:59",
            "escalation_delay_hours": 36,
            "automation_aggressiveness": "conservative",
            "allow_weekend_automation": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["escalation_delay_hours"] == 36
    assert updated.json()["automation_aggressiveness"] == "conservative"

    restored = client.put(
        "/api/automation/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "21:00",
            "quiet_hours_end": "07:00",
            "escalation_delay_hours": 24,
            "automation_aggressiveness": "balanced",
            "allow_weekend_automation": True,
            "sla_enabled": True,
            "recurring_task_generation_enabled": True,
            "stage_sla_hours": {
                "new": 4,
                "contacted": 24,
                "touring": 12,
                "offer": 8,
                "pending": 24,
            },
        },
    )
    assert restored.status_code == 200


def test_quiet_hours_suppress_sla_task_generation():
    override = client.put(
        "/api/automation/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "00:00",
            "quiet_hours_end": "23:59",
            "sla_enabled": True,
            "allow_weekend_automation": True,
        },
    )
    assert override.status_code == 200

    lead_id = _create_lead(name=_unique("Quiet Hours Lead"), stage="new")["id"]

    tasks = client.get(f"/api/tasks?related_entity_type=lead&related_entity_id={lead_id}")
    assert tasks.status_code == 200
    assert all(item["recurring_rule"] != "sla_followup" for item in tasks.json())

    restored = client.put(
        "/api/automation/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "21:00",
            "quiet_hours_end": "07:00",
            "sla_enabled": True,
            "allow_weekend_automation": True,
            "automation_aggressiveness": "balanced",
            "escalation_delay_hours": 24,
            "recurring_task_generation_enabled": True,
            "stage_sla_hours": {
                "new": 4,
                "contacted": 24,
                "touring": 12,
                "offer": 8,
                "pending": 24,
            },
        },
    )
    assert restored.status_code == 200


def test_automation_logs_and_worker_routes():
    run = client.post("/api/automation/run")
    assert run.status_code == 200
    assert run.json()["ok"] is True

    worker = client.get("/api/automation/worker-status")
    assert worker.status_code == 200
    assert worker.json()["interval_seconds"] > 0

    analytics = client.get("/api/automation/analytics")
    assert analytics.status_code == 200
    assert "worker_runs" in analytics.json()

    logs = client.get("/api/automation/logs")
    assert logs.status_code == 200
    assert isinstance(logs.json(), list)
