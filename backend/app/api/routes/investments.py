from fastapi import APIRouter, Depends, HTTPException, Security
from sqlalchemy.orm import Session
from typing import Optional

from app.schemas.investments import InvestmentAnalysisRequest, InvestmentAnalysisResponse, InvestmentAnalysisResults
from app.services.investment_calculator import calculate_investment_metrics
from app.core.database import get_db
from app.db import create_investment, get_all_investments, save_generation_history, update_investment
from app.core.auth import get_current_user


router = APIRouter(prefix="/investments", tags=["investments"])


@router.post("/analyze", response_model=InvestmentAnalysisResponse)
def analyze_investment(request: InvestmentAnalysisRequest, db: Session = Depends(get_db)):
    """Analyze investment and save to database."""
    result_data = calculate_investment_metrics(request)

    # Save to database
    investment_data = {
        "property_price": request.property_price,
        "rent_estimate": request.rent_estimate,
        "expenses": request.expenses,
        "down_payment": request.financing_terms.down_payment,
        "loan_term": request.financing_terms.loan_term,
        "interest_rate": request.financing_terms.interest_rate,
        "cap_rate": result_data.cap_rate,
        "cash_flow": result_data.cash_flow,
        "cash_on_cash_return": result_data.cash_on_cash_return,
        "roi": result_data.roi,
        "monthly_mortgage_payment": result_data.monthly_mortgage_payment,
        "net_operating_income": result_data.net_operating_income,
        "investment_summary": result_data.investment_summary,
        "recommendations": result_data.recommendations,
    }
    db_investment = create_investment(db, investment_data)

    response = {
        **result_data.model_dump(),
        "id": db_investment.id,
    }
    save_generation_history("investment", request.model_dump(), response)
    return response


@router.get("/")
def list_investments(db: Session = Depends(get_db)):
    """Get all investments."""
    investments = get_all_investments(db)
    return investments


@router.put("/{investment_id}")
def update_investment_route(investment_id: int, updates: dict, db: Session = Depends(get_db), current_user: Optional[dict] = Security(get_current_user)):
    """Update an investment."""
    # TODO: Add proper authorization check - for now we'll allow all updates
    # In a real implementation, you would verify that the user has permission to update this investment
    result = update_investment(db, investment_id, updates)
    if result is None:
        raise HTTPException(status_code=404, detail="Investment not found")
    return result
