from sqlalchemy import Column, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.sql import func
from .base import Base


class Listing(Base):
    __tablename__ = "listings"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    address = Column(String(255), nullable=False, index=True)
    price = Column(Integer, nullable=False)
    property_type = Column(String(100), nullable=False)
    bedrooms = Column(Integer, nullable=False)
    bathrooms = Column(Float, nullable=False)
    square_feet = Column(Integer, nullable=False)
    city = Column(String(100), nullable=False)
    neighborhood = Column(String(200), nullable=False)
    status = Column(String(32), nullable=False, default="available")
    image_url = Column(String(500), nullable=False, default="")
    monthly_views = Column(Integer, nullable=False, default=0)
    lead_count = Column(Integer, nullable=False, default=0)
    estimated_revenue = Column(Integer, nullable=False, default=0)
    description = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    lot_size_sqft = Column(Integer, nullable=True)

    # JSON columns for lists
    features = Column(JSON, default=list)
    upgrades = Column(JSON, default=list)
    neighborhood_highlights = Column(JSON, default=list)
    gallery_images = Column(JSON, default=list)

    # Text fields
    hoa_information = Column(Text, nullable=False)
    tone = Column(String(200), default="modern, confident, warm")

    # Generated content
    mls_description = Column(Text, nullable=True)
    social_version = Column(Text, nullable=True)
    luxury_version = Column(Text, nullable=True)
    generated_assets = Column(JSON, default=list)

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
