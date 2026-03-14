from pydantic import BaseModel, Field


class ListingGenerateRequest(BaseModel):
    address: str = Field(..., min_length=5)
    price: int = Field(..., gt=0)
    property_type: str = Field(..., examples=["Single-family home"])
    bedrooms: int = Field(..., ge=0)
    bathrooms: float = Field(..., ge=0)
    square_feet: int = Field(..., ge=100)
    city: str
    neighborhood: str
    neighborhood_highlights: list[str] = Field(..., min_length=1)
    upgrades: list[str] = Field(..., min_length=1)
    hoa_information: str = Field(..., min_length=2)
    features: list[str] = Field(default_factory=list)
    tone: str = Field(default="modern, confident, warm")


class ListingGenerateResponse(BaseModel):
    headline: str
    mls_description: str
    social_version: str
    luxury_version: str | None = None
    compliance_notes: list[str]
    verification_checklist: list[str]
