from fastapi import APIRouter
from typing import List

from app.db.history import get_recent_history, get_generation_history
from app.schemas.history import GenerationHistoryEntry

router = APIRouter(prefix="/history", tags=["history"])


@router.get("/recent", response_model=List[GenerationHistoryEntry])
def get_recent_history_endpoint(limit: int = 10, kind: str | None = None, search: str | None = None):
    """Get recent generation history entries"""
    return get_recent_history(limit=limit, kind=kind, search=search)


@router.get("/listings", response_model=List[GenerationHistoryEntry])
def get_listing_history(limit: int = 50):
    """Get listing generation history"""
    return get_generation_history(kind="listing", limit=limit)


@router.get("/leads", response_model=List[GenerationHistoryEntry])
def get_lead_history(limit: int = 50):
    """Get lead reply generation history"""
    return get_generation_history(kind="lead", limit=limit)


@router.get("/investments", response_model=List[GenerationHistoryEntry])
def get_investment_history(limit: int = 50):
    """Get investment analysis history"""
    return get_generation_history(kind="investment", limit=limit)
