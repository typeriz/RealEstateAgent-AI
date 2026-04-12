from sqlalchemy import Column, DateTime, Float, Integer, JSON, Text
from sqlalchemy.sql import func
from .base import Base


class Investment(Base):
    __tablename__ = "investments"

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=True, index=True)
    owner_user_id = Column(Integer, nullable=True, index=True)

    # Property details (flattened from InvestmentAnalysisRequest)
    property_price = Column(Integer, nullable=False)
    rent_estimate = Column(Integer, nullable=False)
    expenses = Column(Integer, nullable=False)

    # Financing terms (flattened from FinancingTerms)
    down_payment = Column(Integer, nullable=False)
    loan_term = Column(Integer, nullable=False)
    interest_rate = Column(Float, nullable=False)

    # Calculated results (from InvestmentAnalysisResults)
    cap_rate = Column(Float, nullable=True)
    cash_flow = Column(Float, nullable=True)
    cash_on_cash_return = Column(Float, nullable=True)
    roi = Column(Float, nullable=True)
    monthly_mortgage_payment = Column(Float, nullable=True)
    net_operating_income = Column(Float, nullable=True)

    # Summary and recommendations
    investment_summary = Column(Text, nullable=True)
    recommendations = Column(JSON, default=list)

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
