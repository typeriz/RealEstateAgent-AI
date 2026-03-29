from app.core.database import SessionLocal
from app.services.assistant_auto_mode import classify_action_risk, normalize_auto_mode, should_auto_execute
from app.services.assistant_tools import execute_tool


def test_action_risk_classifier_covers_low_medium_high_paths():
    assert classify_action_risk("createTask", {}) == "low"
    assert classify_action_risk("createLead", {}) == "medium"
    assert classify_action_risk("sendLeadMessage", {"channel": "sms"}) == "high"
    assert classify_action_risk("updateLead", {"stage": "offer"}) == "high"
    assert normalize_auto_mode("unknown") == "assist"


def test_assist_mode_auto_executes_low_risk_internal_task():
    with SessionLocal() as db:
        result = execute_tool(
            db,
            "createTask",
            {
                "title": "Follow up with buyer",
                "notes": "Created during test coverage.",
            },
            {"assistant_auto_mode": "assist", "team_id": 1, "user_id": 1},
            confirmed=False,
        )

    assert result.status == "completed"
    assert result.requires_confirmation is False
    assert result.result_payload["execution"]["risk"] == "low"
    assert result.result_payload["execution"]["auto_mode"] == "assist"
    assert result.result_payload["execution"]["auto_executed"] is True


def test_manual_mode_routes_low_risk_internal_task_to_confirmation():
    with SessionLocal() as db:
        result = execute_tool(
            db,
            "createTask",
            {
                "title": "Manual confirmation task",
            },
            {"assistant_auto_mode": "manual", "team_id": 1, "user_id": 1},
            confirmed=False,
        )

    assert result.status == "pending_confirmation"
    assert result.requires_confirmation is True
    assert result.result_payload["execution"]["risk"] == "low"
    assert result.result_payload["execution"]["auto_mode"] == "manual"
    assert result.result_payload["execution"]["auto_executed"] is False


def test_auto_mode_still_requires_approval_for_high_risk_external_actions():
    with SessionLocal() as db:
        result = execute_tool(
            db,
            "sendLeadMessage",
            {
                "lead_reference": "Jane Buyer",
                "channel": "sms",
                "body": "Hi Jane, just checking in.",
            },
            {"assistant_auto_mode": "auto", "team_id": 1, "user_id": 1},
            confirmed=False,
        )

    assert result.status == "pending_confirmation"
    assert result.requires_confirmation is True
    assert should_auto_execute("sendLeadMessage", {"channel": "sms"}, auto_mode="auto") is False
    assert result.result_payload["execution"]["risk"] == "high"
    assert result.result_payload["execution"]["auto_mode"] == "auto"
    assert result.result_payload["execution"]["auto_executed"] is False
