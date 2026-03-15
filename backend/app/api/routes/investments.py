from fastapi import APIRouter

from app.schemas.investments import InvestmentAnalysisRequest, InvestmentAnalysisResponse
from app.services.investment_calculator import calculate_investment_metrics
from app.db.history import save_generation_history

router = APIRouter(prefix="/investments", tags=["investments"])


@router.post("/analyze", response_model=InvestmentAnalysisResponse)
def analyze_investment(request: InvestmentAnalysisRequest) -> InvestmentAnalysisResponse:
    response = calculate_investment_metrics(request)
    
    # Save to history
    save_generation_history(
        kind="investment",
        input_data=request.dict(),
        output_data=response.dict()
    )
    
    return response