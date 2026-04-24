from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.models.listing import Listing


def get_listing_by_id(
    db: Session,
    listing_id: int,
    team_id: int | None = None,
    *,
    include_unscoped: bool = False,
) -> Listing | None:
    query = db.query(Listing).filter(Listing.id == listing_id)
    if team_id is not None:
        if include_unscoped:
            query = query.filter(or_(Listing.team_id == team_id, Listing.team_id.is_(None)))
        else:
            query = query.filter(Listing.team_id == team_id)
    return query.first()


def get_all_listings(db: Session, team_id: int | None = None) -> list[Listing]:
    query = db.query(Listing)
    if team_id is not None:
        query = query.filter(Listing.team_id == team_id)
    return query.order_by(Listing.created_at.desc()).all()


def create_listing(db: Session, listing_data: dict) -> Listing:
    listing = Listing(**listing_data)
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing


def update_listing(db: Session, listing_id: int, update_data: dict, team_id: int | None = None) -> Listing | None:
    listing = get_listing_by_id(db, listing_id, team_id=team_id)
    if listing is None:
        return None

    # Define allowed fields for updates
    allowed_fields = {
        'address', 'price', 'property_type', 'bedrooms', 'bathrooms',
        'square_feet', 'city', 'neighborhood', 'features', 'upgrades',
        'neighborhood_highlights', 'hoa_information', 'tone', 'mls_description',
        'social_version', 'luxury_version', 'status', 'image_url', 'gallery_images',
        'monthly_views', 'lead_count', 'estimated_revenue', 'description', 'notes',
        'lot_size_sqft', 'generated_assets'
    }

    # Validate and sanitize input data
    for key, value in update_data.items():
        # Skip any field that's not in our allowed list to prevent arbitrary code execution
        if key in allowed_fields:
            # Basic sanitization - ensure we don't allow dangerous attributes
            if hasattr(listing, key):
                setattr(listing, key, value)

    db.commit()
    db.refresh(listing)
    return listing


def delete_listing(db: Session, listing_id: int, team_id: int | None = None) -> bool:
    listing = get_listing_by_id(db, listing_id, team_id=team_id)
    if listing is None:
        return False

    db.delete(listing)
    db.commit()
    return True
