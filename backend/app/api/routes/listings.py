from fastapi import APIRouter

from app.schemas.listings import ListingGenerateRequest, ListingGenerateResponse
from app.services.generator import generate_listing_copy
from app.db.history import save_generation_history

router = APIRouter(prefix="/listings", tags=["listings"])


@router.post("/generate", response_model=ListingGenerateResponse)
def generate_listing(request: ListingGenerateRequest) -> ListingGenerateResponse:
    mls_description, social_version, luxury_version, compliance_notes, verification_checklist = generate_listing_copy(request)
    response = ListingGenerateResponse(
        headline=f"{request.bedrooms}BR {request.city} listing at ${request.price:,.0f}",
        mls_description=mls_description,
        social_version=social_version,
        luxury_version=luxury_version,
        compliance_notes=compliance_notes,
        verification_checklist=verification_checklist,
    )
    
    # Save to history
    save_generation_history(
        kind="listing",
        input_data=request.dict(),
        output_data=response.dict()
    )
    
    return response
