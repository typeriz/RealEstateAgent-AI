from pydantic import BaseModel, Field


class FinancingTerms(BaseModel):
    down_payment: int = Field(..., gt=0)
    loan_term: int = Field(..., gt=0)
    interest_rate: float = Field(..., ge=0)


class InvestmentAnalysisRequest(BaseModel):
    property_price: int = Field(..., gt=0)
    rent_estimate: int = Field(..., gt=0)
    expenses: int = Field(..., ge=0)
    financing_terms: FinancingTerms


class InvestmentAnalysisResults(BaseModel):
    cap_rate: float
    cash_flow: float
    cash_on_cash_return: float
    roi: float
    monthly_mortgage_payment: float
    net_operating_income: float


class InvestmentAnalysisResponse(BaseModel):
    id: int | None = None
    property_analysis: InvestmentAnalysisRequest
    analysis_results: InvestmentAnalysisResults
    investment_summary: str
    recommendations: list[str]

    model_config = {"from_attributes": True}
