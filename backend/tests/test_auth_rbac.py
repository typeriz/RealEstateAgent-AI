from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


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
            "password": "Password123!",
            "team_name": f"{prefix.title()} Realty",
            "role": "admin",
        },
    )
    assert response.status_code == 200
    return response.json()


def test_login_me_logout_revokes_session():
    login = _login("riz@northstarrealty.ai", "Password123!")
    token = login["access_token"]
    assert login["user"]["role"] == "admin"

    me_response = client.get("/api/auth/me", headers=_auth_headers(token))
    assert me_response.status_code == 200
    assert me_response.json()["user"]["email"] == "riz@northstarrealty.ai"
    assert me_response.json()["user"]["role"] == "admin"
    assert me_response.json()["user"] == login["user"]

    logout_response = client.post("/api/auth/logout", headers=_auth_headers(token))
    assert logout_response.status_code == 200
    assert logout_response.json()["ok"] is True

    revoked_response = client.get("/api/auth/me", headers=_auth_headers(token))
    assert revoked_response.status_code == 401


def test_broker_invite_accept_flow_joins_same_team():
    broker = _login("riz@northstarrealty.ai", "Password123!")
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
            "password": "Password123!",
        },
    )
    assert accept_response.status_code == 200
    accepted = accept_response.json()
    assert accepted["user"]["team_id"] == broker["user"]["team_id"]
    assert accepted["user"]["role"] == "agent"


def test_agent_cannot_access_broker_policy_route():
    agent = _login("marcus@northstarrealty.ai", "Password123!")
    response = client.get("/api/team/policy", headers=_auth_headers(agent["access_token"]))
    assert response.status_code == 403


def test_agent_cannot_access_team_control_center():
    agent = _login("marcus@northstarrealty.ai", "Password123!")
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


def test_sequence_templates_require_authenticated_team_lead_or_broker():
    unauthenticated = client.get("/api/leads/sequence-templates")
    assert unauthenticated.status_code == 401

    agent = _login("marcus@northstarrealty.ai", "Password123!")
    forbidden = client.get("/api/leads/sequence-templates", headers=_auth_headers(agent["access_token"]))
    assert forbidden.status_code == 403

    broker = _login("riz@northstarrealty.ai", "Password123!")
    allowed = client.get("/api/leads/sequence-templates", headers=_auth_headers(broker["access_token"]))
    assert allowed.status_code == 200
