from fastapi import APIRouter

from app.schemas.investments import InvestmentAnalysisRequest, InvestmentAnalysisResponse
from app.services.investment_calculator import calculate_investment_metrics

router = APIRouter(prefix="/investments", tags=["investments"])


@router.post("/analyze", response_model=InvestmentAnalysisResponse)
def analyze_investment(request: InvestmentAnalysisRequest) -> InvestmentAnalysisResponse:
    return calculate_investment_metrics(request)