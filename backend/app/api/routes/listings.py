from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db import (
    create_listing,
    get_all_listings,
    get_listing_by_id,
    get_lead_by_id,
    get_pipeline_item_by_id,
    get_task_by_id,
    save_generation_history,
    update_listing,
)
from app.models.lead import Lead
from app.models.listing import Listing
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.schemas.leads import LeadSummaryResponse
from app.schemas.listings import (
    ListingCardResponse,
    ListingCreateRequest,
    ListingDetailResponse,
    ListingDraftCommitRequest,
    ListingDraftRequest,
    ListingDraftResponse,
    ListingGenerateRequest,
    ListingGenerateResponse,
    ListingUpdateRequest,
)
from app.schemas.generated_messages import GeneratedMessageResponse
from app.schemas.insights import InsightResponse
from app.schemas.opportunities import OpportunityResponse
from app.schemas.pipeline import PipelineItemResponse
from app.schemas.tasks import TaskResponse
from app.services.generator import generate_listing_copy
from app.services.lead_scoring import normalize_preferences
from app.services.listing_ai import build_listing_draft
from app.services.listing_media import save_listing_images
from app.services.pipeline_scoring import compute_probability, confidence_label
from app.services.opportunities import build_opportunities
from app.services.property_insights import compute_listing_insights


router = APIRouter(
    prefix="/listings",
    tags=["listings"],
    dependencies=[Depends(require_current_user)],
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _team_listings_query(db: Session, *, team_id: int):
    return db.query(Listing).filter(Listing.team_id == team_id)


def _serialize_listing_card(listing: Listing) -> ListingCardResponse:
    insights = getattr(listing, "computed_insights", None)
    tags = getattr(listing, "computed_tags", None)
    if insights is None or tags is None:
        insights, tags = compute_listing_insights(listing, [listing])
    return ListingCardResponse(
        id=listing.id,
        image=listing.image_url or "",
        price=listing.price,
        address=listing.address,
        beds=listing.bedrooms,
        baths=listing.bathrooms,
        sqft=listing.square_feet,
        status=listing.status,
        city=listing.city,
        neighborhood=listing.neighborhood,
        views=listing.monthly_views,
        leads=listing.lead_count,
        revenue=listing.estimated_revenue,
        description=listing.description or listing.mls_description,
        property_type=listing.property_type,
        tags=tags,
        insights=insights,
        created_at=listing.created_at,
    )


def _build_generated_assets(listing: Listing) -> list[GeneratedMessageResponse]:
    stored = listing.generated_assets or []
    if stored:
        return [GeneratedMessageResponse(**item) for item in stored]
    summary = listing.description or listing.mls_description or f"{listing.address} in {listing.neighborhood}, {listing.city}"
    return [
        GeneratedMessageResponse(
            id=f"listing-kit-mls-{listing.id}",
            type="listing-kit",
            subject="MLS Description",
            body=listing.mls_description or summary,
            tone=listing.tone,
        ),
        GeneratedMessageResponse(
            id=f"listing-kit-social-{listing.id}",
            type="listing-kit",
            subject="Instagram Caption",
            body=listing.social_version or f"Just listed: {listing.address} offered at ${listing.price:,.0f}. Message for the full property package.",
            tone="social",
        ),
        GeneratedMessageResponse(
            id=f"listing-kit-email-{listing.id}",
            type="listing-kit",
            subject=f"New listing: {listing.address}",
            body=f"{summary}\n\nHighlights: {', '.join(listing.features or []) or 'Updated presentation and strong buyer appeal.'}",
            tone="email",
        ),
        GeneratedMessageResponse(
            id=f"listing-kit-flyer-{listing.id}",
            type="listing-kit",
            subject="Flyer Summary",
            body=f"{listing.address}\n{listing.bedrooms} bd | {listing.bathrooms} ba | {listing.square_feet:,} sqft\nOffered at ${listing.price:,.0f}",
            tone="flyer",
        ),
    ]


def _serialize_task(task: Task) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        title=task.title,
        due_date=task.due_date,
        priority=task.priority,
        status=task.status,
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        notes=task.notes,
        created_at=task.created_at.isoformat() if task.created_at else "",
        updated_at=task.updated_at.isoformat() if task.updated_at else None,
    )


def _serialize_lead(lead: Lead) -> LeadSummaryResponse:
    return LeadSummaryResponse(
        id=lead.id,
        name=lead.lead_name,
        phone=lead.phone,
        email=lead.email,
        budget=lead.budget,
        preferences=normalize_preferences(lead.preferences),
        stage=lead.status if lead.status in {"new", "contacted", "touring", "offer", "closed"} else "new",
        heat_score="warm",
        notes=lead.notes,
        property_address=lead.property_address,
        source=lead.source,
        last_contacted_at=lead.last_contacted_at.isoformat() if lead.last_contacted_at else None,
        next_follow_up_at=lead.next_follow_up_at.isoformat() if lead.next_follow_up_at else None,
        next_best_action="Review lead activity and confirm the next outreach.",
        created_at=lead.created_at.isoformat() if lead.created_at else "",
    )


def _serialize_pipeline(item: PipelineItem) -> PipelineItemResponse:
    stage_reference = item.stage_updated_at or item.updated_at or item.created_at
    if stage_reference is None:
        days_in_stage = 0
    else:
        normalized_reference = _normalize_utc(stage_reference) or _utc_now()
        days_in_stage = max((_utc_now() - normalized_reference).days, 0)
    probability = compute_probability(
        stage=item.stage,
        days_in_stage=days_in_stage,
        has_next_action=bool(item.next_action),
        lead_heat_score=None,
        current_probability=item.probability,
    )
    return PipelineItemResponse(
        id=item.id,
        title=item.title,
        stage=item.stage,
        deal_value=item.deal_value,
        probability=probability,
        lead_id=item.lead_id,
        listing_id=item.listing_id,
        client_name=item.client_name,
        next_action=item.next_action,
        days_in_stage=days_in_stage,
        confidence_label=confidence_label(probability),
        at_risk=probability < 0.5,
        stage_updated_at=item.stage_updated_at.isoformat() if item.stage_updated_at else "",
        created_at=item.created_at.isoformat() if item.created_at else "",
        updated_at=item.updated_at.isoformat() if item.updated_at else None,
    )


@router.post("/generate", response_model=ListingGenerateResponse)
def generate_listing(
    request: ListingGenerateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    mls_description, social_version, luxury_version, compliance_notes, verification_checklist = generate_listing_copy(request)
    listing_data = {
        "team_id": current_user.team_id,
        "address": request.address,
        "price": request.price,
        "property_type": request.property_type,
        "bedrooms": request.bedrooms,
        "bathrooms": request.bathrooms,
        "square_feet": request.square_feet,
        "city": request.city,
        "neighborhood": request.neighborhood,
        "status": request.status,
        "image_url": request.image_url or (request.gallery_images[0] if request.gallery_images else ""),
        "gallery_images": request.gallery_images or ([request.image_url] if request.image_url else []),
        "monthly_views": 0,
        "lead_count": 0,
        "estimated_revenue": 0,
        "description": mls_description,
        "notes": request.notes,
        "lot_size_sqft": request.lot_size_sqft,
        "features": request.features or [],
        "upgrades": request.upgrades or [],
        "neighborhood_highlights": request.neighborhood_highlights or [],
        "hoa_information": request.hoa_information,
        "tone": request.tone,
        "mls_description": mls_description,
        "social_version": social_version,
        "luxury_version": luxury_version,
    }
    db_listing = create_listing(db, listing_data)
    response = ListingGenerateResponse(
        id=db_listing.id,
        headline=f"{request.bedrooms}BR {request.city} listing at ${request.price:,.0f}",
        mls_description=mls_description,
        social_version=social_version,
        luxury_version=luxury_version,
        compliance_notes=compliance_notes,
        verification_checklist=verification_checklist,
    )
    save_generation_history("listing", request.model_dump(), response.model_dump())
    return response


@router.post("/", response_model=ListingDetailResponse)
def create_listing_route(
    request: ListingCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    listing_payload = request.model_dump()
    listing_payload["team_id"] = current_user.team_id
    listing = create_listing(db, listing_payload)
    return get_listing_route(listing.id, db, current_user=current_user)


@router.post("/drafts/from-images", response_model=ListingDraftResponse)
def generate_listing_draft_from_images(request: ListingDraftRequest, http_request: Request):
    public_base_url = str(http_request.base_url).rstrip("/")
    image_urls = save_listing_images(request.images, public_base_url)
    response = build_listing_draft(request, image_urls)
    save_generation_history("listing_draft", request.model_dump(exclude={"images"}), response.model_dump())
    return response


@router.post("/drafts/commit", response_model=ListingGenerateResponse)
def commit_listing_draft(
    request: ListingDraftCommitRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    generate_request = ListingGenerateRequest(
        address=request.address,
        price=request.price,
        property_type=request.property_type,
        bedrooms=request.bedrooms,
        bathrooms=request.bathrooms,
        square_feet=request.square_feet,
        city=request.city,
        neighborhood=request.neighborhood,
        neighborhood_highlights=request.neighborhood_highlights or [request.neighborhood],
        upgrades=request.upgrades or request.features or ["Updated presentation"],
        hoa_information=request.hoa_information,
        features=request.features,
        tone=request.tone,
        status=request.status,
        image_url=request.image_urls[0] if request.image_urls else "",
        gallery_images=request.image_urls,
        lot_size_sqft=request.lot_size_sqft,
    )
    return generate_listing(generate_request, db, current_user=current_user)


@router.get("/", response_model=list[ListingCardResponse])
def list_listings(
    db: Session = Depends(get_db),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    min_price: int | None = Query(default=None),
    max_price: int | None = Query(default=None),
    min_beds: int | None = Query(default=None),
    min_baths: float | None = Query(default=None),
    city: str | None = Query(default=None),
    current_user=Depends(require_current_user),
):
    query = _team_listings_query(db, team_id=current_user.team_id)
    if status:
        query = query.filter(Listing.status == status)
    if city:
        query = query.filter(Listing.city.ilike(f"%{city.strip()}%"))
    if min_price is not None:
        query = query.filter(Listing.price >= min_price)
    if max_price is not None:
        query = query.filter(Listing.price <= max_price)
    if min_beds is not None:
        query = query.filter(Listing.bedrooms >= min_beds)
    if min_baths is not None:
        query = query.filter(Listing.bathrooms >= min_baths)
    if search:
        like_term = f"%{search.strip()}%"
        query = query.filter(
            (Listing.address.ilike(like_term))
            | (Listing.city.ilike(like_term))
            | (Listing.neighborhood.ilike(like_term))
            | (Listing.property_type.ilike(like_term))
        )

    listings = query.order_by(Listing.created_at.desc()).all()
    for listing in listings:
        listing.computed_insights, listing.computed_tags = compute_listing_insights(listing, listings)
    return [_serialize_listing_card(listing) for listing in listings]


@router.get("/{listing_id}", response_model=ListingDetailResponse)
def get_listing_route(listing_id: str | int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    listing_id_str = str(listing_id)
    if not listing_id_str.isdigit():
        raise HTTPException(status_code=404, detail="Listing not found (numeric ID required)")
    
    numeric_id = int(listing_id_str)
    listing = get_listing_by_id(db, numeric_id, team_id=current_user.team_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    team_listings = get_all_listings(db, team_id=current_user.team_id)
    insights, tags = compute_listing_insights(listing, team_listings)
    listing_payload = _serialize_listing_card(listing).model_dump()
    listing_payload["tags"] = tags
    listing_payload["insights"] = insights
    return ListingDetailResponse(
        **listing_payload,
        notes=listing.notes,
        lot_size_sqft=listing.lot_size_sqft,
        features=listing.features or [],
        upgrades=listing.upgrades or [],
        neighborhood_highlights=listing.neighborhood_highlights or [],
        hoa_information=listing.hoa_information,
        tone=listing.tone,
        mls_description=listing.mls_description,
        social_version=listing.social_version,
        luxury_version=listing.luxury_version,
        gallery_images=listing.gallery_images or ([listing.image_url] if listing.image_url else []),
        generated_assets=_build_generated_assets(listing),
    )


@router.get("/{listing_id}/insights", response_model=list[InsightResponse])
def get_listing_insights_route(listing_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    if not listing_id.isdigit():
        raise HTTPException(status_code=404, detail="Listing insights unavailable for non-numeric ID")
        
    numeric_id = int(listing_id)
    listing = get_listing_by_id(db, numeric_id, team_id=current_user.team_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    insights, _tags = compute_listing_insights(listing, get_all_listings(db, team_id=current_user.team_id))
    return insights


@router.post("/{listing_id}/generate-kit", response_model=list[GeneratedMessageResponse])
def generate_listing_kit_route(listing_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    if not listing_id.isdigit():
        raise HTTPException(status_code=400, detail="Cannot generate kit for non-numeric ID")
        
    numeric_id = int(listing_id)
    listing = get_listing_by_id(db, numeric_id, team_id=current_user.team_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    assets = _build_generated_assets(listing)
    listing.generated_assets = [asset.model_dump() for asset in assets]
    db.commit()
    db.refresh(listing)
    return assets


@router.get("/{listing_id}/generated-assets", response_model=list[GeneratedMessageResponse])
def get_listing_generated_assets_route(listing_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    if not listing_id.isdigit():
        return []
        
    numeric_id = int(listing_id)
    listing = get_listing_by_id(db, numeric_id, team_id=current_user.team_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return _build_generated_assets(listing)


@router.get("/feed/opportunities", response_model=list[OpportunityResponse])
def get_listing_opportunities_route(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    listings = get_all_listings(db, team_id=current_user.team_id)
    leads = db.query(Lead).filter(Lead.team_id == current_user.team_id).all()
    return build_opportunities(listings=listings, leads=leads)


@router.get("/{listing_id}/relationships")
def get_listing_relationships_route(listing_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    if not listing_id.isdigit():
        return {"leads": [], "tasks": [], "pipeline_items": []}
        
    numeric_id = int(listing_id)
    listing = get_listing_by_id(db, numeric_id, team_id=current_user.team_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    leads = (
        db.query(Lead)
        .filter(Lead.team_id == current_user.team_id, Lead.property_address == listing.address)
        .order_by(Lead.created_at.desc())
        .all()
    )
    tasks = (
        db.query(Task)
        .filter(
            Task.team_id == current_user.team_id,
            Task.related_entity_type == "listing",
            Task.related_entity_id == listing.id,
        )
        .order_by(Task.due_date.asc())
        .all()
    )
    pipeline_items = (
        db.query(PipelineItem)
        .filter(PipelineItem.team_id == current_user.team_id, PipelineItem.listing_id == listing.id)
        .order_by(PipelineItem.updated_at.desc())
        .all()
    )
    return {
        "leads": [_serialize_lead(lead).model_dump() for lead in leads],
        "tasks": [_serialize_task(task).model_dump() for task in tasks],
        "pipeline_items": [_serialize_pipeline(item).model_dump() for item in pipeline_items],
    }


@router.put("/{listing_id}", response_model=ListingDetailResponse)
def update_listing_route(
    listing_id: str,
    request: ListingUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    if not listing_id.isdigit():
        raise HTTPException(status_code=400, detail="Cannot update non-numeric ID")
        
    numeric_id = int(listing_id)
    result = update_listing(db, numeric_id, request.model_dump(exclude_none=True), team_id=current_user.team_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return get_listing_route(listing_id, db, current_user=current_user)
