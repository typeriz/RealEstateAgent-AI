from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.db.models import User
from app.models.billing_customer import BillingCustomer
from app.models.subscription import Subscription
from app.models.team import Team
from app.models.usage_record import UsageRecord

try:
    import stripe  # type: ignore
except ImportError:  # pragma: no cover
    stripe = None


PLAN_FREE = "free"
PLAN_PRO = "pro"
PLAN_POWER_AGENT = "power_agent"
PLAN_TEAM_BROKER = "team_broker"

METRIC_AI_MESSAGES = "ai_messages"
METRIC_AUTO_MESSAGES = "auto_messages"
METRIC_LEADS_PROCESSED = "leads_processed"
METRIC_ACTIVE_SEQUENCES = "active_sequences"

FEATURE_LABELS = {
    "ai_assistant": "AI Assistant",
    "smart_drafts": "Smart Drafts",
    "reply_suggestions": "Reply Suggestions",
    "proactive_assistant": "Proactive Assistant",
    "automation_center": "Automation Center",
    "automation_execution": "Automation Execution",
    "sequences": "Sequences",
    "team_control": "Team Control Center",
    "approvals": "Broker Approval Workflows",
}

USAGE_LABELS = {
    METRIC_AI_MESSAGES: "AI Credits",
    METRIC_AUTO_MESSAGES: "Automated Messages",
    METRIC_LEADS_PROCESSED: "Leads Processed",
    METRIC_ACTIVE_SEQUENCES: "Active Sequences",
}


@dataclass(frozen=True)
class PlanDefinition:
    plan_type: str
    label: str
    description: str
    price_label: str
    team_plan: bool
    features: tuple[str, ...]
    limits: dict[str, int | None]
    seat_price_label: str | None = None
    highlighted: bool = False


PLAN_DEFINITIONS: dict[str, PlanDefinition] = {
    PLAN_FREE: PlanDefinition(
        plan_type=PLAN_FREE,
        label="Free",
        description="Core CRM with light AI support for testing the platform.",
        price_label="$0 / month",
        team_plan=False,
        features=("ai_assistant", "smart_drafts", "reply_suggestions"),
        limits={METRIC_AI_MESSAGES: 25, METRIC_AUTO_MESSAGES: 0, METRIC_LEADS_PROCESSED: 40, METRIC_ACTIVE_SEQUENCES: 0},
    ),
    PLAN_PRO: PlanDefinition(
        plan_type=PLAN_PRO,
        label="Pro",
        description="Single-agent plan with full assistant access and guided drafting.",
        price_label="$39 / month",
        team_plan=False,
        features=("ai_assistant", "smart_drafts", "reply_suggestions"),
        limits={METRIC_AI_MESSAGES: 250, METRIC_AUTO_MESSAGES: 0, METRIC_LEADS_PROCESSED: 250, METRIC_ACTIVE_SEQUENCES: 0},
    ),
    PLAN_POWER_AGENT: PlanDefinition(
        plan_type=PLAN_POWER_AGENT,
        label="Power Agent",
        description="Full automation, proactive workflows, and sequence execution for a solo agent.",
        price_label="$79 / month",
        team_plan=False,
        features=("ai_assistant", "smart_drafts", "reply_suggestions", "proactive_assistant", "automation_center", "automation_execution", "sequences"),
        limits={METRIC_AI_MESSAGES: 1000, METRIC_AUTO_MESSAGES: 500, METRIC_LEADS_PROCESSED: 1000, METRIC_ACTIVE_SEQUENCES: 200},
        highlighted=True,
    ),
    PLAN_TEAM_BROKER: PlanDefinition(
        plan_type=PLAN_TEAM_BROKER,
        label="Team / Broker",
        description="Broker control center, approvals, policy guardrails, and shared team billing.",
        price_label="$99 / month",
        seat_price_label="+ $25 / active seat",
        team_plan=True,
        features=("ai_assistant", "smart_drafts", "reply_suggestions", "proactive_assistant", "automation_center", "automation_execution", "sequences", "team_control", "approvals"),
        limits={METRIC_AI_MESSAGES: 4000, METRIC_AUTO_MESSAGES: 2500, METRIC_LEADS_PROCESSED: 5000, METRIC_ACTIVE_SEQUENCES: 2000},
    ),
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _start_of_month(now: datetime | None = None) -> datetime:
    current = now or _utc_now()
    return current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _end_of_month(start: datetime) -> datetime:
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


def stripe_is_configured() -> bool:
    return bool(stripe and settings.stripe_secret_key)


def _configure_stripe() -> None:
    if stripe:
        stripe.api_key = settings.stripe_secret_key


def _team_name(db: Session, team_id: int) -> str:
    team = db.query(Team).filter(Team.id == team_id).first()
    return team.name if team else f"Team {team_id}"


def get_plan_definition(plan_type: str) -> PlanDefinition:
    return PLAN_DEFINITIONS.get(plan_type, PLAN_DEFINITIONS[PLAN_FREE])


def count_active_seats(db: Session, team_id: int) -> int:
    count = db.query(User).filter(User.team_id == team_id, User.is_active.is_(True)).count()
    return max(count, 1)


def get_or_create_billing_customer(db: Session, team_id: int, *, email: str | None = None, name: str | None = None) -> BillingCustomer:
    customer = db.query(BillingCustomer).filter(BillingCustomer.team_id == team_id).first()
    if customer is None:
        customer = BillingCustomer(team_id=team_id, email=email, name=name)
        db.add(customer)
        db.commit()
        db.refresh(customer)
    else:
        changed = False
        if email and customer.email != email:
            customer.email = email
            changed = True
        if name and customer.name != name:
            customer.name = name
            changed = True
        if changed:
            db.commit()
    return customer


def get_or_create_subscription(db: Session, team_id: int) -> Subscription:
    subscription = db.query(Subscription).filter(Subscription.team_id == team_id).first()
    if subscription is None:
        start = _start_of_month()
        subscription = Subscription(
            team_id=team_id,
            plan_type=PLAN_FREE,
            status="active",
            billing_interval="month",
            seat_count=count_active_seats(db, team_id),
            current_period_start=start,
            current_period_end=_end_of_month(start),
            metadata_json={"source": "local_default"},
        )
        db.add(subscription)
        db.commit()
        db.refresh(subscription)
    else:
        desired_seats = count_active_seats(db, team_id)
        if subscription.seat_count != desired_seats:
            subscription.seat_count = desired_seats
            db.commit()
    return subscription


def initialize_team_billing(db: Session, team_id: int, *, plan_type: str = PLAN_FREE, status_value: str = "active") -> Subscription:
    subscription = get_or_create_subscription(db, team_id)
    subscription.plan_type = plan_type
    subscription.status = status_value
    subscription.seat_count = count_active_seats(db, team_id)
    db.commit()
    db.refresh(subscription)
    return subscription


def billing_status_allows_access(status_value: str) -> bool:
    return status_value in {"active", "trialing", "past_due"}


def get_feature_access(subscription: Subscription) -> dict[str, bool]:
    features = set(get_plan_definition(subscription.plan_type).features)
    return {feature: feature in features for feature in FEATURE_LABELS}


def get_usage_limit(subscription: Subscription, metric_key: str) -> int | None:
    return get_plan_definition(subscription.plan_type).limits.get(metric_key)


def get_or_create_usage_record(
    db: Session,
    team_id: int,
    metric_key: str,
    *,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> UsageRecord:
    start = period_start or _start_of_month()
    end = period_end or _end_of_month(start)
    record = (
        db.query(UsageRecord)
        .filter(
            UsageRecord.team_id == team_id,
            UsageRecord.metric_key == metric_key,
            UsageRecord.period_start == start,
            UsageRecord.period_end == end,
        )
        .first()
    )
    if record is None:
        record = UsageRecord(team_id=team_id, metric_key=metric_key, period_start=start, period_end=end, metadata_json={})
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


def get_usage_snapshot(db: Session, subscription: Subscription) -> list[dict[str, Any]]:
    usage: list[dict[str, Any]] = []
    for metric_key, label in USAGE_LABELS.items():
        limit = get_usage_limit(subscription, metric_key)
        record = get_or_create_usage_record(db, subscription.team_id, metric_key)
        remaining = None if limit is None else max(limit - record.used_count, 0)
        percent_used = None if limit in {None, 0} else min(int((record.used_count / limit) * 100), 100)
        if limit is None:
            status_value = "unlimited"
        elif limit == 0 or record.used_count >= limit:
            status_value = "blocked"
        elif percent_used is not None and percent_used >= 80:
            status_value = "warning"
        else:
            status_value = "ok"
        usage.append(
            {
                "metric_key": metric_key,
                "label": label,
                "used": int(record.used_count),
                "limit": limit,
                "remaining": remaining,
                "percent_used": percent_used,
                "status": status_value,
            }
        )
    return usage


def require_billing_feature(db: Session, current_user: AuthenticatedUser, feature_key: str) -> Subscription:
    subscription = get_or_create_subscription(db, current_user.team_id)
    if not billing_status_allows_access(subscription.status):
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Billing is not active for this team.")
    if not get_feature_access(subscription).get(feature_key, False):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"{FEATURE_LABELS.get(feature_key, 'This feature')} is not available on the current plan.",
        )
    return subscription


def require_billing_feature_for_team(db: Session, team_id: int, feature_key: str) -> Subscription:
    subscription = get_or_create_subscription(db, team_id)
    if not billing_status_allows_access(subscription.status):
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Billing is not active for this team.")
    if not get_feature_access(subscription).get(feature_key, False):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"{FEATURE_LABELS.get(feature_key, 'This feature')} is not available on the current plan.",
        )
    return subscription


def track_usage_and_enforce_limit(db: Session, team_id: int, metric_key: str, *, amount: int = 1) -> UsageRecord:
    subscription = get_or_create_subscription(db, team_id)
    limit = get_usage_limit(subscription, metric_key)
    record = get_or_create_usage_record(db, team_id, metric_key)
    if limit is not None and record.used_count + amount > limit:
        if record.hard_limit_reached_at is None:
            record.hard_limit_reached_at = _utc_now()
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"{USAGE_LABELS.get(metric_key, 'Usage')} limit reached for the current billing period.",
        )
    record.used_count += amount
    if limit is not None and limit > 0 and record.used_count >= int(limit * 0.8) and record.soft_limit_reached_at is None:
        record.soft_limit_reached_at = _utc_now()
    db.commit()
    db.refresh(record)
    return record


def list_local_invoices(subscription: Subscription) -> list[dict[str, Any]]:
    if subscription.plan_type == PLAN_FREE:
        return []
    amount = 0.0
    if subscription.plan_type == PLAN_PRO:
        amount = 39.0
    elif subscription.plan_type == PLAN_POWER_AGENT:
        amount = 79.0
    elif subscription.plan_type == PLAN_TEAM_BROKER:
        amount = 99.0 + max(subscription.seat_count, 1) * 25.0
    return [{
        "id": f"local-{subscription.team_id}-{subscription.plan_type}",
        "amount_paid": amount,
        "currency": "usd",
        "status": subscription.status,
        "hosted_invoice_url": None,
        "invoice_pdf": None,
        "created_at": subscription.current_period_start.isoformat() if subscription.current_period_start else None,
    }]


def _price_id_for_plan(plan_type: str) -> str | None:
    return {
        PLAN_PRO: settings.stripe_price_pro_monthly,
        PLAN_POWER_AGENT: settings.stripe_price_power_agent_monthly,
        PLAN_TEAM_BROKER: settings.stripe_price_team_base_monthly,
    }.get(plan_type)


def _seat_price_id() -> str | None:
    return settings.stripe_price_team_seat_monthly


def _subscription_period_from_unix(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except Exception:
        return None


def sync_subscription_record(
    db: Session,
    *,
    team_id: int,
    plan_type: str,
    status_value: str,
    stripe_customer_id: str | None,
    stripe_subscription_id: str | None,
    stripe_price_id: str | None,
    stripe_product_id: str | None,
    billing_interval: str = "month",
    seat_count: int | None = None,
    cancel_at_period_end: bool = False,
    current_period_start: datetime | None = None,
    current_period_end: datetime | None = None,
    metadata: dict[str, Any] | None = None,
) -> Subscription:
    customer = get_or_create_billing_customer(db, team_id)
    if stripe_customer_id:
        customer.stripe_customer_id = stripe_customer_id
        db.commit()
    subscription = get_or_create_subscription(db, team_id)
    subscription.billing_customer_id = customer.id
    subscription.plan_type = plan_type
    subscription.status = status_value
    subscription.stripe_subscription_id = stripe_subscription_id
    subscription.stripe_price_id = stripe_price_id
    subscription.stripe_product_id = stripe_product_id
    subscription.billing_interval = billing_interval or "month"
    subscription.seat_count = seat_count or count_active_seats(db, team_id)
    subscription.cancel_at_period_end = bool(cancel_at_period_end)
    subscription.current_period_start = current_period_start or subscription.current_period_start or _start_of_month()
    subscription.current_period_end = current_period_end or subscription.current_period_end or _end_of_month(subscription.current_period_start)
    subscription.metadata_json = metadata or subscription.metadata_json or {}
    db.commit()
    db.refresh(subscription)
    return subscription


def _subscription_from_stripe_payload(db: Session, stripe_subscription: Any, *, team_id: int | None = None) -> Subscription:
    metadata = dict(getattr(stripe_subscription, "metadata", {}) or {})
    resolved_team_id = team_id or int(metadata.get("team_id") or 0)
    if resolved_team_id <= 0:
        raise ValueError("Missing team id on Stripe subscription payload")
    items = list(getattr(getattr(stripe_subscription, "items", None), "data", []) or [])
    base_item = next((item for item in items if getattr(getattr(item, "price", None), "id", None) != settings.stripe_price_team_seat_monthly), items[0] if items else None)
    stripe_price = getattr(base_item, "price", None)
    price_id = getattr(stripe_price, "id", None)
    product_id = getattr(stripe_price, "product", None)
    seat_count = max(
        int(metadata.get("seat_count") or 0),
        max((int(getattr(item, "quantity", 0) or 0) for item in items if getattr(getattr(item, "price", None), "id", None) == settings.stripe_price_team_seat_monthly), default=0),
        count_active_seats(db, resolved_team_id),
    )
    return sync_subscription_record(
        db,
        team_id=resolved_team_id,
        plan_type=str(metadata.get("plan_type") or PLAN_FREE),
        status_value=str(getattr(stripe_subscription, "status", "active") or "active"),
        stripe_customer_id=str(getattr(stripe_subscription, "customer", "") or "") or None,
        stripe_subscription_id=str(getattr(stripe_subscription, "id", "") or "") or None,
        stripe_price_id=str(price_id or "") or None,
        stripe_product_id=str(product_id or "") or None,
        billing_interval=str(getattr(getattr(stripe_price, "recurring", None), "interval", "month") or "month"),
        seat_count=seat_count,
        cancel_at_period_end=bool(getattr(stripe_subscription, "cancel_at_period_end", False)),
        current_period_start=_subscription_period_from_unix(getattr(stripe_subscription, "current_period_start", None)),
        current_period_end=_subscription_period_from_unix(getattr(stripe_subscription, "current_period_end", None)),
        metadata=metadata,
    )


def create_checkout_session(db: Session, current_user: AuthenticatedUser, *, plan_type: str, success_path: str, cancel_path: str) -> str:
    if not stripe_is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Stripe billing is not configured.")
    if plan_type not in PLAN_DEFINITIONS or plan_type == PLAN_FREE:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="This plan cannot be purchased through checkout.")

    _configure_stripe()
    price_id = _price_id_for_plan(plan_type)
    if not price_id:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Price configuration is missing for this plan.")

    team_name = _team_name(db, current_user.team_id)
    customer = get_or_create_billing_customer(db, current_user.team_id, email=current_user.email, name=team_name)
    if not customer.stripe_customer_id:
        created_customer = stripe.Customer.create(email=current_user.email, name=team_name, metadata={"team_id": current_user.team_id})
        customer.stripe_customer_id = created_customer["id"]
        db.commit()

    line_items = [{"price": price_id, "quantity": 1}]
    seat_count = count_active_seats(db, current_user.team_id)
    if plan_type == PLAN_TEAM_BROKER:
        seat_price_id = _seat_price_id()
        if not seat_price_id:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Team seat pricing is not configured.")
        line_items.append({"price": seat_price_id, "quantity": seat_count})

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer=customer.stripe_customer_id,
        line_items=line_items,
        success_url=f"{settings.frontend_base_url}{success_path}",
        cancel_url=f"{settings.frontend_base_url}{cancel_path}",
        metadata={"team_id": str(current_user.team_id), "plan_type": plan_type, "seat_count": str(seat_count)},
        subscription_data={"metadata": {"team_id": str(current_user.team_id), "plan_type": plan_type, "seat_count": str(seat_count)}},
        allow_promotion_codes=True,
    )
    return str(session["url"])


def create_portal_session(db: Session, current_user: AuthenticatedUser, *, return_path: str) -> str:
    if not stripe_is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Stripe billing is not configured.")
    _configure_stripe()
    customer = get_or_create_billing_customer(db, current_user.team_id, email=current_user.email, name=_team_name(db, current_user.team_id))
    if not customer.stripe_customer_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No Stripe customer exists for this team yet.")
    session = stripe.billing_portal.Session.create(
        customer=customer.stripe_customer_id,
        return_url=f"{settings.frontend_base_url}{return_path}",
    )
    return str(session["url"])


def _stripe_invoice_list(customer_id: str) -> list[dict[str, Any]]:
    if not stripe_is_configured():
        return []
    _configure_stripe()
    invoices = stripe.Invoice.list(customer=customer_id, limit=8)
    return [
        {
            "id": str(invoice.get("id")),
            "amount_paid": float(invoice.get("amount_paid", 0) or 0) / 100,
            "currency": str(invoice.get("currency") or "usd"),
            "status": str(invoice.get("status") or "open"),
            "hosted_invoice_url": invoice.get("hosted_invoice_url"),
            "invoice_pdf": invoice.get("invoice_pdf"),
            "created_at": datetime.fromtimestamp(int(invoice.get("created", 0)), tz=timezone.utc).isoformat() if invoice.get("created") else None,
        }
        for invoice in invoices.auto_paging_iter()
    ]


def build_billing_overview(db: Session, current_user: AuthenticatedUser) -> dict[str, Any]:
    subscription = get_or_create_subscription(db, current_user.team_id)
    subscription.seat_count = count_active_seats(db, current_user.team_id)
    db.commit()
    customer = get_or_create_billing_customer(db, current_user.team_id, email=current_user.email, name=_team_name(db, current_user.team_id))
    invoices = _stripe_invoice_list(customer.stripe_customer_id) if customer.stripe_customer_id else list_local_invoices(subscription)
    return {
        "team_id": current_user.team_id,
        "team_name": current_user.team_name or _team_name(db, current_user.team_id),
        "subscription": {
            "plan_type": subscription.plan_type,
            "plan_label": get_plan_definition(subscription.plan_type).label,
            "status": subscription.status,
            "billing_interval": subscription.billing_interval,
            "seat_count": subscription.seat_count,
            "next_billing_date": subscription.current_period_end.isoformat() if subscription.current_period_end else None,
            "cancel_at_period_end": bool(subscription.cancel_at_period_end),
            "stripe_customer_id": customer.stripe_customer_id,
            "stripe_subscription_id": subscription.stripe_subscription_id,
            "stripe_configured": stripe_is_configured(),
            "checkout_enabled": stripe_is_configured(),
            "portal_enabled": stripe_is_configured() and bool(customer.stripe_customer_id),
        },
        "feature_access": get_feature_access(subscription),
        "usage": get_usage_snapshot(db, subscription),
        "plans": [
            {
                "plan_type": definition.plan_type,
                "label": definition.label,
                "description": definition.description,
                "price_label": definition.price_label,
                "seat_price_label": definition.seat_price_label,
                "team_plan": definition.team_plan,
                "features": [FEATURE_LABELS[item] for item in definition.features],
                "limits": definition.limits,
                "highlighted": definition.highlighted,
                "current": definition.plan_type == subscription.plan_type,
            }
            for definition in PLAN_DEFINITIONS.values()
        ],
        "invoices": invoices,
    }


def handle_checkout_session_completed(db: Session, checkout_session: Any) -> Subscription:
    if not stripe_is_configured():
        raise ValueError("Stripe is not configured")
    _configure_stripe()
    metadata = dict(getattr(checkout_session, "metadata", {}) or {})
    team_id = int(metadata.get("team_id") or 0)
    subscription_id = str(getattr(checkout_session, "subscription", "") or "")
    if team_id <= 0 or not subscription_id:
        raise ValueError("Checkout payload missing team or subscription")
    stripe_subscription = stripe.Subscription.retrieve(subscription_id, expand=["items.data.price"])
    return _subscription_from_stripe_payload(db, stripe_subscription, team_id=team_id)


def handle_subscription_event(db: Session, subscription_payload: Any) -> Subscription:
    return _subscription_from_stripe_payload(db, subscription_payload)


def handle_subscription_deleted(db: Session, subscription_payload: Any) -> Subscription:
    subscription = _subscription_from_stripe_payload(db, subscription_payload)
    subscription.status = "canceled"
    db.commit()
    db.refresh(subscription)
    return subscription


def handle_invoice_paid(db: Session, invoice_payload: Any) -> Subscription | None:
    subscription_id = str(getattr(invoice_payload, "subscription", "") or "")
    if not subscription_id:
        return None
    subscription = db.query(Subscription).filter(Subscription.stripe_subscription_id == subscription_id).first()
    if subscription is None:
        return None
    period_start = _subscription_period_from_unix(getattr(invoice_payload, "period_start", None)) or _start_of_month()
    period_end = _subscription_period_from_unix(getattr(invoice_payload, "period_end", None)) or _end_of_month(period_start)
    subscription.status = "active"
    subscription.current_period_start = period_start
    subscription.current_period_end = period_end
    db.commit()
    for metric_key in USAGE_LABELS:
        record = get_or_create_usage_record(db, subscription.team_id, metric_key, period_start=period_start, period_end=period_end)
        if record.used_count != 0:
            record.used_count = 0
            record.soft_limit_reached_at = None
            record.hard_limit_reached_at = None
    db.commit()
    db.refresh(subscription)
    return subscription


def parse_and_validate_webhook(payload: bytes, signature: str | None) -> Any:
    if not stripe_is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Stripe billing is not configured.")
    _configure_stripe()
    if settings.stripe_webhook_secret and signature:
        try:
            return stripe.Webhook.construct_event(payload=payload, sig_header=signature, secret=settings.stripe_webhook_secret)
        except Exception as exc:  # pragma: no cover
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Stripe webhook signature.") from exc
    return stripe.Event.construct_from(json.loads(payload.decode("utf-8")), stripe.api_key)
