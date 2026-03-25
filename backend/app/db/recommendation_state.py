from __future__ import annotations

import json
from pathlib import Path


STATE_PATH = Path("recommendation_state.json")


def _read_state() -> dict[str, dict[str, object]]:
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_state(state: dict[str, dict[str, object]]) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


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
