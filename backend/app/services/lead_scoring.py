from __future__ import annotations

from datetime import datetime, timezone


def normalize_preferences(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [item.strip() for item in value if item and item.strip()]
    return [item.strip() for item in value.split(",") if item.strip()]


def compute_heat_score(
    *,
    stage: str,
    last_contacted_at: datetime | None,
    next_follow_up_at: datetime | None,
    interaction_count: int,
    has_pipeline_item: bool,
) -> str:
    score = 0
    if stage in {"offer", "touring"}:
      score += 3
    elif stage == "contacted":
      score += 2
    elif stage == "new":
      score += 1

    if has_pipeline_item:
        score += 2

    if interaction_count >= 4:
        score += 2
    elif interaction_count >= 2:
        score += 1

    now = datetime.now(timezone.utc)
    if last_contacted_at:
        reference = last_contacted_at if last_contacted_at.tzinfo else last_contacted_at.replace(tzinfo=timezone.utc)
        days_since_contact = max((now - reference).days, 0)
        if days_since_contact <= 2:
            score += 2
        elif days_since_contact <= 5:
            score += 1
    if next_follow_up_at:
        follow_up = next_follow_up_at if next_follow_up_at.tzinfo else next_follow_up_at.replace(tzinfo=timezone.utc)
        if follow_up <= now:
            score += 1

    if score >= 6:
        return "hot"
    if score >= 3:
        return "warm"
    return "cold"


def compute_next_best_action(
    *,
    name: str,
    stage: str,
    next_follow_up_at: datetime | None,
    heat_score: str,
) -> str:
    now = datetime.now(timezone.utc)
    if next_follow_up_at:
        follow_up = next_follow_up_at if next_follow_up_at.tzinfo else next_follow_up_at.replace(tzinfo=timezone.utc)
        if follow_up <= now:
            return f"Follow up with {name} now."
    if stage == "offer":
        return f"Check offer status and financing readiness for {name}."
    if stage == "touring":
        return f"Send a showing recap and book the next property tour for {name}."
    if heat_score == "hot":
        return f"Call {name} today while intent is high."
    if stage == "new":
        return f"Make first contact with {name} and confirm needs."
    return f"Keep {name} engaged with a quick follow-up."
