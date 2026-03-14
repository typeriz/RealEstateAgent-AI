from app.schemas.leads import LeadReplyRequest
from app.schemas.listings import ListingGenerateRequest

FAIR_HOUSING_GUARDRAILS = [
    "Avoid references to protected classes, including family status, religion, race, disability, or ethnicity.",
    "Describe the property and location without implying who should or should not live there.",
    "Avoid words like 'safe neighborhood', 'perfect for families', 'ideal for young professionals', or similar steering language.",
    "Do not invent or embellish facts about schools, zoning, permits, square footage, HOA terms, or neighborhood characteristics.",
    "For California MLS use, verify all factual statements against seller disclosures, broker guidance, local MLS rules, and California DRE requirements before publishing.",
]


def generate_listing_copy(request: ListingGenerateRequest) -> tuple[str, list[str]]:
    feature_line = ", ".join(request.features[:5]) if request.features else "thoughtful upgrades and flexible living space"
    description = (
        f"Discover this {request.bedrooms}-bedroom, {request.bathrooms}-bath {request.property_type.lower()} in "
        f"{request.neighborhood}, {request.city}. With approximately {request.square_feet} square feet, the home offers "
        f"{feature_line}. The overall presentation is {request.tone}, with spaces suited to daily living, entertaining, "
        f"or working from home. Buyers should verify all property details, features, permits, and community information independently."
    )
    return description, FAIR_HOUSING_GUARDRAILS


def generate_lead_reply(request: LeadReplyRequest) -> str:
    return (
        f"Hi {request.lead_name}, thanks for reaching out about {request.property_address}. "
        f"I appreciate your note: '{request.lead_message}'. I’d be happy to share pricing details, disclosures, "
        f"recent activity, and available showing times. Let me know what questions you want answered first, and I can help from there. "
        f"— {request.agent_name}"
    )
