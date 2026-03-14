from app.schemas.investments import FinancingTerms, InvestmentAnalysisRequest
from app.services.investment_calculator import calculate_investment_metrics


request = InvestmentAnalysisRequest(
    property_price=500000,
    rent_estimate=3000,
    expenses=1200,
    financing_terms=FinancingTerms(
        down_payment=100000,
        loan_term=30,
        interest_rate=6.5,
    ),
)

result = calculate_investment_metrics(request)
print('Investment Analysis Results:')
print(f'Cap Rate: {result.analysis_results.cap_rate}%')
print(f'Monthly Cash Flow: ${result.analysis_results.cash_flow}')
print(f'Cash-on-Cash Return: {result.analysis_results.cash_on_cash_return}%')
print(f'ROI: {result.analysis_results.roi}%')
