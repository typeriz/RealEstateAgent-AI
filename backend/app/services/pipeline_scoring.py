from __future__ import annotations


def compute_probability(
    *,
    stage: str,
    days_in_stage: int,
    has_next_action: bool,
    lead_heat_score: str | None,
    current_probability: float | None = None,
) -> float:
    if current_probability is not None:
        return max(0.0, min(current_probability, 1.0))

    base = {
        "lead": 0.22,
        "showing": 0.44,
        "offer": 0.71,
        "pending": 0.88,
        "closed": 1.0,
    }.get(stage, 0.2)

    if lead_heat_score == "hot":
        base += 0.08
    elif lead_heat_score == "cold":
        base -= 0.08

    if not has_next_action:
        base -= 0.06

    if stage in {"lead", "showing"} and days_in_stage > 10:
        base -= 0.08
    if stage == "offer" and days_in_stage > 7:
        base -= 0.07
    if stage == "pending" and days_in_stage > 21:
        base -= 0.05

    return max(0.05, min(base, 1.0))


def confidence_label(probability: float) -> str:
    if probability >= 0.8:
        return "high confidence"
    if probability >= 0.5:
        return "watch closely"
    return "at risk"
