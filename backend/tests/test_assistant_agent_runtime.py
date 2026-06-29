from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.models.agent_run import AgentRun
from app.models.assistant_session import AssistantSession
from app.models.lead import Lead
from app.services import assistant as assistant_service
from app.services import assistant_tools
from app.services import assistant_agent_runtime
from app.services.agent_goal_packs import GOAL_PACKS, detect_goal_pack


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(tc: TestClient, email: str, password: str) -> dict:
    response = tc.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _register_broker(tc: TestClient, prefix: str) -> dict:
    suffix = uuid4().hex[:8]
    response = tc.post(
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


def _create_direct_lead(*, team_id: int, name: str) -> int:
    with SessionLocal() as db:
        lead = Lead(
            lead_name=name,
            lead_message="Runtime context scoping test",
            property_address="123 Runtime Lane",
            agent_name="Demo Owner",
            email=f"{uuid4().hex[:8]}@example.com",
            status="contacted",
            source="website",
            team_id=team_id,
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        return lead.id


def _create_lead(tc: TestClient, token: str) -> int:
    suffix = uuid4().hex[:8]
    response = tc.post(
        "/api/leads",
        headers=_auth_headers(token),
        json={
            "name": f"Jamie Buyer {suffix}",
            "lead_message": "I want help reviewing the next steps on this property.",
            "property_address": "123 Runtime Lane",
            "agent_name": "Demo Owner",
            "email": f"jamie.{suffix}@example.com",
            "phone": "555-0101",
            "stage": "contacted",
            "source": "website",
        },
    )
    assert response.status_code == 200
    return response.json()["id"]


def _create_session(tc: TestClient, token: str, *, route: str, entity_type: str | None = None, entity_id: int | None = None) -> str:
    entity_context: dict[str, object] = {"route": route}
    if entity_type is not None:
        entity_context["entity_type"] = entity_type
    if entity_id is not None:
        entity_context["entity_id"] = entity_id
    response = tc.post(
        "/api/assistant/sessions",
        headers=_auth_headers(token),
        json={"title": "Agent runtime test", "route": route, "entity_context": entity_context},
    )
    assert response.status_code == 200
    return response.json()["id"]


@pytest.fixture(autouse=True)
def _fast_followup_generation(monkeypatch):
    monkeypatch.setattr(assistant_tools, "generate_lead_reply", lambda _request: "Quick runtime follow-up draft.")
    monkeypatch.setattr(assistant_tools, "save_email_draft", lambda *args, **kwargs: {"id": "draft-runtime"})
    monkeypatch.setattr(assistant_service, "_finalize_assistant_turn", lambda *args, **kwargs: None)


def test_agent_runtime_handle_lead_creates_waiting_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )

        assert response.status_code == 200
        payload = response.json()
        run = payload["agent_run"]
        assert run is not None
        assert run["goal"]["type"] == "handle_lead"
        assert run["status"] == "awaiting_approval"
        assert run["summary"]["waiting_for"]
        assert any(step["status"] == "waiting_approval" for step in run["steps"])

        session_response = tc.get(f"/api/assistant/sessions/{session_id}", headers=_auth_headers(token))
        assert session_response.status_code == 200
        session_payload = session_response.json()
        assert session_payload["active_run_id"] == run["id"]
        assert session_payload["active_run_status"] == "awaiting_approval"

        active_run_response = tc.get(f"/api/assistant/sessions/{session_id}/runs/active", headers=_auth_headers(token))
        assert active_run_response.status_code == 200
        assert active_run_response.json()["id"] == run["id"]


def test_agent_runtime_safe_only_decision_completes_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        run = start.json()["agent_run"]
        target_step_id = run["pending_decision"]["target_step_id"]

        decision = tc.post(
            f"/api/assistant/sessions/{session_id}/runs/{run['id']}/decision",
            headers=_auth_headers(token),
            json={"decision": "safe_only", "target_step_id": target_step_id},
        )

        assert decision.status_code == 200
        updated = decision.json()
        assert updated["status"] == "completed"
        approval_step = next(step for step in updated["steps"] if step["id"] == target_step_id)
        assert approval_step["status"] == "skipped"
        assert updated["summary"]["headline"] == "Completed: Handle this lead"

        active_run_response = tc.get(f"/api/assistant/sessions/{session_id}/runs/active", headers=_auth_headers(token))
        assert active_run_response.status_code == 200
        assert active_run_response.json() is None


def test_build_goal_context_ignores_foreign_team_lead_entity():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        foreign_broker = _register_broker(tc, "runtime_scope")
        foreign_lead_id = _create_direct_lead(
            team_id=foreign_broker["user"]["team_id"],
            name=f"Runtime Foreign Lead {uuid4().hex[:6]}",
        )

        with SessionLocal() as db:
            session = AssistantSession(
                id=uuid4().hex,
                user_id=broker["user"]["id"],
                team_id=broker["user"]["team_id"],
                title="Runtime scope",
                route=f"/leads/{foreign_lead_id}",
                entity_context={"entity_type": "lead", "entity_id": foreign_lead_id},
            )
            db.add(session)
            db.commit()

            context = assistant_agent_runtime._build_goal_context(
                db,
                session,
                "Handle this lead",
                {"route": f"/leads/{foreign_lead_id}", "entity_type": "lead", "entity_id": foreign_lead_id},
                "handle_lead",
            )

        assert "lead" not in context
        assert "lead_notes" not in context
        assert "recent_interactions" not in context
        assert "lead_tasks" not in context


def test_agent_runtime_natural_language_followup_controls_active_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        assert start.json()["agent_run"]["status"] == "awaiting_approval"

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Run the safe parts only",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )

        assert follow_up.status_code == 200
        follow_up_payload = follow_up.json()
        run = follow_up_payload["agent_run"]
        assert run["status"] == "completed"
        assert run["summary"]["headline"] == "Completed: Handle this lead"
        assert any(step["status"] == "skipped" for step in run["steps"])


def test_agent_runtime_document_goal_waits_for_document_context():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        session_id = _create_session(tc, token, route="/command-center")

        response = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this disclosure package",
                "context": {"route": "/command-center"},
            },
        )

        assert response.status_code == 200
        payload = response.json()
        run = payload["agent_run"]
        assert run["goal"]["type"] == "handle_document"
        assert run["status"] == "failed"
        assert "uploaded document" in run["summary"]["waiting_for"].lower()
        assert "uploaded document" in run["state"]["last_error"].lower()


def test_detect_goal_pack_prefers_core_registry_for_showings():
    pack = detect_goal_pack("Prepare for this showing", {"entity_type": "lead", "entity_id": 1})

    assert pack is not None
    assert pack.goal_type == "prepare_showing"
    assert "createTask" in pack.tool_expectations


def test_handle_lead_pack_builds_structured_metadata():
    pack = GOAL_PACKS["handle_lead"]

    steps = pack.build_steps(
        "Handle this lead",
        {
            "lead": {
                "id": 1,
                "name": "Jamie Buyer",
                "email": "jamie@example.com",
                "phone": "555-0101",
                "property_address": "123 Runtime Lane",
            }
        },
    )

    assert steps[0]["step_group"] == "Completed"
    assert any(step["tool_name"] == "createTask" for step in steps)
    approval_step = next(step for step in steps if step["step_type"] == "approval")
    assert approval_step["requires_approval"] is True
    assert approval_step["execution_expectation"] == "approval"


def test_agent_runtime_summary_includes_rich_sections_after_safe_only():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        run = start.json()["agent_run"]

        decision = tc.post(
            f"/api/assistant/sessions/{session_id}/runs/{run['id']}/decision",
            headers=_auth_headers(token),
            json={"decision": "safe_only", "target_step_id": run["pending_decision"]["target_step_id"]},
        )

        assert decision.status_code == 200
        updated = decision.json()["summary"]
        assert updated["title"] == "Lead handled"
        assert updated["completed"]
        assert updated["auto_actions"]
        assert updated["next_steps"]


def test_agent_runtime_summary_preserves_structured_document_next_steps():
    run = SimpleNamespace(status="completed", last_error=None)
    steps = [
        SimpleNamespace(
            status="completed",
            tool_name="analyzeDocumentIntelligence",
            result_payload={
                "type": "document_intelligence",
                "recommended_actions": [
                    {
                        "label": "Create deadline task for Close of Escrow",
                        "arguments": {"title": "Close of Escrow"},
                    }
                ],
            },
        )
    ]

    next_steps = assistant_agent_runtime._next_step_lines(run, steps)  # type: ignore[attr-defined]

    assert "Create deadline task for Close of Escrow" in next_steps


def test_agent_runtime_change_it_keeps_run_waiting_for_approval():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        initial_run = start.json()["agent_run"]

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "change it",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )

        assert follow_up.status_code == 200
        run = follow_up.json()["agent_run"]
        assert run["status"] == "awaiting_approval"
        assert run["pending_decision"]["target_step_id"] == initial_run["pending_decision"]["target_step_id"]
        assert run["summary"]["pending_approval"]
        target_step = next(step for step in run["steps"] if step["id"] == initial_run["pending_decision"]["target_step_id"])
        assert target_step["status"] == "waiting_approval"


def test_agent_runtime_does_not_trap_unrelated_follow_up_messages():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        assert start.json()["agent_run"]["status"] == "awaiting_approval"

        unrelated = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Send a text to the lead saying I can meet tomorrow afternoon.",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert unrelated.status_code == 200
        payload = unrelated.json()
        assert payload["agent_run"] is None
        assert any(action["tool_name"] == "sendLeadMessage" for action in payload["actions"])


def test_agent_runtime_returns_clarification_for_ambiguous_same_scope_follow_up():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead again",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )

        assert follow_up.status_code == 200
        payload = follow_up.json()
        assert payload["agent_run"] is None
        assert "could mean continue that run or start a new one" in payload["content"]


def test_agent_runtime_new_request_supersedes_previous_active_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        original_run = start.json()["agent_run"]

        replacement = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Start a new run and review missing items here",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )

        assert replacement.status_code == 200
        next_run = replacement.json()["agent_run"]
        assert next_run["id"] != original_run["id"]

        superseded = tc.get(
            f"/api/assistant/sessions/{session_id}/runs/{original_run['id']}",
            headers=_auth_headers(token),
        )
        assert superseded.status_code == 200
        assert superseded.json()["status"] == "stale"
        assert superseded.json()["summary"]["headline"] == "Stale: Handle this lead"


def test_agent_runtime_expires_idle_runs_as_stale():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        run_id = start.json()["agent_run"]["id"]

        with SessionLocal() as db:
            run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
            assert run is not None
            run.updated_at = datetime.now(timezone.utc) - timedelta(hours=1)
            db.commit()

        active_run = tc.get(f"/api/assistant/sessions/{session_id}/runs/active", headers=_auth_headers(token))
        assert active_run.status_code == 200
        assert active_run.json() is None

        stale_run = tc.get(f"/api/assistant/sessions/{session_id}/runs/{run_id}", headers=_auth_headers(token))
        assert stale_run.status_code == 200
        assert stale_run.json()["status"] == "stale"


def test_agent_runtime_confirm_that_maps_to_existing_approval_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Confirm that",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert follow_up.status_code == 200
        run = follow_up.json()["agent_run"]
        assert run["status"] == "completed"
        assert run["pending_decision"] == {}
        assert not any(step["status"] == "waiting_approval" for step in run["steps"])


def test_agent_runtime_cancel_that_cancels_existing_approval_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        assert start.json()["agent_run"]["status"] == "awaiting_approval"

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Cancel that",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert follow_up.status_code == 200
        run = follow_up.json()["agent_run"]
        assert run["status"] == "canceled"
        assert run["pending_decision"] == {}

        active_run = tc.get(f"/api/assistant/sessions/{session_id}/runs/active", headers=_auth_headers(token))
        assert active_run.status_code == 200
        assert active_run.json() is None


def test_agent_runtime_confirm_that_ignores_stale_pending_target_and_finishes_run():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        run = start.json()["agent_run"]
        waiting_step = next(step for step in run["steps"] if step["status"] == "waiting_approval")
        completed_step = next(step for step in run["steps"] if step["status"] == "completed")

        with SessionLocal() as db:
            stored_run = db.query(AgentRun).filter(AgentRun.id == run["id"]).first()
            assert stored_run is not None
            stored_run.pending_decision = {
                **dict(stored_run.pending_decision or {}),
                "target_step_id": completed_step["id"],
            }
            db.commit()

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Confirm that",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert follow_up.status_code == 200
        updated_run = follow_up.json()["agent_run"]
        assert updated_run["status"] == "completed"
        approved_step = next(step for step in updated_run["steps"] if step["id"] == waiting_step["id"])
        assert approved_step["status"] == "completed"


def test_agent_runtime_continue_message_keeps_run_paused_when_approval_is_still_required():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200
        assert start.json()["agent_run"]["status"] == "awaiting_approval"

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Continue this run",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert follow_up.status_code == 200
        updated_run = follow_up.json()["agent_run"]
        assert updated_run["status"] == "awaiting_approval"
        assert updated_run["summary"]["waiting_for"]
        assert any(step["status"] == "waiting_approval" for step in updated_run["steps"])


def test_agent_runtime_reuses_recent_identical_run_for_duplicate_prompt():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        first = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert first.status_code == 200
        first_run = first.json()["agent_run"]

        second = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead again",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert second.status_code == 200
        assert second.json()["agent_run"] is None
        assert "continue that run or start a new one" in second.json()["content"]
        active = tc.get(f"/api/assistant/sessions/{session_id}/runs/active", headers=_auth_headers(token))
        assert active.status_code == 200
        assert active.json()["id"] == first_run["id"]


def test_agent_runtime_ambiguous_context_reference_requires_choice():
    with TestClient(app) as tc:
        broker = _login(tc, "demo.owner@example.test", "OpenSourceDemoPass!42")
        token = broker["access_token"]
        lead_id = _create_lead(tc, token)
        session_id = _create_session(tc, token, route=f"/leads/{lead_id}", entity_type="lead", entity_id=lead_id)

        start = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "Handle this lead",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert start.status_code == 200

        follow_up = tc.post(
            f"/api/assistant/sessions/{session_id}/messages",
            headers=_auth_headers(token),
            json={
                "content": "What about this one",
                "context": {"route": f"/leads/{lead_id}", "entity_type": "lead", "entity_id": lead_id},
            },
        )
        assert follow_up.status_code == 200
        assert follow_up.json()["agent_run"] is None
        assert "continue that run or start a new one" in follow_up.json()["content"]
