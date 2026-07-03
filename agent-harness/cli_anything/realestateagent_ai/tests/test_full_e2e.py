from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def _resolve_cli(name: str) -> list[str]:
    force = os.environ.get("CLI_ANYTHING_FORCE_INSTALLED", "").strip() == "1"
    path = shutil.which(name)
    if path:
        print(f"[_resolve_cli] Using installed command: {path}")
        return [path]
    if force:
        raise RuntimeError(f"{name} not found in PATH. Install with: pip install -e .")
    module = "cli_anything.realestateagent_ai.realestateagent_ai_cli"
    print(f"[_resolve_cli] Falling back to: {sys.executable} -m {module}")
    return [sys.executable, "-m", module]


class TestCLIRealEstateAgentAI:
    CLI_BASE = _resolve_cli("cli-anything-realestateagent-ai")
    BASE_URL = os.environ.get("REA_CLI_TEST_BASE_URL", "http://127.0.0.1:8000/api")
    EMAIL = os.environ.get("REA_CLI_TEST_EMAIL")
    PASSWORD = os.environ.get("REA_CLI_TEST_PASSWORD")

    def _auth_credentials(self) -> tuple[str, str]:
        if not self.EMAIL or not self.PASSWORD:
            pytest.skip("Set REA_CLI_TEST_EMAIL and REA_CLI_TEST_PASSWORD to run authenticated CLI E2E tests.")
        return self.EMAIL, self.PASSWORD

    def _login(self, session_file: Path) -> tuple[str, str]:
        email, password = self._auth_credentials()
        self._run(["auth", "login", "--email", email, "--password", password], session_file=session_file)
        return email, password

    def _run(self, args: list[str], *, session_file: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
        command = list(self.CLI_BASE) + ["--base-url", self.BASE_URL]
        if session_file is not None:
            command += ["--session-file", str(session_file)]
        command += args
        return subprocess.run(command, capture_output=True, text=True, check=check)

    def test_help(self):
        result = self._run(["--help"])
        assert result.returncode == 0
        assert "assistant" in result.stdout
        assert "downloads" in result.stdout

    def test_health_json(self, tmp_path: Path):
        result = self._run(["--json", "health"], session_file=tmp_path / "session.json")
        payload = json.loads(result.stdout)
        assert payload["status"] == "ok"

    def test_login_and_me(self, tmp_path: Path):
        email, password = self._auth_credentials()
        session_file = tmp_path / "session.json"
        login = self._run(
            ["--json", "auth", "login", "--email", email, "--password", password],
            session_file=session_file,
        )
        login_payload = json.loads(login.stdout)
        assert login_payload["access_token"]
        me = self._run(["--json", "auth", "me"], session_file=session_file)
        me_payload = json.loads(me.stdout)
        assert me_payload["authenticated"] is True
        assert me_payload["user"]["email"] == email

    def test_leads_and_tasks_json(self, tmp_path: Path):
        session_file = tmp_path / "session.json"
        self._login(session_file)
        leads = self._run(["--json", "leads", "list"], session_file=session_file)
        leads_payload = json.loads(leads.stdout)
        assert isinstance(leads_payload, list)
        tasks = self._run(["--json", "tasks", "list"], session_file=session_file)
        tasks_payload = json.loads(tasks.stdout)
        assert isinstance(tasks_payload, list)

    def test_downloads_list_and_fetch(self, tmp_path: Path):
        session_file = tmp_path / "session.json"
        self._login(session_file)
        listing = self._run(["--json", "downloads", "list"], session_file=session_file)
        payload = json.loads(listing.stdout)
        items = payload["items"]
        assert items, "Expected at least one managed download"
        target = items[0]
        output_path = tmp_path / target["filename"]
        fetched = self._run(
            ["--json", "downloads", "fetch", target["id"], "--output", str(output_path)],
            session_file=session_file,
        )
        fetch_payload = json.loads(fetched.stdout)
        assert Path(fetch_payload["path"]).exists()
        assert Path(fetch_payload["path"]).stat().st_size > 0
        print(f"\n  Download: {output_path} ({output_path.stat().st_size:,} bytes)")

    def test_assistant_page_review(self, tmp_path: Path):
        session_file = tmp_path / "session.json"
        self._login(session_file)
        context = {
            "route": "/workspace",
            "page_context": {
                "page_key": "workspace",
                "page_title": "Workspace",
                "page_summary": "Listing studio for 555 Studio Lane",
                "selected_entities": [{"type": "listing", "id": 1, "label": "555 Studio Lane | Fremont"}],
                "panels": [
                    {"id": "listing", "title": "Listing Context", "summary": "555 Studio Lane | Fremont"},
                    {"id": "draft", "title": "Listing Draft", "summary": "MLS draft form with generate controls"},
                ],
                "visible_actions": ["Generate Draft", "Save to Inventory", "Ask Assistant"],
                "visible_text": ["555 Studio Lane", "Generate Draft", "Save to Inventory", "Reusable listing assets"],
                "route_hints": ["listing_studio", "draft_workspace"],
            },
        }
        result = self._run(
            [
                "--json",
                "assistant",
                "ask",
                "What matters most on this page?",
                "--context-json",
                json.dumps(context),
            ],
            session_file=session_file,
        )
        payload = json.loads(result.stdout)
        assert payload["content"]
        serialized = json.dumps(payload)
        assert "page_review" in serialized or "Workspace" in serialized or "Generate Draft" in serialized

    def test_mail_status_and_draft_roundtrip(self, tmp_path: Path):
        session_file = tmp_path / "session.json"
        self._login(session_file)
        status = self._run(["--json", "mail", "status"], session_file=session_file)
        status_payload = json.loads(status.stdout)
        assert "providers" in status_payload
        create = self._run(
            [
                "--json",
                "mail",
                "drafts",
                "create",
                "--to-email",
                "client@example.test",
                "--subject",
                "CLI draft test",
                "--body",
                "Draft created by cli-anything-realestateagent-ai",
            ],
            session_file=session_file,
        )
        draft_payload = json.loads(create.stdout)
        assert draft_payload["id"]
        delete = self._run(["--json", "mail", "drafts", "delete", draft_payload["id"]], session_file=session_file)
        delete_payload = json.loads(delete.stdout)
        assert delete_payload["deleted"] is True
