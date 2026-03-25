from __future__ import annotations

from statistics import mean

from app.schemas.insights import InsightResponse


def compute_listing_insights(listing, listings: list) -> tuple[list[InsightResponse], list[str]]:
    insights: list[InsightResponse] = []
    tags: list[str] = []

    same_city = [item for item in listings if item.city == listing.city and item.square_feet and item.price]
    city_price_per_sqft = [item.price / item.square_feet for item in same_city if item.square_feet]
    listing_price_per_sqft = listing.price / listing.square_feet if listing.square_feet else 0

    if city_price_per_sqft:
        avg_price_per_sqft = mean(city_price_per_sqft)
        if listing_price_per_sqft and listing_price_per_sqft < avg_price_per_sqft * 0.92:
            insights.append(
                InsightResponse(
                    id=f"listing-{listing.id}-value",
                    type="pricing",
                    title="Likely undervalued",
                    summary="Price per square foot is running below similar active inventory in this city.",
                    severity="opportunity",
                )
            )
            tags.append("value opportunity")

    if listing.monthly_views >= 50 or listing.lead_count >= 4:
        insights.append(
            InsightResponse(
                id=f"listing-{listing.id}-demand",
                type="demand",
                title="Strong buyer interest",
                summary="Listing traffic and lead flow are above the current portfolio baseline.",
                severity="opportunity",
            )
        )
        tags.append("high demand")

    if listing.status == "pending":
        insights.append(
            InsightResponse(
                id=f"listing-{listing.id}-status",
                type="status",
                title="Pending review",
                summary="Keep this file moving with disclosure, financing, and contingency follow-up.",
                severity="warning",
            )
        )
        tags.append("pending")

    if not insights:
        insights.append(
            InsightResponse(
                id=f"listing-{listing.id}-baseline",
                type="overview",
                title="Stable listing profile",
                summary="No urgent pricing or demand anomalies detected from current internal signals.",
                severity="info",
            )
        )

    return insights[:3], tags[:3]
