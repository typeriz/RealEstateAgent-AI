from app.schemas.investments import (
    InvestmentAnalysisRequest,
    InvestmentAnalysisResponse,
    InvestmentAnalysisResults,
)


def calculate_monthly_mortgage(principal: float, annual_rate: float, years: int) -> float:
    if principal <= 0:
        return 0.0

    months = years * 12
    if months <= 0:
        return 0.0

    if annual_rate <= 0:
        return principal / months

    monthly_rate = annual_rate / 12 / 100
    return principal * (monthly_rate * (1 + monthly_rate) ** months) / ((1 + monthly_rate) ** months - 1)


def calculate_investment_metrics(request: InvestmentAnalysisRequest) -> InvestmentAnalysisResponse:
    gross_annual_rent = request.rent_estimate * 12
    annual_expenses = request.expenses * 12
    net_operating_income = gross_annual_rent - annual_expenses

    loan_principal = max(request.property_price - request.financing_terms.down_payment, 0)
    monthly_mortgage = calculate_monthly_mortgage(
        principal=loan_principal,
        annual_rate=request.financing_terms.interest_rate,
        years=request.financing_terms.loan_term,
    )

    monthly_cash_flow = request.rent_estimate - request.expenses - monthly_mortgage
    annual_cash_flow = monthly_cash_flow * 12

    cap_rate = (net_operating_income / request.property_price) * 100 if request.property_price > 0 else 0.0
    cash_on_cash_return = (
        (annual_cash_flow / request.financing_terms.down_payment) * 100
        if request.financing_terms.down_payment > 0
        else 0.0
    )
    roi = (annual_cash_flow / request.property_price) * 100 if request.property_price > 0 else 0.0

    if monthly_cash_flow > 500 and cap_rate >= 6:
        summary = 'This property appears to generate healthy monthly cash flow with a solid operating yield for a long-term investor.'
    elif monthly_cash_flow >= 0:
        summary = 'This property appears workable on paper, but the margin is tighter and deserves careful review of rent assumptions and expenses.'
    else:
        summary = 'This property appears negative on monthly cash flow at the current assumptions, so it may rely on appreciation or a different financing structure.'

    recommendations = [
        'Verify rent comps and vacancy assumptions before relying on the projected income.',
        'Review insurance, taxes, maintenance, and property management costs in detail.',
        'Stress-test the deal with higher expenses or lower rent to understand downside risk.',
    ]

    if monthly_cash_flow < 0:
        recommendations.append('Consider a larger down payment, lower purchase price, or improved financing terms to reduce negative cash flow.')
    if cap_rate < 5:
        recommendations.append('Compare this cap rate against similar properties in the same submarket before moving forward.')

    return InvestmentAnalysisResponse(
        property_analysis=request,
        analysis_results=InvestmentAnalysisResults(
            cap_rate=round(cap_rate, 2),
            cash_flow=round(monthly_cash_flow, 2),
            cash_on_cash_return=round(cash_on_cash_return, 2),
            roi=round(roi, 2),
            monthly_mortgage_payment=round(monthly_mortgage, 2),
            net_operating_income=round(net_operating_income, 2),
        ),
        investment_summary=summary,
        recommendations=recommendations,
    )
