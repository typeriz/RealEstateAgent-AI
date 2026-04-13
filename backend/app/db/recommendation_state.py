from __future__ import annotations

import json
from pathlib import Path

from app.core.config import BACKEND_DIR, settings


LEGACY_STATE_PATH = BACKEND_DIR / "recommendation_state.json"


def get_recommendation_state_path() -> Path:
    if settings.downloads_dir:
        root = Path(settings.downloads_dir).resolve() / "state"
    else:
        root = (BACKEND_DIR / ".runtime").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root / "recommendation_state.json"


def _read_state() -> dict[str, dict[str, object]]:
    state_path = get_recommendation_state_path()
    if not state_path.exists():
        if settings.downloads_dir or not LEGACY_STATE_PATH.exists():
            return {}
        state_path = LEGACY_STATE_PATH
    if not state_path.exists():
        return {}
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_state(state: dict[str, dict[str, object]]) -> None:
    get_recommendation_state_path().write_text(json.dumps(state, indent=2), encoding="utf-8")


def get_recommendation_state() -> dict[str, dict[str, object]]:
    return _read_state()


def update_recommendation_state(recommendation_id: str, payload: dict[str, object | None]) -> dict[str, object]:
    state = _read_state()
    entry = state.get(recommendation_id, {})
    for key in {
        "status",
        "snoozed_until",
        "suppressed_until",
        "acknowledged_at",
        "updated_at",
        "last_action",
        "title",
        "reason",
        "recommendation_type",
        "related_entity_type",
        "related_entity_id",
        "entity_label",
        "action_path",
        "suggested_prompt",
        "source_signals",
        "resolved_task_id",
        "resolved_task_title",
        "resolution_path",
    }:
        if key in payload:
            value = payload[key]
            if value is None:
                entry.pop(key, None)
            else:
                entry[key] = value
    state[recommendation_id] = entry
    _write_state(state)
    return entry
