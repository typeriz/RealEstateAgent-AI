from pydantic import BaseModel, Field
from typing import Optional


class FinancingTerms(BaseModel):
    down_payment: int = Field(..., gt=0)
    loan_term: int = Field(..., gt=0)
    interest_rate: float = Field(..., gt=0)


class InvestmentAnalysisRequest(BaseModel):
    property_price: int = Field(..., gt=0)
    rent_estimate: int = Field(..., gt=0)
    expenses: int = Field(..., ge=0)
    financing_terms: FinancingTerms


class InvestmentAnalysisResponse(BaseModel):
    property_analysis: InvestmentAnalysisRequest
    analysis_results: dict[str, float]
    investment_summary: str
    recommendations: list[str]