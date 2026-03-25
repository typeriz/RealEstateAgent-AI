from __future__ import annotations

from app.schemas.opportunities import OpportunityResponse


def build_opportunities(*, listings, leads) -> list[OpportunityResponse]:
    opportunities: list[OpportunityResponse] = []
    average_price = sum(listing.price for listing in listings) / len(listings) if listings else 0

    for listing in listings:
        if listing.status == "available" and listing.monthly_views >= 40 and listing.lead_count < 2:
            opportunities.append(
                OpportunityResponse(
                    id=f"opportunity-demand-{listing.id}",
                    listing_id=listing.id,
                    type="high-demand",
                    title=f"Convert showing demand on {listing.address}",
                    summary="Buyer attention is ahead of lead conversion. Tighten follow-up or refresh the call to action.",
                    severity="opportunity",
                    priority="high",
                )
            )

        if listing.status == "available" and average_price and listing.price < average_price * 0.82:
            opportunities.append(
                OpportunityResponse(
                    id=f"opportunity-value-{listing.id}",
                    listing_id=listing.id,
                    type="undervalued",
                    title=f"Review pricing on {listing.address}",
                    summary="This listing is priced materially below the current portfolio average and may be an opportunity to accelerate demand.",
                    severity="opportunity",
                    priority="medium",
                )
            )

        matching_leads = [
            lead
            for lead in leads
            if lead.property_address and lead.property_address.lower() == listing.address.lower()
        ]
        if matching_leads:
            opportunities.append(
                OpportunityResponse(
                    id=f"opportunity-match-{listing.id}",
                    listing_id=listing.id,
                    type="buyer-match",
                    title=f"Reconnect matched buyers for {listing.address}",
                    summary=f"{len(matching_leads)} tracked lead(s) already align with this listing and could be re-engaged now.",
                    severity="opportunity",
                    priority="high" if len(matching_leads) >= 2 else "medium",
                )
            )

        if listing.status == "pending" and listing.monthly_views < 20:
            opportunities.append(
                OpportunityResponse(
                    id=f"opportunity-price-drop-{listing.id}",
                    listing_id=listing.id,
                    type="price-drop",
                    title=f"Review stale momentum on {listing.address}",
                    summary="This pending listing is showing weaker current traffic than the rest of the portfolio. Review the active buyer list and update the seller.",
                    severity="warning",
                    priority="medium",
                )
            )

    seen: set[str] = set()
    deduped: list[OpportunityResponse] = []
    for item in opportunities:
        if item.id in seen:
            continue
        seen.add(item.id)
        deduped.append(item)
    return deduped[:10]
