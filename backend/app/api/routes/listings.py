from fastapi import APIRouter

from app.schemas.listings import ListingGenerateRequest, ListingGenerateResponse
from app.services.generator import generate_listing_copy

router = APIRouter(prefix="/listings", tags=["listings"])


@router.post("/generate", response_model=ListingGenerateResponse)
def generate_listing(request: ListingGenerateRequest) -> ListingGenerateResponse:
    mls_description, social_version, luxury_version, compliance_notes, verification_checklist = generate_listing_copy(request)
    return ListingGenerateResponse(
        headline=f"{request.bedrooms}BR {request.city} listing at ${request.price:,.0f}",
        mls_description=mls_description,
        social_version=social_version,
        luxury_version=luxury_version,
        compliance_notes=compliance_notes,
        verification_checklist=verification_checklist,
    )
