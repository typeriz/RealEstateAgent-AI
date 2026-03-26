from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


PlanType = Literal["free", "pro", "power_agent", "team_broker"]


class BillingPlanResponse(BaseModel):
    plan_type: PlanType
    label: str
    description: str
    price_label: str
    seat_price_label: str | None = None
    team_plan: bool
    features: list[str]
    limits: dict[str, int | None]
    highlighted: bool = False
    current: bool = False


class BillingUsageMeterResponse(BaseModel):
    metric_key: str
    label: str
    used: int
    limit: int | None = None
    remaining: int | None = None
    percent_used: int | None = None
    status: Literal["ok", "warning", "blocked", "unlimited"] = "ok"


class BillingInvoiceResponse(BaseModel):
    id: str
    amount_paid: float
    currency: str
    status: str
    hosted_invoice_url: str | None = None
    invoice_pdf: str | None = None
    created_at: str | None = None


class BillingFeatureAccessResponse(BaseModel):
    ai_assistant: bool
    smart_drafts: bool
    reply_suggestions: bool
    proactive_assistant: bool
    automation_center: bool
    automation_execution: bool
    sequences: bool
    team_control: bool
    approvals: bool


class BillingSubscriptionResponse(BaseModel):
    plan_type: PlanType
    plan_label: str
    status: str
    billing_interval: str
    seat_count: int
    next_billing_date: str | None = None
    cancel_at_period_end: bool = False
    stripe_customer_id: str | None = None
    stripe_subscription_id: str | None = None
    stripe_configured: bool = False
    checkout_enabled: bool = False
    portal_enabled: bool = False


class BillingOverviewResponse(BaseModel):
    team_id: int
    team_name: str
    subscription: BillingSubscriptionResponse
    feature_access: BillingFeatureAccessResponse
    usage: list[BillingUsageMeterResponse]
    plans: list[BillingPlanResponse]
    invoices: list[BillingInvoiceResponse]


class CheckoutSessionCreateRequest(BaseModel):
    plan_type: PlanType
    success_path: str = Field(default="/billing?checkout=success", min_length=1, max_length=255)
    cancel_path: str = Field(default="/billing?checkout=cancelled", min_length=1, max_length=255)


class CheckoutSessionResponse(BaseModel):
    url: str


class PortalSessionRequest(BaseModel):
    return_path: str = Field(default="/billing", min_length=1, max_length=255)
