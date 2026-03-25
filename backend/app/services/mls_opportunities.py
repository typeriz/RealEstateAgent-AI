from __future__ import annotations

from app.schemas.mls import MlsTrackedOpportunityResponse


def score_mls_opportunity(*, listing: dict, leads) -> tuple[int, str, str, str]:
    score = 45
    reasons: list[str] = []

    status = str(listing.get("status") or listing.get("mls", {}).get("status") or "").lower()
    if status == "active":
        score += 12
        reasons.append("active inventory")

    photo_count = len(listing.get("photos") or [])
    if photo_count >= 3:
        score += 8
        reasons.append("strong photo coverage")
    elif photo_count == 0:
        score -= 5

    price = listing.get("list_price") or listing.get("listPrice") or 0
    address = str(listing.get("address") or "").lower()
    city = str(listing.get("city") or listing.get("address_data", {}).get("city") or listing.get("city_name") or "").lower()
    matched_signals = 0

    for lead in leads:
        preferences = [str(item).lower() for item in (getattr(lead, "preferences", "") or "").split(",") if item.strip()]
        property_address = str(getattr(lead, "property_address", "") or "").lower()
        if city and any(city in preference for preference in preferences):
            matched_signals += 1
        if address and property_address and (address in property_address or property_address in address):
            matched_signals += 2
        budget = getattr(lead, "budget", None)
        if budget and price and price <= budget:
            matched_signals += 1

    if matched_signals:
        score += min(matched_signals * 9, 30)
        reasons.append(f"{matched_signals} lead-fit signal(s)")

    if price and price < 900000:
        score += 5
        reasons.append("accessible price band")
    elif price and price > 2500000:
        score -= 4

    score = max(0, min(score, 100))
    if score >= 78:
        label = "high-fit"
        priority = "high"
    elif score >= 55:
        label = "watch"
        priority = "medium"
    else:
        label = "low-fit"
        priority = "low"

    summary = "Opportunity score is driven by " + ", ".join(reasons[:3]) + "." if reasons else "Opportunity score is based on baseline listing readiness."
    return score, label, priority, summary


def serialize_tracked_opportunity(opportunity) -> MlsTrackedOpportunityResponse:
    return MlsTrackedOpportunityResponse(
        id=opportunity.id,
        mls_id=opportunity.mls_id,
        address=opportunity.address,
        city=opportunity.city,
        state=opportunity.state,
        status=opportunity.status,
        property_type=opportunity.property_type,
        list_price=opportunity.list_price,
        bedrooms=opportunity.bedrooms,
        bathrooms=opportunity.bathrooms,
        sqft=opportunity.sqft,
        photo=opportunity.photo,
        source_url=opportunity.source_url,
        score=opportunity.score or 0,
        score_label=opportunity.score_label or "watch",
        priority=opportunity.priority or "medium",
        summary=opportunity.summary or "Tracked MLS opportunity.",
        attached_lead_ids=[int(item) for item in (opportunity.attached_lead_ids or [])],
        created_at=opportunity.created_at.isoformat() if opportunity.created_at else None,
        updated_at=opportunity.updated_at.isoformat() if opportunity.updated_at else None,
    )
