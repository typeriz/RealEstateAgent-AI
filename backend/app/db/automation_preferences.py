from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


STATE_PATH = Path("automation_preferences.json")
DEFAULT_AGENT_KEY = "primary-agent"
DEFAULT_STAGE_SLA_HOURS = {
    "new": 4,
    "contacted": 24,
    "touring": 12,
    "offer": 8,
    "pending": 24,
}


def _default_preferences(agent_key: str = DEFAULT_AGENT_KEY) -> dict[str, object]:
    return {
        "agent_key": agent_key,
        "quiet_hours_enabled": True,
        "quiet_hours_start": "21:00",
        "quiet_hours_end": "07:00",
        "escalation_delay_hours": 24,
        "sla_enabled": True,
        "recurring_task_generation_enabled": True,
        "allow_weekend_automation": True,
        "automation_aggressiveness": "balanced",
        "automation_mode": "review_before_send",
        "safe_auto_send_enabled": False,
        "max_unanswered_outbound": 2,
        "human_review_on_financing": True,
        "human_review_on_negative_sentiment": True,
        "stage_sla_hours": dict(DEFAULT_STAGE_SLA_HOURS),
        "updated_at": None,
    }


def _read_state() -> dict[str, dict[str, object]]:
    if not STATE_PATH.exists():
        return {}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_state(state: dict[str, dict[str, object]]) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def get_automation_preferences(agent_key: str = DEFAULT_AGENT_KEY) -> dict[str, object]:
    state = _read_state()
    stored = state.get(agent_key, {})
    merged = _default_preferences(agent_key)
    merged.update(stored)
    stage_hours = dict(DEFAULT_STAGE_SLA_HOURS)
    stage_hours.update(merged.get("stage_sla_hours") or {})
    merged["stage_sla_hours"] = stage_hours
    return merged


def update_automation_preferences(agent_key: str, updates: dict[str, object]) -> dict[str, object]:
    state = _read_state()
    merged = get_automation_preferences(agent_key)
    for key in {
        "quiet_hours_enabled",
        "quiet_hours_start",
        "quiet_hours_end",
        "escalation_delay_hours",
        "sla_enabled",
        "recurring_task_generation_enabled",
        "allow_weekend_automation",
        "automation_aggressiveness",
        "automation_mode",
        "safe_auto_send_enabled",
        "max_unanswered_outbound",
        "human_review_on_financing",
        "human_review_on_negative_sentiment",
        "stage_sla_hours",
    }:
        if key in updates and updates[key] is not None:
            merged[key] = updates[key]
    stage_hours = dict(DEFAULT_STAGE_SLA_HOURS)
    stage_hours.update(merged.get("stage_sla_hours") or {})
    merged["stage_sla_hours"] = stage_hours
    merged["updated_at"] = datetime.now(timezone.utc).isoformat()
    state[agent_key] = merged
    _write_state(state)
    return merged
