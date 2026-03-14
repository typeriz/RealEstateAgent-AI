from fastapi import APIRouter

from app.schemas.listings import ListingGenerateRequest, ListingGenerateResponse
from app.services.generator import generate_listing_copy

router = APIRouter(prefix="/listings", tags=["listings"])


@router.post("/generate", response_model=ListingGenerateResponse)
def generate_listing(request: ListingGenerateRequest) -> ListingGenerateResponse:
    description, compliance_notes = generate_listing_copy(request)
    return ListingGenerateResponse(
        headline=f"{request.bedrooms}BR {request.city} home with standout lifestyle appeal",
        description=description,
        compliance_notes=compliance_notes,
    )
