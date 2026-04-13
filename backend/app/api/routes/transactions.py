from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.schemas.transaction_coordinator import TransactionsSummaryResponse
from app.services.transaction_coordinator import compute_transactions_dashboard_summary, serialize_transactions_dashboard_summary


router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("/summary", response_model=TransactionsSummaryResponse)
def get_transactions_summary_route(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    snapshot = compute_transactions_dashboard_summary(
        db,
        team_id=current_user.team_id,
        user_id=current_user.id,
        user_email=current_user.email,
        user_role=current_user.role,
    )
    return serialize_transactions_dashboard_summary(snapshot)
