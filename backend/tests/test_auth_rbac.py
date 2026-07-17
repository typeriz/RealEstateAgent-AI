from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.api.routes.auth import _is_trusted_local_host
from app.core.config import settings
from app.core.database import SessionLocal
from app.db.seed import seed_demo_data
from app.db.models import User
from app.models.listing import Listing


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _clear_users_for_first_run_setup() -> None:
    with SessionLocal() as db:
        db.execute(text("TRUNCATE TABLE users RESTART IDENTITY CASCADE"))
        db.commit()


@pytest.fixture
def empty_first_run_user_table(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.single_user_mode", True)
    monkeypatch.setattr("app.core.config.settings.seed_demo_data", False)
    _clear_users_for_first_run_setup()
    try:
        yield
    finally:
        _clear_users_for_first_run_setup()
        settings.single_user_mode = False
        settings.seed_demo_data = True
        with SessionLocal() as db:
            seed_demo_data(db)


def test_first_run_setup_status_reports_empty_user_table(empty_first_run_user_table):

    response = client.get("/api/auth/setup/status")

    assert response.status_code == 200
    assert response.json() == {"needs_setup": True}


def test_first_run_owner_creation_creates_only_owner_when_empty(empty_first_run_user_table):

    response = client.post(
        "/api/auth/setup/owner",
        json={
            "username": "local_owner",
            "full_name": "Local Owner",
            "email": "owner@example.com",
            "password": "LocalOwnerPass!42",
            "team_name": "Local Workspace",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["user"]["email"] == "owner@example.com"
    assert payload["user"]["role"] == "admin"

    with SessionLocal() as db:
        users = db.query(User).order_by(User.id.asc()).all()
    assert [user.email for user in users] == ["owner@example.com"]

    second_response = client.post(
        "/api/auth/setup/owner",
        json={
            "username": "second_owner",
            "full_name": "Second Owner",
            "email": "second@example.com",
            "password": "LocalOwnerPass!42",
            "team_name": "Second Workspace",
        },
    )
    assert second_response.status_code == 409


def test_first_run_owner_setup_requires_setup_token_outside_local_development(empty_first_run_user_table, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "setup_token", "setup-secret")
    payload = {
        "username": "token_owner",
        "full_name": "Token Owner",
        "email": "token-owner@example.com",
        "password": "LocalOwnerPass!42",
        "team_name": "Token Workspace",
    }

    blocked_response = client.post("/api/auth/setup/owner", json=payload)
    assert blocked_response.status_code == 403

    allowed_response = client.post("/api/auth/setup/owner", headers={"X-Setup-Token": "setup-secret"}, json=payload)
    assert allowed_response.status_code == 200
    assert allowed_response.json()["user"]["email"] == "token-owner@example.com"


def test_local_dev_host_detection_allows_private_wsl_addresses():
    assert _is_trusted_local_host("172.19.210.134") is True
    assert _is_trusted_local_host("127.0.0.1") is True
    assert _is_trusted_local_host("8.8.8.8") is False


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


def _create_lead(headers: dict[str, str], *, name: str = "Tenant Scoped Lead") -> dict:
    response = client.post(
        "/api/leads",
        headers=headers,
        json={
            "name": name,
            "lead_message": "Need a private tour this week.",
            "property_address": f"{uuid4().hex[:8]} Tenant Lane",
            "agent_name": "Tenant Broker",
            "email": f"tenant.{uuid4().hex[:8]}@example.com",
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
            "address": f"88 Team Scoped Listing {uuid4().hex[:6]} Ave",
            "price": 995000,
            "property_type": "Condo",
            "bedrooms": 2,
            "bathrooms": 2,
            "square_feet": 1450,
            "city": "Newport Beach",
            "neighborhood": "Balboa Peninsula",
            "status": "available",
            "gallery_images": ["https://example.com/team-listing.jpg"],
            "notes": "Tenant scoped listing",
            "hoa_information": "Managed building",
        },
    )
    assert response.status_code == 200
    return response.json()


def test_login_me_logout_revokes_session():
    login = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    token = login["access_token"]
    assert login["user"]["role"] == "admin"

    me_response = client.get("/api/auth/me", headers=_auth_headers(token))
    assert me_response.status_code == 200
    assert me_response.json()["user"]["email"] == "demo.owner@example.test"
    assert me_response.json()["user"]["role"] == "admin"
    assert me_response.json()["user"] == login["user"]

    logout_response = client.post("/api/auth/logout", headers=_auth_headers(token))
    assert logout_response.status_code == 200
    assert logout_response.json()["ok"] is True

    revoked_response = client.get("/api/auth/me", headers=_auth_headers(token))
    assert revoked_response.status_code == 401


def test_broker_invite_accept_flow_joins_same_team():
    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    invite_response = client.post(
        "/api/auth/invites",
        headers=_auth_headers(broker["access_token"]),
        json={"email": f"invite.{uuid4().hex[:8]}@example.com", "role": "agent", "notes": "QA invite"},
    )
    assert invite_response.status_code == 200
    invite = invite_response.json()

    token = invite["invite_url"].rsplit("/", 1)[-1]
    fetch_response = client.get(f"/api/auth/invites/{token}")
    assert fetch_response.status_code == 200
    assert fetch_response.json()["team_id"] == broker["user"]["team_id"]

    accept_response = client.post(
        f"/api/auth/invites/{token}/accept",
        json={
            "full_name": "Invited Agent",
            "username": f"invite_agent_{uuid4().hex[:6]}",
            "password": "OpenSourceDemoPass!42",
        },
    )
    assert accept_response.status_code == 200
    accepted = accept_response.json()
    assert accepted["user"]["team_id"] == broker["user"]["team_id"]
    assert accepted["user"]["role"] == "agent"


def test_agent_cannot_access_broker_policy_route():
    agent = _login("demo.agent@example.test", "OpenSourceDemoPass!42")
    response = client.get("/api/team/policy", headers=_auth_headers(agent["access_token"]))
    assert response.status_code == 403


def test_agent_cannot_access_team_control_center():
    agent = _login("demo.agent@example.test", "OpenSourceDemoPass!42")
    response = client.get("/api/team/control-center", headers=_auth_headers(agent["access_token"]))
    assert response.status_code == 403


def test_invalid_bearer_token_is_rejected():
    response = client.get("/api/leads", headers=_auth_headers("invalid.token"))
    assert response.status_code == 401


def test_host_testserver_no_longer_bypasses_auth():
    response = client.get(
        "/api/leads",
        headers={
            "Host": "testserver",
        },
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_unauthorized_api_responses_keep_cors_headers():
    response = client.get(
        "/api/dashboard/stats",
        headers={
            "Origin": "http://127.0.0.1:3000",
            "Host": "127.0.0.1:8000",
        },
    )
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"
    assert response.json()["detail"] == "Authentication required"


def test_private_network_origins_keep_cors_headers_for_wsl_browser_verification():
    response = client.get(
        "/api/dashboard/stats",
        headers={
            "Origin": "http://172.24.240.1:3000",
            "Host": "172.24.240.1:8000",
        },
    )
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "http://172.24.240.1:3000"
    assert response.json()["detail"] == "Authentication required"


def test_cross_team_lead_access_is_blocked():
    team_one = _register_broker("alpha")
    team_two = _register_broker("beta")

    create_response = client.post(
        "/api/leads",
        headers=_auth_headers(team_two["access_token"]),
        json={
            "name": "Tenant Scoped Lead",
            "lead_message": "Need a private tour this week.",
            "property_address": "42 Team Two Lane",
            "agent_name": "Beta Broker",
            "email": "tenant.lead@example.com",
            "stage": "new",
            "source": "website",
        },
    )
    assert create_response.status_code == 200
    lead = create_response.json()
    assert lead["team_id"] == team_two["user"]["team_id"]

    own_team_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(team_two["access_token"]))
    assert own_team_response.status_code == 200

    cross_team_response = client.get(f"/api/leads/{lead['id']}", headers=_auth_headers(team_one["access_token"]))
    assert cross_team_response.status_code == 404


def test_cross_team_lead_draft_follow_up_is_blocked(monkeypatch):
    from app.api.routes import leads as leads_route

    monkeypatch.setattr(leads_route, "require_billing_feature", lambda *args, **kwargs: None)
    monkeypatch.setattr(leads_route, "track_usage_and_enforce_limit", lambda *args, **kwargs: None)
    team_one = _register_broker("draft_alpha")
    team_two = _register_broker("draft_beta")
    lead = _create_lead(_auth_headers(team_two["access_token"]), name="Beta Draft Lead")

    response = client.post(f"/api/leads/{lead['id']}/draft-follow-up", headers=_auth_headers(team_one["access_token"]))

    assert response.status_code == 404


def test_cross_team_approval_queue_resolution_is_blocked(monkeypatch):
    from app.api.routes import team as team_route

    monkeypatch.setattr(team_route, "require_billing_feature", lambda *args, **kwargs: None)
    team_one = _register_broker("approval_alpha")
    team_two = _register_broker("approval_beta")
    lead = _create_lead(_auth_headers(team_two["access_token"]), name="Beta Approval Lead")

    response = client.post(
        f"/api/team/approval-queue/{lead['id']}/draft-1",
        headers=_auth_headers(team_one["access_token"]),
        json={"action": "reject", "resolver_name": "Alpha Broker"},
    )

    assert response.status_code == 404


def test_cross_team_listing_access_is_blocked_and_owned_listing_is_team_scoped():
    team_one = _register_broker("listing_alpha")
    team_two = _register_broker("listing_beta")

    listing = _create_listing(_auth_headers(team_two["access_token"]))

    with SessionLocal() as db:
        stored = db.query(Listing).filter(Listing.id == listing["id"]).first()
        assert stored is not None
        assert stored.team_id == team_two["user"]["team_id"]

    own_team_response = client.get("/api/listings", headers=_auth_headers(team_two["access_token"]))
    assert own_team_response.status_code == 200
    assert any(item["id"] == listing["id"] for item in own_team_response.json())

    cross_team_list = client.get("/api/listings", headers=_auth_headers(team_one["access_token"]))
    assert cross_team_list.status_code == 200
    assert all(item["id"] != listing["id"] for item in cross_team_list.json())

    cross_team_detail = client.get(f"/api/listings/{listing['id']}", headers=_auth_headers(team_one["access_token"]))
    assert cross_team_detail.status_code == 404

    cross_team_update = client.put(
        f"/api/listings/{listing['id']}",
        headers=_auth_headers(team_one["access_token"]),
        json={"notes": "Should not be allowed"},
    )
    assert cross_team_update.status_code == 404

    own_team_update = client.put(
        f"/api/listings/{listing['id']}",
        headers=_auth_headers(team_two["access_token"]),
        json={"notes": "Updated by owner team"},
    )
    assert own_team_update.status_code == 200
    assert own_team_update.json()["notes"] == "Updated by owner team"


def test_cross_team_pipeline_access_and_links_are_blocked():
    team_one = _register_broker("pipeline_alpha")
    team_two = _register_broker("pipeline_beta")
    team_one_headers = _auth_headers(team_one["access_token"])
    team_two_headers = _auth_headers(team_two["access_token"])
    team_one_lead = _create_lead(team_one_headers, name="Alpha Pipeline Lead")
    team_two_lead = _create_lead(team_two_headers, name="Beta Pipeline Lead")
    team_two_listing = _create_listing(team_two_headers)

    create_response = client.post(
        "/api/pipeline",
        headers=team_two_headers,
        json={
            "title": "Beta private deal",
            "stage": "lead",
            "deal_value": 700000,
            "lead_id": team_two_lead["id"],
            "listing_id": team_two_listing["id"],
            "next_action": "Call beta buyer",
        },
    )
    assert create_response.status_code == 200
    pipeline_item = create_response.json()

    owner_list = client.get("/api/pipeline", headers=team_two_headers)
    assert owner_list.status_code == 200
    assert any(item["id"] == pipeline_item["id"] for item in owner_list.json())

    cross_team_list = client.get("/api/pipeline", headers=team_one_headers)
    assert cross_team_list.status_code == 200
    assert all(item["id"] != pipeline_item["id"] for item in cross_team_list.json())

    cross_team_detail = client.get(f"/api/pipeline/{pipeline_item['id']}", headers=team_one_headers)
    assert cross_team_detail.status_code == 404

    cross_team_update = client.put(
        f"/api/pipeline/{pipeline_item['id']}",
        headers=team_one_headers,
        json={"title": "Should not cross tenants"},
    )
    assert cross_team_update.status_code == 404

    cross_team_delete = client.delete(f"/api/pipeline/{pipeline_item['id']}", headers=team_one_headers)
    assert cross_team_delete.status_code == 404

    cross_team_link = client.post(
        "/api/pipeline",
        headers=team_one_headers,
        json={
            "title": "Invalid cross-team link",
            "stage": "lead",
            "deal_value": 100000,
            "lead_id": team_two_lead["id"],
            "listing_id": None,
        },
    )
    assert cross_team_link.status_code == 404

    own_team_relink_to_other_team = client.put(
        f"/api/pipeline/{pipeline_item['id']}",
        headers=team_two_headers,
        json={"lead_id": team_one_lead["id"]},
    )
    assert own_team_relink_to_other_team.status_code == 404


def test_cross_team_mls_opportunities_and_lead_actions_are_blocked():
    team_one = _register_broker("mls_alpha")
    team_two = _register_broker("mls_beta")
    team_one_headers = _auth_headers(team_one["access_token"])
    team_two_headers = _auth_headers(team_two["access_token"])
    team_one_lead = _create_lead(team_one_headers, name="Alpha MLS Lead")
    team_two_lead = _create_lead(team_two_headers, name="Beta MLS Lead")

    track_response = client.post(
        "/api/mls/opportunities/track",
        headers=team_two_headers,
        json={
            "mls_id": f"sandbox-{uuid4().hex[:8]}",
            "address": "1001 Tenant MLS Avenue",
            "city": "Houston",
            "state": "Texas",
            "status": "Active",
            "property_type": "Residential",
            "list_price": 725000,
            "bedrooms": 3,
            "bathrooms": 2,
            "sqft": 1840,
            "photo": "https://example.com/photo.jpg",
            "source_url": "https://example.com/mls",
            "source_payload": {"provider": "test"},
            "lead_ids": [team_two_lead["id"]],
        },
    )
    assert track_response.status_code == 200
    opportunity = track_response.json()

    owner_list = client.get("/api/mls/opportunities", headers=team_two_headers)
    assert owner_list.status_code == 200
    assert any(item["id"] == opportunity["id"] for item in owner_list.json())

    cross_team_list = client.get("/api/mls/opportunities", headers=team_one_headers)
    assert cross_team_list.status_code == 200
    assert all(item["id"] != opportunity["id"] for item in cross_team_list.json())

    cross_team_attach = client.post(
        f"/api/mls/opportunities/{opportunity['id']}/attach-lead",
        headers=team_one_headers,
        json={"lead_id": team_one_lead["id"]},
    )
    assert cross_team_attach.status_code == 404

    owner_attach_cross_team_lead = client.post(
        f"/api/mls/opportunities/{opportunity['id']}/attach-lead",
        headers=team_two_headers,
        json={"lead_id": team_one_lead["id"]},
    )
    assert owner_attach_cross_team_lead.status_code == 404

    owner_promote_cross_team_lead = client.post(
        f"/api/mls/opportunities/{opportunity['id']}/promote",
        headers=team_two_headers,
        json={"lead_id": team_one_lead["id"], "stage": "lead"},
    )
    assert owner_promote_cross_team_lead.status_code == 404


def test_sequence_templates_require_authenticated_team_lead_or_broker():
    unauthenticated = client.get("/api/leads/sequence-templates")
    assert unauthenticated.status_code == 401

    agent = _login("demo.agent@example.test", "OpenSourceDemoPass!42")
    forbidden = client.get("/api/leads/sequence-templates", headers=_auth_headers(agent["access_token"]))
    assert forbidden.status_code == 403

    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
    allowed = client.get("/api/leads/sequence-templates", headers=_auth_headers(broker["access_token"]))
    assert allowed.status_code == 200


def test_single_user_mode_disables_registration_invites_and_team_agent_creation(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.single_user_mode", True)
    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")

    register_response = client.post(
        "/api/auth/register",
        json={
            "username": f"solo_{uuid4().hex[:8]}",
            "full_name": "Solo Operator",
            "email": f"solo.{uuid4().hex[:8]}@example.com",
            "password": "OpenSourceDemoPass!42",
            "team_name": "Solo Realty",
            "role": "admin",
        },
    )
    assert register_response.status_code == 404

    create_invite_response = client.post(
        "/api/auth/invites",
        headers=_auth_headers(broker["access_token"]),
        json={"email": f"invite.{uuid4().hex[:8]}@example.com", "role": "agent"},
    )
    assert create_invite_response.status_code == 404

    fetch_invite_response = client.get(f"/api/auth/invites/{uuid4().hex}")
    assert fetch_invite_response.status_code == 404

    accept_invite_response = client.post(
        f"/api/auth/invites/{uuid4().hex}/accept",
        json={
            "full_name": "Invited Agent",
            "username": f"invite_agent_{uuid4().hex[:6]}",
            "password": "OpenSourceDemoPass!42",
        },
    )
    assert accept_invite_response.status_code == 404

    create_team_agent_response = client.post(
        "/api/team/agents",
        headers=_auth_headers(broker["access_token"]),
        json={
            "name": "Teammate",
            "email": f"teammate.{uuid4().hex[:8]}@example.com",
            "role": "agent",
        },
    )
    assert create_team_agent_response.status_code == 404


def test_single_user_mode_disables_direct_team_routes(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.single_user_mode", True)
    broker = _login("demo.owner@example.test", "OpenSourceDemoPass!42")

    control_center_response = client.get(
        "/api/team/control-center",
        headers=_auth_headers(broker["access_token"]),
    )
    assert control_center_response.status_code == 404

    agents_response = client.get(
        "/api/team/agents",
        headers=_auth_headers(broker["access_token"]),
    )
    assert agents_response.status_code == 404

    policy_response = client.get(
        "/api/team/policy",
        headers=_auth_headers(broker["access_token"]),
    )
    assert policy_response.status_code == 404
