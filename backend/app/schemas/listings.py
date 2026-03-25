from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.generated_messages import GeneratedMessageResponse
from app.schemas.insights import InsightResponse

ListingStatus = Literal["available", "pending", "sold"]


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
    status: ListingStatus = "available"
    image_url: str | None = None
    gallery_images: list[str] = Field(default_factory=list)
    notes: str | None = None
    lot_size_sqft: int | None = Field(default=None, ge=100)


class ListingGenerateResponse(BaseModel):
    id: int | None = None
    headline: str
    mls_description: str
    social_version: str
    luxury_version: str | None = None
    compliance_notes: list[str]
    verification_checklist: list[str]


class ListingImagePayload(BaseModel):
    filename: str
    content_type: str
    data_url: str = Field(..., min_length=32)


class ListingDraftFacts(BaseModel):
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: float | None = Field(default=None, ge=0)
    square_feet: int | None = Field(default=None, ge=100)
    lot_size_sqft: int | None = Field(default=None, ge=100)
    property_type: str
    features: list[str] = Field(default_factory=list)
    upgrades: list[str] = Field(default_factory=list)
    neighborhood_highlights: list[str] = Field(default_factory=list)
    confidence_summary: str


class ListingDraftRequest(BaseModel):
    address: str = Field(..., min_length=5)
    city: str = Field(..., min_length=2)
    neighborhood: str = Field(default="Market area")
    price: int = Field(..., gt=0)
    property_type: str = Field(default="Single-family home")
    hoa_information: str = Field(default="Not provided")
    tone: str = Field(default="modern, confident, warm")
    broker_notes: str = Field(default="")
    target_platforms: list[str] = Field(default_factory=lambda: ["mls", "zillow", "redfin"])
    images: list[ListingImagePayload] = Field(..., min_length=1, max_length=8)
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: float | None = Field(default=None, ge=0)
    square_feet: int | None = Field(default=None, ge=100)
    lot_size_sqft: int | None = Field(default=None, ge=100)


class ListingDraftResponse(BaseModel):
    headline: str
    facts: ListingDraftFacts
    mls_description: str
    zillow_description: str
    redfin_description: str
    social_version: str
    luxury_version: str | None = None
    compliance_notes: list[str]
    verification_checklist: list[str]
    image_urls: list[str] = Field(default_factory=list)


class ListingDraftCommitRequest(BaseModel):
    address: str = Field(..., min_length=5)
    city: str = Field(..., min_length=2)
    neighborhood: str = Field(..., min_length=2)
    price: int = Field(..., gt=0)
    property_type: str
    bedrooms: int = Field(..., ge=0)
    bathrooms: float = Field(..., ge=0)
    square_feet: int = Field(..., ge=100)
    lot_size_sqft: int | None = Field(default=None, ge=100)
    hoa_information: str = Field(default="Not provided")
    tone: str = Field(default="modern, confident, warm")
    status: ListingStatus = "available"
    image_urls: list[str] = Field(default_factory=list)
    features: list[str] = Field(default_factory=list)
    upgrades: list[str] = Field(default_factory=list)
    neighborhood_highlights: list[str] = Field(default_factory=list)
    mls_description: str = Field(..., min_length=20)
    social_version: str = Field(..., min_length=10)
    luxury_version: str | None = None


class ListingCardResponse(BaseModel):
    id: int
    image: str
    price: int
    address: str
    beds: int
    baths: float
    sqft: int
    status: ListingStatus
    city: str
    neighborhood: str
    views: int
    leads: int
    revenue: int
    description: str | None = None
    property_type: str
    tags: list[str] = Field(default_factory=list)
    insights: list[InsightResponse] = Field(default_factory=list)
    created_at: datetime | None = None

    @field_validator("image", mode="before")
    @classmethod
    def normalize_image(cls, value: str | None) -> str:
        return value or ""


class ListingDetailResponse(ListingCardResponse):
    notes: str | None = None
    lot_size_sqft: int | None = None
    features: list[str] = Field(default_factory=list)
    upgrades: list[str] = Field(default_factory=list)
    neighborhood_highlights: list[str] = Field(default_factory=list)
    hoa_information: str
    tone: str
    mls_description: str | None = None
    social_version: str | None = None
    luxury_version: str | None = None
    gallery_images: list[str] = Field(default_factory=list)
    generated_assets: list[GeneratedMessageResponse] = Field(default_factory=list)


class ListingCreateRequest(BaseModel):
    address: str = Field(..., min_length=5)
    price: int = Field(..., gt=0)
    property_type: str
    bedrooms: int = Field(..., ge=0)
    bathrooms: float = Field(..., ge=0)
    square_feet: int = Field(..., ge=100)
    city: str
    neighborhood: str
    status: ListingStatus = "available"
    image_url: str | None = None
    gallery_images: list[str] = Field(default_factory=list)
    notes: str | None = None
    lot_size_sqft: int | None = Field(default=None, ge=100)
    description: str | None = None
    features: list[str] = Field(default_factory=list)
    upgrades: list[str] = Field(default_factory=list)
    neighborhood_highlights: list[str] = Field(default_factory=list)
    hoa_information: str = "Not provided"
    tone: str = "modern, confident, warm"
    monthly_views: int = 0
    lead_count: int = 0
    estimated_revenue: int = 0
    mls_description: str | None = None
    social_version: str | None = None
    luxury_version: str | None = None


class ListingUpdateRequest(BaseModel):
    address: str | None = Field(default=None, min_length=5)
    price: int | None = Field(default=None, gt=0)
    property_type: str | None = None
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: float | None = Field(default=None, ge=0)
    square_feet: int | None = Field(default=None, ge=100)
    city: str | None = None
    neighborhood: str | None = None
    status: ListingStatus | None = None
    image_url: str | None = None
    gallery_images: list[str] | None = None
    notes: str | None = None
    lot_size_sqft: int | None = Field(default=None, ge=100)
    description: str | None = None
    features: list[str] | None = None
    upgrades: list[str] | None = None
    neighborhood_highlights: list[str] | None = None
    hoa_information: str | None = None
    tone: str | None = None
    monthly_views: int | None = Field(default=None, ge=0)
    lead_count: int | None = Field(default=None, ge=0)
    estimated_revenue: int | None = Field(default=None, ge=0)
    mls_description: str | None = None
    social_version: str | None = None
    luxury_version: str | None = None
