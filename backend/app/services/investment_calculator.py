from app.schemas.investments import InvestmentAnalysisRequest, InvestmentAnalysisResponse
from math import floor


def calculate_monthly_mortgage(principal: float, annual_rate: float, years: int) -> float:
    """Calculate monthly mortgage payment"""
    if annual_rate == 0 or years == 0:
        return principal / (years * 12)
    
    monthly_rate = annual_rate / 12 / 100
    months = years * 12
    
    # Mortgage payment formula: P * [r(1+r)^n] / [(1+r)^n - 1]
    if monthly_rate > 0:
        monthly_payment = principal * (monthly_rate * (1 + monthly_rate) ** months) / ((1 + monthly_rate) ** months - 1)
    else:
        monthly_payment = principal / months
    
    return monthly_payment


def calculate_investment_metrics(request: InvestmentAnalysisRequest) -> InvestmentAnalysisResponse:
    """Calculate investment metrics for a property"""
    
    # Calculate gross annual rent
    gross_annual_rent = request.rent_estimate * 12
    
    # Calculate cap rate (gross rent yield)
    cap_rate = (gross_annual_rent / request.property_price) * 100
    
    # Calculate annual expenses
    annual_expenses = request.expenses * 12
    
    # Calculate monthly cash flow
    monthly_mortgage = calculate_monthly_mortgage(
        principal=request.property_price - request.financing_terms.down_payment,
        annual_rate=request.financing_terms.interest_rate,
        years=request.financing_terms.loan_term
    )
    
    monthly_cash_flow = request.rent_estimate - request.expenses - monthly_mortgage
    
    # Calculate cash-on-cash return (annual cash flow / total cash invested)
    annual_cash_flow = monthly_cash_flow * 12
    cash_on_cash_return = (annual_cash_flow / request.financing_terms.down_payment) * 100 if request.financing_terms.down_payment > 0 else 0
    
    # Calculate ROI (total return on investment)
    total_investment = request.property_price
    roi = (annual_cash_flow / total_investment) * 100 if total_investment > 0 else 0
    
    # Generate investment summary
    if cap_rate >= 8.0:
        summary = "This property offers a strong return on investment with a high cap rate, indicating good value for investors seeking steady income."
    elif cap_rate >= 5.0:
        summary = "This property offers a solid return on investment with a moderate cap rate and reasonable cash flow."
    else:
        summary = "This property has a lower cap rate which may indicate higher risk or a more competitive market. Consider the overall investment strategy."
    
    # Generate recommendations
    recommendations = [
        f"Monitor local rental demand trends in {request.property_price} price range",
        "Plan for annual maintenance costs (typically 1-3% of property value)",
        "Consider refinancing after 2 years to take advantage of improved market conditions"
    ]
    
    if request.expenses > 500:
        recommendations.append("Review expense breakdown to identify potential cost savings")
    
    if monthly_cash_flow < 0:
        recommendations.append("This property may have negative cash flow - ensure you can cover the shortfall")
    
    # Return results
    analysis_results = {
        "cap_rate": round(cap_rate, 2),
        "cash_flow": round(monthly_cash_flow, 2),
        "cash_on_cash_return": round(cash_on_cash_return, 2),
        "roi": round(roi, 2)
    }
    
    return InvestmentAnalysisResponse(
        property_analysis=request,
        analysis_results=analysis_results,
        investment_summary=summary,
        recommendations=recommendations
    )