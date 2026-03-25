from __future__ import annotations

import json
from pathlib import Path


STATE_PATH = Path("automation_runtime.json")


DEFAULT_RUNTIME_STATE = {
    "enabled": True,
    "interval_seconds": 600,
    "last_started_at": None,
    "last_completed_at": None,
    "last_error": None,
    "last_sequence_summary": None,
}


def load_runtime_state() -> dict:
    if not STATE_PATH.exists():
        return dict(DEFAULT_RUNTIME_STATE)
    try:
        payload = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return dict(DEFAULT_RUNTIME_STATE)
        return {**DEFAULT_RUNTIME_STATE, **payload}
    except Exception:
        return dict(DEFAULT_RUNTIME_STATE)


def save_runtime_state(state: dict) -> dict:
    payload = {**DEFAULT_RUNTIME_STATE, **state}
    STATE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload
