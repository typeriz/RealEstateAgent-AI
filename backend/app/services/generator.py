from app.schemas.leads import LeadReplyRequest
from app.schemas.listings import ListingGenerateRequest

FAIR_HOUSING_GUARDRAILS = [
    "Avoid references to protected classes, including family status, religion, race, disability, or ethnicity.",
    "Describe the property and location without implying who should or should not live there.",
    "Avoid words like 'safe neighborhood', 'perfect for families', 'ideal for young professionals', or similar steering language.",
    "Do not invent or embellish facts about schools, zoning, permits, square footage, HOA terms, or neighborhood characteristics.",
    "For California MLS use, verify all factual statements against seller disclosures, broker guidance, local MLS rules, and California DRE requirements before publishing.",
]


def _format_currency(value: int) -> str:
    return f"${value:,.0f}"


def generate_listing_copy(request: ListingGenerateRequest) -> tuple[str, str, str | None, list[str], list[str]]:
    feature_line = ", ".join(request.features[:5]) if request.features else ", ".join(request.upgrades[:4])
    highlights_line = ", ".join(request.neighborhood_highlights[:3])
    price_text = _format_currency(request.price)
    hoa_text = request.hoa_information.strip()

    mls_description = (
        f"Located at {request.address}, this {request.bedrooms}-bedroom, {request.bathrooms}-bath "
        f"{request.property_type.lower()} offers approximately {request.square_feet} square feet in {request.neighborhood}, {request.city}. "
        f"Offered at {price_text}, the home features {feature_line}. Neighborhood highlights include {highlights_line}. "
        f"HOA information: {hoa_text}. Buyers should verify all property details, features, permits, HOA information, and community information independently."
    )

    social_version = (
        f"Just listed: {request.bedrooms} bed / {request.bathrooms} bath in {request.neighborhood}, {request.city} for {price_text}. "
        f"Highlights include {feature_line}. DM for details or a private showing."
    )

    luxury_version = None
    if request.price >= 2000000 or any(word in request.tone.lower() for word in ["luxury", "elegant", "sophisticated"]):
        luxury_version = (
            f"Presented at {price_text}, {request.address} delivers an elevated residential offering in {request.neighborhood}. "
            f"The {request.property_type.lower()} blends {feature_line} with a {request.tone} presentation, while nearby highlights include {highlights_line}. "
            f"Review HOA details carefully: {hoa_text}."
        )

    verification_checklist = [
        "Verify list price, beds, baths, and square footage against source of truth before MLS entry.",
        "Confirm upgrades, permits, and inclusions with seller disclosures or broker-approved marketing remarks.",
        "Review HOA dues, rules, amenities, and transfer requirements before publishing.",
        "Check remarks for fair housing compliance and California/local MLS rule compliance.",
    ]

    return mls_description, social_version, luxury_version, FAIR_HOUSING_GUARDRAILS, verification_checklist


def generate_lead_reply(request: LeadReplyRequest) -> str:
    return (
        f"Hi {request.lead_name}, thanks for reaching out about {request.property_address}. "
        f"I appreciate your note: '{request.lead_message}'. I’d be happy to share pricing details, disclosures, "
        f"recent activity, and available showing times. Let me know what questions you want answered first, and I can help from there. "
        f"— {request.agent_name}"
    )
