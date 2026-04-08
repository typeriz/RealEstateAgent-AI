from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4


STATE_PATH = Path("automation_log.json")


def _read_events() -> list[dict]:
    if not STATE_PATH.exists():
        return []
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_events(events: list[dict]) -> None:
    STATE_PATH.write_text(json.dumps(events, indent=2), encoding="utf-8")


def list_automation_events(limit: int = 100, event_type: str | None = None) -> list[dict]:
    events = _read_events()
    if event_type:
        events = [item for item in events if item.get("event_type") == event_type]
    events.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return events[:limit]


def append_automation_event(
    *,
    event_type: str,
    title: str,
    summary: str,
    severity: str = "info",
    related_entity_type: str | None = None,
    related_entity_id: str | int | None = None,
    action_path: str | None = None,
    metadata: dict | None = None,
    dedupe_key: str | None = None,
    dedupe_minutes: int = 30,
) -> dict:
    events = _read_events()
    now = datetime.now(timezone.utc)
    dedupe_after = now - timedelta(minutes=dedupe_minutes)
    if dedupe_key:
      for item in reversed(events):
            if item.get("dedupe_key") != dedupe_key:
                continue
            created_at = _parse_timestamp(item.get("created_at"))
            if created_at and created_at >= dedupe_after:
                return item

    entry = {
        "id": f"auto-{uuid4().hex[:12]}",
        "event_type": event_type,
        "title": title,
        "summary": summary,
        "severity": severity,
        "created_at": now.isoformat(),
        "related_entity_type": related_entity_type,
        "related_entity_id": str(related_entity_id) if related_entity_id is not None else None,
        "action_path": action_path,
        "metadata": metadata or {},
        "dedupe_key": dedupe_key,
    }
    events.append(entry)
    _write_events(events[-500:])
    return entry


def build_automation_analytics() -> dict:
    events = list_automation_events(limit=500)
    counts = {
        "worker_runs": 0,
        "escalations": 0,
        "holds": 0,
        "sla_tasks_created": 0,
        "suppressed_recommendations": 0,
    }
    for item in events:
        event_type = item.get("event_type")
        if event_type == "worker-cycle":
            counts["worker_runs"] += 1
        elif event_type == "recommendation-escalated":
            counts["escalations"] += 1
        elif event_type in {"sla-hold", "recommendation-held", "automation-review-required", "automation-blocked", "automation-paused"}:
            counts["holds"] += 1
        elif event_type == "sla-task-created":
            counts["sla_tasks_created"] += 1
        elif event_type == "recommendation-suppressed":
            counts["suppressed_recommendations"] += 1
    return counts


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None
