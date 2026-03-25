from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


STATE_PATH = Path("saved_views.json")


def _read_views() -> list[dict]:
    if not STATE_PATH.exists():
        return []
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _write_views(views: list[dict]) -> None:
    STATE_PATH.write_text(json.dumps(views, indent=2), encoding="utf-8")


def list_saved_views() -> list[dict]:
    views = _read_views()
    normalized = []
    for item in views:
        normalized.append(
            {
                "watch_status": "active" if item.get("route") == "mls" else item.get("watch_status", "active"),
                "last_refreshed_at": item.get("last_refreshed_at"),
                "last_error": item.get("last_error"),
                **item,
            }
        )
    return sorted(normalized, key=lambda item: item.get("created_at", ""), reverse=True)


def create_saved_view(*, name: str, route: str, filters: dict[str, str]) -> dict:
    views = _read_views()
    entry = {
        "id": uuid4().hex[:12],
        "name": name,
        "route": route,
        "filters": filters,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "watch_status": "active",
        "last_refreshed_at": None,
        "last_error": None,
    }
    views.append(entry)
    _write_views(views)
    return entry


def get_saved_view(view_id: str) -> dict | None:
    return next((item for item in list_saved_views() if item.get("id") == view_id), None)


def update_saved_view(view_id: str, updates: dict) -> dict | None:
    views = _read_views()
    updated_entry = None
    for index, item in enumerate(views):
        if item.get("id") != view_id:
            continue
        next_item = dict(item)
        for key in {"name", "filters", "watch_status", "last_refreshed_at", "last_error"}:
            if key in updates:
                next_item[key] = updates[key]
        views[index] = next_item
        updated_entry = next_item
        break
    if updated_entry is None:
        return None
    _write_views(views)
    return updated_entry


def delete_saved_view(view_id: str) -> bool:
    views = _read_views()
    remaining = [item for item in views if item.get("id") != view_id]
    if len(remaining) == len(views):
        return False
    _write_views(remaining)
    return True
