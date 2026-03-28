from __future__ import annotations

from datetime import datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

from app.db.automation_preferences import DEFAULT_AGENT_KEY, DEFAULT_STAGE_SLA_HOURS, get_automation_preferences
from app.core.config import settings


def load_preferences(agent_key: str = DEFAULT_AGENT_KEY) -> dict[str, object]:
    return get_automation_preferences(agent_key)


def adjusted_sla_hours(stage: str, preferences: dict[str, object]) -> int:
    stage_hours = dict(DEFAULT_STAGE_SLA_HOURS)
    stage_hours.update(preferences.get("stage_sla_hours") or {})
    base = int(stage_hours.get(stage, DEFAULT_STAGE_SLA_HOURS.get(stage, 24)))
    aggressiveness = preferences.get("automation_aggressiveness", "balanced")
    if aggressiveness == "conservative":
        return max(int(round(base * 1.5)), 1)
    if aggressiveness == "aggressive":
        return max(int(round(base * 0.75)), 1)
    return max(base, 1)


def adjusted_escalation_delay(preferences: dict[str, object]) -> int:
    base = int(preferences.get("escalation_delay_hours") or 24)
    aggressiveness = preferences.get("automation_aggressiveness", "balanced")
    if aggressiveness == "conservative":
        return max(int(round(base * 1.5)), 1)
    if aggressiveness == "aggressive":
        return max(int(round(base * 0.75)), 1)
    return max(base, 1)


def _automation_timezone() -> tzinfo:
    try:
        return ZoneInfo(settings.app_timezone)
    except Exception:
        return datetime.now().astimezone().tzinfo or timezone.utc


def within_quiet_hours(now: datetime, preferences: dict[str, object]) -> bool:
    if not preferences.get("quiet_hours_enabled", True):
        return False
    start = _parse_clock(str(preferences.get("quiet_hours_start") or "21:00"))
    end = _parse_clock(str(preferences.get("quiet_hours_end") or "07:00"))
    local_now = now.astimezone(_automation_timezone()) if now.tzinfo else now.replace(tzinfo=timezone.utc).astimezone(_automation_timezone())
    current = local_now.timetz().replace(tzinfo=None)
    if start <= end:
        return start <= current < end
    return current >= start or current < end


def automation_allowed_now(now: datetime, preferences: dict[str, object], *, ignore_quiet_hours: bool = False) -> bool:
    if not preferences.get("allow_weekend_automation", True) and now.weekday() >= 5:
        return False
    if not ignore_quiet_hours and within_quiet_hours(now, preferences):
        return False
    return True


def next_automation_window(now: datetime, preferences: dict[str, object]) -> datetime:
    tz = _automation_timezone()
    candidate = now.astimezone(tz) if now.tzinfo else now.replace(tzinfo=timezone.utc).astimezone(tz)
    if not preferences.get("allow_weekend_automation", True):
        while candidate.weekday() >= 5:
            candidate = (candidate + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    if not preferences.get("quiet_hours_enabled", True):
        return candidate.astimezone(timezone.utc)
    start = _parse_clock(str(preferences.get("quiet_hours_start") or "21:00"))
    end = _parse_clock(str(preferences.get("quiet_hours_end") or "07:00"))
    current = candidate.timetz().replace(tzinfo=None)
    if start <= end:
        if start <= current < end:
            return candidate.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0).astimezone(timezone.utc)
        return candidate.astimezone(timezone.utc)
    if current >= start:
        next_day = candidate + timedelta(days=1)
        return next_day.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0).astimezone(timezone.utc)
    if current < end:
        return candidate.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0).astimezone(timezone.utc)
    return candidate.astimezone(timezone.utc)


def _parse_clock(value: str) -> time:
    hour, minute = (int(part) for part in value.split(":", 1))
    return time(hour=hour, minute=minute)
