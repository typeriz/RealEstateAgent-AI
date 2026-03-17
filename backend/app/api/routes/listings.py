from fastapi import APIRouter, Depends, HTTPException, Security
from sqlalchemy.orm import Session
from typing import Optional

from app.schemas.listings import ListingGenerateRequest, ListingGenerateResponse
from app.services.generator import generate_listing_copy
from app.core.database import get_db
from app.db import create_listing, get_all_listings, update_listing
from app.core.security import get_current_user


router = APIRouter(prefix="/listings", tags=["listings"])


@router.post("/generate", response_model=ListingGenerateResponse)
def generate_listing(request: ListingGenerateRequest, db: Session = Depends(get_db)):
    """Generate listing copy and save to database."""
    mls_description, social_version, luxury_version, compliance_notes, verification_checklist = generate_listing_copy(request)

    # Save to database
    listing_data = {
        "address": request.address,
        "price": request.price,
        "property_type": request.property_type,
        "bedrooms": request.bedrooms,
        "bathrooms": request.bathrooms,
        "square_feet": request.square_feet,
        "city": request.city,
        "neighborhood": request.neighborhood,
        "features": request.features if request.features else [],
        "upgrades": request.upgrades if request.upgrades else [],
        "neighborhood_highlights": request.neighborhood_highlights if request.neighborhood_highlights else [],
        "hoa_information": request.hoa_information,
        "tone": request.tone if request.tone else "modern, confident, warm",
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

    return response


@router.get("/")
def list_listings(db: Session = Depends(get_db)):
    """Get all listings."""
    listings = get_all_listings(db)
    return listings


@router.put("/{listing_id}")
def update_listing_route(listing_id: int, updates: dict, db: Session = Depends(get_db), current_user: Optional[dict] = Security(get_current_user)):
    """Update a listing."""
    # TODO: Add proper authorization check - for now we'll allow all updates
    # In a real implementation, you would verify that the user has permission to update this listing
    result = update_listing(db, listing_id, updates)
    if result is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return result
