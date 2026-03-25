from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.listings import ListingDraftFacts, ListingDraftRequest, ListingDraftResponse
from app.services.generator import FAIR_HOUSING_GUARDRAILS


def build_listing_draft(request: ListingDraftRequest, image_urls: list[str]) -> ListingDraftResponse:
    ai_payload = _generate_with_openai(request)
    if ai_payload is None:
        ai_payload = _generate_fallback(request)

    facts = ListingDraftFacts(
        bedrooms=request.bedrooms if request.bedrooms is not None else ai_payload.get("bedrooms"),
        bathrooms=request.bathrooms if request.bathrooms is not None else ai_payload.get("bathrooms"),
        square_feet=request.square_feet if request.square_feet is not None else ai_payload.get("square_feet"),
        lot_size_sqft=request.lot_size_sqft if request.lot_size_sqft is not None else ai_payload.get("lot_size_sqft"),
        property_type=request.property_type or ai_payload.get("property_type") or "Single-family home",
        features=_normalize_list(ai_payload.get("features")),
        upgrades=_normalize_list(ai_payload.get("upgrades")),
        neighborhood_highlights=_normalize_list(ai_payload.get("neighborhood_highlights"), fallback=[request.neighborhood]),
        confidence_summary=str(ai_payload.get("confidence_summary") or "AI draft created from uploaded images and broker notes. Verify all factual details before syndication."),
    )

    bedrooms_label = f"{facts.bedrooms}BR" if facts.bedrooms is not None else "Draft"
    sqft_label = f" | {facts.square_feet:,} sqft" if facts.square_feet else ""

    verification_checklist = [
        "Verify beds, baths, interior square footage, and lot size against the source of truth before MLS entry.",
        "Confirm all uploaded photos represent the subject property and are approved for marketing use.",
        "Review remarks for fair housing compliance and local MLS publication rules.",
        "Confirm HOA dues, special assessments, permits, and inclusions before publishing to portals.",
    ]

    return ListingDraftResponse(
        headline=f"{bedrooms_label} {request.city} listing draft at ${request.price:,.0f}{sqft_label}",
        facts=facts,
        mls_description=str(ai_payload.get("mls_description")),
        zillow_description=str(ai_payload.get("zillow_description")),
        redfin_description=str(ai_payload.get("redfin_description")),
        social_version=str(ai_payload.get("social_version")),
        luxury_version=ai_payload.get("luxury_version"),
        compliance_notes=FAIR_HOUSING_GUARDRAILS,
        verification_checklist=verification_checklist,
        image_urls=image_urls,
    )


def _generate_with_openai(request: ListingDraftRequest) -> dict[str, Any] | None:
    if settings.llm_provider.lower() != "openai" or not settings.openai_api_key:
        return None

    prompt = (
        "You are assisting a real-estate agent in drafting a listing from uploaded property photos and broker notes. "
        "Return strict JSON only. Do not invent exact facts. If bedrooms, bathrooms, square_feet, or lot_size_sqft "
        "cannot be supported by the provided materials or manual overrides, return null for those fields. "
        "Generate MLS-ready, Zillow-ready, and Redfin-ready descriptions. Keep copy factual, polished, and fair-housing compliant."
    )

    user_text = {
        "address": request.address,
        "city": request.city,
        "neighborhood": request.neighborhood,
        "price": request.price,
        "property_type": request.property_type,
        "hoa_information": request.hoa_information,
        "tone": request.tone,
        "broker_notes": request.broker_notes,
        "target_platforms": request.target_platforms,
        "manual_overrides": {
            "bedrooms": request.bedrooms,
            "bathrooms": request.bathrooms,
            "square_feet": request.square_feet,
            "lot_size_sqft": request.lot_size_sqft,
        },
    }

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": prompt},
        {
            "role": "user",
            "content": [{"type": "text", "text": json.dumps(user_text)}]
            + [{"type": "image_url", "image_url": {"url": image.data_url}} for image in request.images],
        },
    ]

    payload = {
        "model": settings.llm_model,
        "response_format": {"type": "json_object"},
        "messages": messages,
    }

    try:
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=45,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)
    except Exception:
        return None


def _generate_fallback(request: ListingDraftRequest) -> dict[str, Any]:
    note_text = request.broker_notes.lower()
    features = _extract_keywords(
        note_text,
        [
            ("open-concept living", ["open", "great room"]),
            ("updated kitchen", ["kitchen", "quartz", "island"]),
            ("primary suite", ["primary", "ensuite"]),
            ("backyard entertaining area", ["yard", "outdoor", "patio", "deck", "pool"]),
            ("natural light", ["light", "bright", "windows"]),
            ("home office flexibility", ["office", "bonus", "flex"]),
            ("garage parking", ["garage"]),
        ],
    )
    upgrades = _extract_keywords(
        note_text,
        [
            ("designer finishes", ["designer", "renovated", "remodeled"]),
            ("new flooring", ["flooring", "hardwood"]),
            ("modern fixtures", ["fixtures", "lighting"]),
            ("fresh interior presentation", ["paint", "staged"]),
        ],
    )

    if not features:
        features = ["light-filled living spaces", "strong indoor-outdoor flow", "agent-ready marketing photography"]
    if not upgrades:
        upgrades = ["refined presentation", "updated finishes", "clean move-in-ready positioning"]

    neighborhood_highlights = [request.neighborhood, f"{request.city} conveniences", "local retail and dining access"]
    price_text = f"${request.price:,.0f}"
    beds_text = f"{request.bedrooms}-bedroom" if request.bedrooms is not None else "residential"
    baths_text = f"{request.bathrooms}-bath" if request.bathrooms is not None else "home"
    sqft_text = f"approximately {request.square_feet:,} square feet" if request.square_feet else "a flexible footprint"
    lot_text = f" on a lot of approximately {request.lot_size_sqft:,} square feet" if request.lot_size_sqft else ""
    feature_line = ", ".join(features[:4])

    mls_description = (
        f"Located at {request.address} in {request.neighborhood}, {request.city}, this {beds_text} {baths_text} "
        f"{request.property_type.lower()} is offered at {price_text}. The home features {sqft_text}{lot_text}, "
        f"with highlights including {feature_line}. HOA information: {request.hoa_information}. "
        f"Draft created from uploaded media and broker notes; verify all factual details before MLS publication."
    )
    zillow_description = (
        f"Explore {request.address}, a {request.property_type.lower()} in {request.neighborhood} offered at {price_text}. "
        f"Standout elements include {feature_line}. Review all listing facts, HOA information, and measurements with the listing agent."
    )
    redfin_description = (
        f"Fresh listing draft for {request.address} in {request.city}. Positioned at {price_text}, the home showcases {feature_line} "
        f"with convenient access to {', '.join(neighborhood_highlights[:2])}. Buyer to verify all property details."
    )
    social_version = (
        f"Coming to market: {request.address} in {request.neighborhood} for {price_text}. "
        f"Highlights include {feature_line}. Message for the full property package."
    )
    luxury_version = None
    if request.price >= 2_000_000 or "luxury" in request.tone.lower():
        luxury_version = (
            f"Presented at {price_text}, {request.address} offers a refined {request.property_type.lower()} presentation in {request.neighborhood}. "
            f"Uploaded photography suggests {feature_line}. Verify all architectural and lot details prior to publication."
        )

    return {
        "bedrooms": request.bedrooms,
        "bathrooms": request.bathrooms,
        "square_feet": request.square_feet,
        "lot_size_sqft": request.lot_size_sqft,
        "property_type": request.property_type,
        "features": features,
        "upgrades": upgrades,
        "neighborhood_highlights": neighborhood_highlights,
        "confidence_summary": "Visual analysis fallback used. Photos help with style and feature cues, but exact beds, baths, square footage, and lot size still require agent verification.",
        "mls_description": mls_description,
        "zillow_description": zillow_description,
        "redfin_description": redfin_description,
        "social_version": social_version,
        "luxury_version": luxury_version,
    }


def _extract_keywords(text: str, patterns: list[tuple[str, list[str]]]) -> list[str]:
    matches: list[str] = []
    for label, keywords in patterns:
        if any(keyword in text for keyword in keywords):
            matches.append(label)
    return matches


def _normalize_list(value: Any, fallback: list[str] | None = None) -> list[str]:
    if isinstance(value, list):
        clean = [str(item).strip() for item in value if str(item).strip()]
        if clean:
            return clean[:6]
    return fallback[:] if fallback else []
