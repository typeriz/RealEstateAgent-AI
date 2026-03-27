import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.schemas.assistant_intelligence import DailyIntelligenceBrief
from app.services.autopilot_service import build_daily_intelligence_brief

logger = logging.getLogger(__name__)

def generate_daily_intelligence_brief(
    db: Session,
    user_id: int | None = None,
    team_id: int | None = None,
) -> DailyIntelligenceBrief:
    """
    Computes the overarching daily operations brief using the Autopilot Engine.
    """
    return build_daily_intelligence_brief(db, user_id=user_id)
