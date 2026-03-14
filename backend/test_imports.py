from app.api.routes.investments import router
from app.schemas.investments import FinancingTerms, InvestmentAnalysisRequest, InvestmentAnalysisResponse
from app.services.investment_calculator import calculate_investment_metrics

print('✓ Investment routes imported successfully')
print('✓ Investment schemas imported successfully')
print('✓ Investment calculator imported successfully')
print(router)
print(FinancingTerms, InvestmentAnalysisRequest, InvestmentAnalysisResponse, calculate_investment_metrics)
