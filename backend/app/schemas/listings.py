from pydantic import BaseModel, Field


class ListingGenerateRequest(BaseModel):
    property_type: str = Field(..., examples=["Single-family home"])
    bedrooms: int = Field(..., ge=0)
    bathrooms: float = Field(..., ge=0)
    square_feet: int = Field(..., ge=100)
    city: str
    neighborhood: str
    features: list[str] = Field(default_factory=list)
    tone: str = Field(default="modern, confident, warm")


class ListingGenerateResponse(BaseModel):
    headline: str
    description: str
    compliance_notes: list[str]
