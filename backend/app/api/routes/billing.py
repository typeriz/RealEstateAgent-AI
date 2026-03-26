from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.auth import require_current_user, require_roles
from app.core.database import get_db
from app.schemas.billing import (
    BillingOverviewResponse,
    CheckoutSessionCreateRequest,
    CheckoutSessionResponse,
    PortalSessionRequest,
)
from app.services.billing import (
    build_billing_overview,
    create_checkout_session,
    create_portal_session,
    handle_checkout_session_completed,
    handle_invoice_paid,
    handle_subscription_deleted,
    handle_subscription_event,
    parse_and_validate_webhook,
)


router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("/overview", response_model=BillingOverviewResponse)
def get_billing_overview(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    return BillingOverviewResponse(**build_billing_overview(db, current_user))


@router.post("/checkout-session", response_model=CheckoutSessionResponse)
def create_checkout_session_route(
    request: CheckoutSessionCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead", "agent")),
):
    url = create_checkout_session(
        db,
        current_user,
        plan_type=request.plan_type,
        success_path=request.success_path,
        cancel_path=request.cancel_path,
    )
    return CheckoutSessionResponse(url=url)


@router.post("/portal-session", response_model=CheckoutSessionResponse)
def create_portal_session_route(
    request: PortalSessionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead")),
):
    return CheckoutSessionResponse(url=create_portal_session(db, current_user, return_path=request.return_path))


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    payload = await request.body()
    event = parse_and_validate_webhook(payload, stripe_signature)
    event_type = str(getattr(event, "type", "") or event.get("type"))
    event_object = getattr(getattr(event, "data", None), "object", None) or event["data"]["object"]

    if event_type == "checkout.session.completed":
        handle_checkout_session_completed(db, event_object)
    elif event_type in {"customer.subscription.created", "customer.subscription.updated"}:
        handle_subscription_event(db, event_object)
    elif event_type == "customer.subscription.deleted":
        handle_subscription_deleted(db, event_object)
    elif event_type == "invoice.paid":
        handle_invoice_paid(db, event_object)
    elif event_type == "invoice.payment_failed":
        subscription = handle_invoice_paid(db, event_object)
        if subscription is not None:
            subscription.status = "past_due"
            db.commit()

    return {"received": True}
