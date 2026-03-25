from __future__ import annotations

import json
from pathlib import Path


STATE_PATH = Path("notification_state.json")


def _read_state() -> dict[str, dict[str, bool]]:
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_state(state: dict[str, dict[str, bool]]) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def get_notification_state() -> dict[str, dict[str, bool]]:
    return _read_state()


def mark_notification_read(notification_id: str, read: bool = True) -> dict[str, bool]:
    state = _read_state()
    entry = state.get(notification_id, {})
    entry["read"] = read
    state[notification_id] = entry
    _write_state(state)
    return entry


def dismiss_notification(notification_id: str, dismissed: bool = True) -> dict[str, bool]:
    state = _read_state()
    entry = state.get(notification_id, {})
    entry["dismissed"] = dismissed
    state[notification_id] = entry
    _write_state(state)
    return entry
