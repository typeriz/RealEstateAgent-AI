from __future__ import annotations

import json
from pathlib import Path

from app.core.config import BACKEND_DIR, settings
from app.db.recommendation_state import (
    get_recommendation_state,
    get_recommendation_state_path,
    update_recommendation_state,
)


def test_recommendation_state_uses_configured_runtime_storage(monkeypatch, tmp_path: Path):
    legacy_path = BACKEND_DIR / "recommendation_state.json"
    original_contents = legacy_path.read_text(encoding="utf-8") if legacy_path.exists() else None
    legacy_payload = {
        "proactive-lead-reply-needed-999": {
            "status": "snoozed",
            "snoozed_until": "2099-01-01T00:00:00+00:00",
        }
    }

    monkeypatch.setattr(settings, "downloads_dir", tmp_path.as_posix())

    try:
        legacy_path.write_text(json.dumps(legacy_payload), encoding="utf-8")

        assert get_recommendation_state() == {}

        update_recommendation_state(
            "runtime-state-check",
            {
                "status": "open",
                "title": "Runtime scoped recommendation",
            },
        )

        state_path = get_recommendation_state_path()
        assert state_path == tmp_path / "state" / "recommendation_state.json"
        payload = json.loads(state_path.read_text(encoding="utf-8"))
        assert payload["runtime-state-check"]["title"] == "Runtime scoped recommendation"
    finally:
        if original_contents is None:
            legacy_path.unlink(missing_ok=True)
        else:
            legacy_path.write_text(original_contents, encoding="utf-8")
