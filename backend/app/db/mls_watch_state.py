from __future__ import annotations

import json
from pathlib import Path


STATE_PATH = Path("mls_watch_state.json")
EVENT_PATH = Path("mls_watch_events.json")


def _read_json(path: Path, fallback):
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def _write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def get_watch_state() -> dict[str, dict]:
    return _read_json(STATE_PATH, {})


def update_watch_state(watch_id: str, payload: dict) -> dict:
    state = get_watch_state()
    current = state.get(watch_id, {})
    current.update(payload)
    state[watch_id] = current
    _write_json(STATE_PATH, state)
    return current


def list_watch_events() -> list[dict]:
    return sorted(_read_json(EVENT_PATH, []), key=lambda item: item.get("created_at", ""), reverse=True)


def append_watch_events(events: list[dict]) -> None:
    if not events:
        return
    current = list_watch_events()
    current = events + current
    _write_json(EVENT_PATH, current[:250])
