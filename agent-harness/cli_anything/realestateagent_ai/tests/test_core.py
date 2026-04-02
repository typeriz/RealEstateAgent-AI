from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from cli_anything.realestateagent_ai.api import APIClient, _extract_error_message, _normalize_base_url
from cli_anything.realestateagent_ai.core.session import SessionState, load_session_state, save_session_state
from cli_anything.realestateagent_ai.realestateagent_ai_cli import cli


def test_normalize_base_url_adds_api_suffix():
    assert _normalize_base_url("http://127.0.0.1:8000") == "http://127.0.0.1:8000/api"
    assert _normalize_base_url("http://127.0.0.1:8000/api") == "http://127.0.0.1:8000/api"


def test_extract_error_message_prefers_nested_detail():
    payload = {"detail": [{"message": "Bad input"}, {"detail": "Still bad"}]}
    assert _extract_error_message(payload) == "Bad input, Still bad"


def test_api_client_builds_auth_headers():
    client = APIClient("http://127.0.0.1:8000", token="abc123")
    headers = client._headers(json_body=True)
    assert headers["Content-Type"] == "application/json"
    assert headers["Authorization"] == "Bearer abc123"


def test_session_state_roundtrip(tmp_path: Path):
    path = tmp_path / "session.json"
    state = SessionState(
        access_token="token-1",
        user={"email": "agent@example.com"},
        current_assistant_session_id="session-1",
        last_agent_run_id="run-1",
        base_url="http://127.0.0.1:8000/api",
    )
    save_session_state(state, path)
    loaded = load_session_state(path)
    assert loaded.to_dict() == state.to_dict()


def test_load_session_state_handles_missing_file(tmp_path: Path):
    state = load_session_state(tmp_path / "missing.json")
    assert state.access_token is None
    assert state.current_assistant_session_id is None


def test_load_session_state_handles_invalid_json(tmp_path: Path):
    path = tmp_path / "session.json"
    path.write_text("{nope", encoding="utf-8")
    state = load_session_state(path)
    assert state.to_dict() == SessionState().to_dict()


def test_cli_health_json_uses_mocked_client(monkeypatch, tmp_path: Path):
    def fake_get(self, path, params=None):
        assert path == "/health"
        return {"status": "ok"}

    monkeypatch.setattr("cli_anything.realestateagent_ai.api.APIClient.get", fake_get)
    runner = CliRunner()
    result = runner.invoke(cli, ["--json", "--session-file", str(tmp_path / "session.json"), "health"])
    assert result.exit_code == 0
    assert json.loads(result.output) == {"status": "ok"}


def test_cli_assistant_ask_creates_and_persists_session(monkeypatch, tmp_path: Path):
    calls: list[tuple[str, dict]] = []

    def fake_post(self, path, json_body=None, params=None):
        calls.append((path, json_body or {}))
        if path == "/assistant/sessions":
            return {"id": "session-123", "title": "CLI test", "route": "/workspace"}
        if path == "/assistant/sessions/session-123/messages":
            return {
                "id": "message-1",
                "session_id": "session-123",
                "role": "assistant",
                "content": "Here is what matters most.",
                "actions": [],
                "suggested_prompts": [],
                "attachments": [],
                "agent_run": None,
                "created_at": "2026-04-01T00:00:00Z",
            }
        raise AssertionError(f"Unexpected path: {path}")

    monkeypatch.setattr("cli_anything.realestateagent_ai.api.APIClient.post", fake_post)
    runner = CliRunner()
    session_path = tmp_path / "session.json"
    result = runner.invoke(
        cli,
        [
            "--session-file",
            str(session_path),
            "assistant",
            "ask",
            "What matters most on this page?",
            "--route",
            "/workspace",
        ],
    )
    assert result.exit_code == 0
    assert "Here is what matters most." in result.output
    saved = load_session_state(session_path)
    assert saved.current_assistant_session_id == "session-123"
    assert [path for path, _ in calls] == ["/assistant/sessions", "/assistant/sessions/session-123/messages"]
