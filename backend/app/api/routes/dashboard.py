from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db.notification_state import get_notification_state
from app.db.history import get_recent_history
from app.db.lead_interactions_dao import get_interactions_for_lead
from app.models.investment import Investment
from app.models.lead import Lead
from app.models.listing import Listing
from app.models.mls_opportunity import MlsOpportunity
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.schemas.dashboard import DashboardMetrics, DashboardStats, RecentActivityItem
from app.schemas.leads import LeadSummaryResponse
from app.schemas.listings import ListingCardResponse
from app.schemas.notifications import NotificationResponse
from app.schemas.pipeline import PipelineItemResponse
from app.schemas.recommendations import RecommendationResponse
from app.schemas.tasks import TaskResponse
from app.services.lead_scoring import compute_heat_score, compute_next_best_action, normalize_preferences
from app.services.mls_matching import evaluate_mls_watches, list_watch_history
from app.services.notifications import build_notifications
from app.services.pipeline_scoring import compute_probability, confidence_label
from app.services.proactive_assistant import build_proactive_recommendations
from app.services.property_insights import compute_listing_insights
from app.services.recommendation_state_service import apply_recommendation_state
from app.services.task_automation import ensure_lead_sla_tasks

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _apply_notification_state(notifications: list[NotificationResponse]) -> list[NotificationResponse]:
    state = get_notification_state()
    enriched: list[NotificationResponse] = []
    for notification in notifications:
        notification_state = state.get(notification.id, {})
        if notification_state.get("dismissed"):
            continue
        notification.read = bool(notification_state.get("read", False))
        if notification.read:
            notification.score = max(notification.score - 12.0, 0.0)
        enriched.append(notification)
    return enriched


def _team_watch_events(events: list[dict], leads: list[Lead]) -> list[dict]:
    team_lead_ids = {lead.id for lead in leads}
    filtered = []
    for event in events:
        lead_id = event.get("lead_id")
        if lead_id is None:
            filtered.append(event)
            continue
        try:
            if int(lead_id) in team_lead_ids:
                filtered.append(event)
        except (TypeError, ValueError):
            continue
    return filtered


def _serialize_listing(listing: Listing) -> ListingCardResponse:
    insights, tags = compute_listing_insights(listing, [listing])
    return ListingCardResponse(
        id=listing.id,
        image=listing.image_url or "",
        price=listing.price,
        address=listing.address,
        beds=listing.bedrooms,
        baths=listing.bathrooms,
        sqft=listing.square_feet,
        status=listing.status,
        city=listing.city,
        neighborhood=listing.neighborhood,
        views=listing.monthly_views,
        leads=listing.lead_count,
        revenue=listing.estimated_revenue,
        description=listing.description or listing.mls_description,
        property_type=listing.property_type,
        tags=tags,
        insights=insights,
        created_at=listing.created_at,
    )


def _serialize_lead(lead: Lead, *, interaction_count: int, has_pipeline_item: bool) -> LeadSummaryResponse:
    heat_score = compute_heat_score(
        stage=lead.status,
        last_contacted_at=lead.last_contacted_at,
        next_follow_up_at=lead.next_follow_up_at,
        interaction_count=interaction_count,
        has_pipeline_item=has_pipeline_item,
    )
    return LeadSummaryResponse(
        id=lead.id,
        name=lead.lead_name,
        phone=lead.phone,
        email=lead.email,
        budget=lead.budget,
        preferences=normalize_preferences(lead.preferences),
        stage=lead.status if lead.status in {"new", "contacted", "touring", "offer", "closed"} else "new",
        heat_score=heat_score,
        notes=lead.notes,
        property_address=lead.property_address,
        source=lead.source,
        last_contacted_at=lead.last_contacted_at.isoformat() if lead.last_contacted_at else None,
        next_follow_up_at=lead.next_follow_up_at.isoformat() if lead.next_follow_up_at else None,
        next_best_action=compute_next_best_action(
            name=lead.lead_name,
            stage=lead.status,
            next_follow_up_at=lead.next_follow_up_at,
            heat_score=heat_score,
        ),
        created_at=lead.created_at.isoformat() if lead.created_at else _utc_now().isoformat(),
    )


def _serialize_task(task: Task) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        title=task.title,
        due_date=task.due_date,
        priority=task.priority,
        status=task.status,
        review_state=task.review_state,
        recurring_rule=task.recurring_rule,
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        origin_type=task.origin_type,
        origin_id=task.origin_id,
        origin_title=task.origin_title,
        origin_action_path=task.origin_action_path,
        notes=task.notes,
        created_at=task.created_at.isoformat() if task.created_at else _utc_now().isoformat(),
        updated_at=task.updated_at.isoformat() if task.updated_at else None,
    )


def _serialize_pipeline(item: PipelineItem, *, lead_heat_score: str | None = None) -> PipelineItemResponse:
    stage_reference = _normalize_utc(item.stage_updated_at or item.updated_at or item.created_at) or _utc_now()
    days_in_stage = max((_utc_now() - stage_reference).days, 0)
    probability = compute_probability(
        stage=item.stage,
        days_in_stage=days_in_stage,
        has_next_action=bool(item.next_action),
        lead_heat_score=lead_heat_score,
        current_probability=item.probability,
    )
    return PipelineItemResponse(
        id=item.id,
        title=item.title,
        stage=item.stage,
        deal_value=item.deal_value,
        probability=probability,
        lead_id=item.lead_id,
        listing_id=item.listing_id,
        client_name=item.client_name,
        next_action=item.next_action,
        days_in_stage=days_in_stage,
        confidence_label=confidence_label(probability),
        at_risk=probability < 0.5,
        stage_updated_at=item.stage_updated_at.isoformat() if item.stage_updated_at else _utc_now().isoformat(),
        created_at=item.created_at.isoformat() if item.created_at else _utc_now().isoformat(),
        updated_at=item.updated_at.isoformat() if item.updated_at else None,
    )


@router.get("/recommendations", response_model=list[RecommendationResponse])
def get_dashboard_recommendations(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    listings = db.query(Listing).filter(Listing.team_id == current_user.team_id).order_by(Listing.created_at.desc()).all()
    leads = db.query(Lead).filter(Lead.team_id == current_user.team_id).order_by(Lead.created_at.desc()).all()
    tasks = db.query(Task).filter(Task.team_id == current_user.team_id).order_by(Task.due_date.asc()).all()
    ensure_lead_sla_tasks(db=db, leads=leads, tasks=tasks)
    tasks = db.query(Task).filter(Task.team_id == current_user.team_id).order_by(Task.due_date.asc()).all()
    pipeline_items = db.query(PipelineItem).filter(PipelineItem.team_id == current_user.team_id).order_by(PipelineItem.updated_at.desc()).all()
    mls_opportunities = db.query(MlsOpportunity).filter(MlsOpportunity.team_id == current_user.team_id).order_by(MlsOpportunity.updated_at.desc()).all()
    mls_watch_summaries = evaluate_mls_watches(leads=leads, db=db, tasks=tasks)

    lead_map = {lead.id: lead for lead in leads}
    for lead in leads:
        interactions = get_interactions_for_lead(db, lead.id)
        lead.computed_heat_score = compute_heat_score(
            stage=lead.status,
            last_contacted_at=lead.last_contacted_at,
            next_follow_up_at=lead.next_follow_up_at,
            interaction_count=len(interactions),
            has_pipeline_item=any(item.lead_id == lead.id for item in pipeline_items),
        )
        lead.computed_next_best_action = compute_next_best_action(
            name=lead.lead_name,
            stage=lead.status,
            next_follow_up_at=lead.next_follow_up_at,
            heat_score=lead.computed_heat_score,
        )
    for listing in listings:
        listing.computed_insights, listing.computed_tags = compute_listing_insights(listing, listings)
    for item in pipeline_items:
        lead_heat_score = lead_map[item.lead_id].computed_heat_score if item.lead_id in lead_map else None
        stage_reference = _normalize_utc(item.stage_updated_at or item.updated_at or item.created_at) or _utc_now()
        item.computed_probability = compute_probability(
            stage=item.stage,
            days_in_stage=max((_utc_now() - stage_reference).days, 0),
            has_next_action=bool(item.next_action),
            lead_heat_score=lead_heat_score,
            current_probability=item.probability,
        )

    watch_events = _team_watch_events(list_watch_history(), leads)
    notifications = _apply_notification_state(
        build_notifications(
            leads=leads,
            tasks=tasks,
            pipeline_items=pipeline_items,
            mls_opportunities=mls_opportunities,
            mls_watch_summaries=mls_watch_summaries,
            mls_watch_events=watch_events[:8],
        )
    )
    recommendations = build_proactive_recommendations(
        db,
        team_id=current_user.team_id,
        user_id=current_user.id,
        surface="dashboard",
        limit=8,
    )
    return apply_recommendation_state(recommendations)


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db), current_user=Depends(require_current_user)) -> DashboardStats:
    listings = db.query(Listing).filter(Listing.team_id == current_user.team_id).order_by(Listing.created_at.desc()).all()
    leads = db.query(Lead).filter(Lead.team_id == current_user.team_id).order_by(Lead.created_at.desc()).all()
    investments = (
        db.query(Investment)
        .filter(
            Investment.team_id == current_user.team_id,
            Investment.owner_user_id == current_user.id,
        )
        .order_by(Investment.created_at.desc())
        .all()
    )
    tasks = db.query(Task).filter(Task.team_id == current_user.team_id).order_by(Task.due_date.asc()).all()
    ensure_lead_sla_tasks(db=db, leads=leads, tasks=tasks)
    tasks = db.query(Task).filter(Task.team_id == current_user.team_id).order_by(Task.due_date.asc()).all()
    pipeline_items = db.query(PipelineItem).filter(PipelineItem.team_id == current_user.team_id).order_by(PipelineItem.updated_at.desc()).all()
    mls_opportunities = db.query(MlsOpportunity).filter(MlsOpportunity.team_id == current_user.team_id).order_by(MlsOpportunity.updated_at.desc()).all()
    recent_entries = get_recent_history(limit=8)
    mls_watch_summaries = evaluate_mls_watches(leads=leads, db=db, tasks=tasks)

    lead_map = {lead.id: lead for lead in leads}
    serialized_leads: list[LeadSummaryResponse] = []
    for lead in leads:
        interactions = get_interactions_for_lead(db, lead.id)
        has_pipeline_item = any(item.lead_id == lead.id for item in pipeline_items)
        serialized = _serialize_lead(lead, interaction_count=len(interactions), has_pipeline_item=has_pipeline_item)
        lead.computed_heat_score = serialized.heat_score
        lead.computed_next_best_action = serialized.next_best_action
        serialized_leads.append(serialized)

    serialized_pipeline: list[PipelineItemResponse] = []
    for item in pipeline_items:
        lead_heat_score = lead_map[item.lead_id].computed_heat_score if item.lead_id in lead_map else None
        serialized = _serialize_pipeline(item, lead_heat_score=lead_heat_score)
        item.computed_probability = serialized.probability
        serialized_pipeline.append(serialized)

    for listing in listings:
        listing.computed_insights, listing.computed_tags = compute_listing_insights(listing, listings)

    featured_listings = [_serialize_listing(item) for item in listings[:4]]
    recent_leads = serialized_leads[:5]
    hot_leads = [lead for lead in serialized_leads if lead.heat_score == "hot"][:4]
    due_today_tasks = [
        _serialize_task(item)
        for item in tasks
        if item.due_date and (_normalize_utc(item.due_date) or _utc_now()).date() == _utc_now().date() and item.status != "completed"
    ][:6]
    pipeline_snapshots = serialized_pipeline[:6]
    at_risk_deals = [item for item in serialized_pipeline if item.at_risk][:4]
    watch_events = _team_watch_events(list_watch_history(), leads)
    notifications = _apply_notification_state(
        build_notifications(
            leads=leads,
            tasks=tasks,
            pipeline_items=pipeline_items,
            mls_opportunities=mls_opportunities,
            mls_watch_summaries=mls_watch_summaries,
            mls_watch_events=watch_events[:8],
        )
    )
    recommendations = apply_recommendation_state(
        build_proactive_recommendations(
            db,
            team_id=current_user.team_id,
            user_id=current_user.id,
            surface="dashboard",
            limit=8,
        )
    )
    mls_buyer_matches = [match for summary in mls_watch_summaries for match in summary.top_matches][:4]

    recent_activity: list[RecentActivityItem] = []
    for listing in listings[:3]:
        recent_activity.append(
            RecentActivityItem(
                id=f"listing-{listing.id}",
                type="listing",
                title=f"Listing active: {listing.address}",
                description=f"{listing.status.title()} inventory in {listing.neighborhood}",
                created_at=listing.created_at.isoformat() if listing.created_at else _utc_now().isoformat(),
                related_entity_type="listing",
                related_entity_id=listing.id,
            )
        )
    for lead in leads[:3]:
        recent_activity.append(
            RecentActivityItem(
                id=f"lead-{lead.id}",
                type="lead",
                title=f"Lead stage: {lead.lead_name}",
                description=f"{lead.status.title()} for {lead.property_address or 'unassigned property'}",
                created_at=lead.created_at.isoformat() if lead.created_at else _utc_now().isoformat(),
                related_entity_type="lead",
                related_entity_id=lead.id,
            )
        )
    for task in due_today_tasks[:2]:
        recent_activity.append(
            RecentActivityItem(
                id=f"task-{task.id}",
                type="task",
                title=task.title,
                description=f"{task.priority.title()} priority task due today",
                created_at=task.created_at,
                related_entity_type=task.related_entity_type,
                related_entity_id=task.related_entity_id,
            )
        )
    recent_activity.sort(key=lambda item: item.created_at, reverse=True)

    total_views = sum(item.monthly_views or 0 for item in listings)
    estimated_revenue = sum(item.estimated_revenue or 0 for item in listings)
    sold_listings = len([item for item in listings if item.status == "sold"])
    pending_listings = len([item for item in listings if item.status == "pending"])
    active_listings = len([item for item in listings if item.status == "available"])
    new_leads = len([item for item in leads if item.status == "new"])
    pending_deals = len([item for item in pipeline_items if item.stage == "pending"])
    pipeline_value = sum(item.deal_value or 0 for item in pipeline_items if item.stage != "closed")

    fallback_days = [(_utc_now() - timedelta(days=index)).strftime("%b %d") for index in range(5, -1, -1)]
    day_counts = {day: 0 for day in fallback_days}
    for entry in recent_entries:
        try:
            label = datetime.fromisoformat(entry["created_at"]).strftime("%b %d")
            day_counts[label] = day_counts.get(label, 0) + 1
        except Exception:
            continue

    avg_cap_rate = round(sum(item.cap_rate or 0 for item in investments) / len(investments), 2) if investments else 0.0
    avg_cash_flow = round(sum(item.cash_flow or 0 for item in investments) / len(investments), 2) if investments else 0.0

    return DashboardStats(
        metrics=DashboardMetrics(
            active_listings=active_listings,
            new_leads=new_leads,
            pending_deals=pending_deals,
            pipeline_value=pipeline_value,
            tasks_due_today=len(due_today_tasks),
        ),
        featured_listings=featured_listings,
        recent_leads=recent_leads,
        hot_leads=hot_leads,
        due_today_tasks=due_today_tasks,
        pipeline_items=pipeline_snapshots,
        at_risk_deals=at_risk_deals,
        recent_activity=recent_activity[:8],
        recommendations=recommendations,
        notifications=notifications,
        mls_watch_summaries=mls_watch_summaries[:3],
        mls_buyer_matches=mls_buyer_matches,
        total_listings=len(listings),
        total_leads=len(leads),
        total_investments=len(investments),
        active_listings=active_listings,
        pending_listings=pending_listings,
        sold_listings=sold_listings,
        total_views=total_views,
        estimated_revenue=estimated_revenue,
        recent_entries=recent_entries,
        activity_by_day=[{"date": key, "count": value} for key, value in day_counts.items()],
        investment_summary={
            "avg_cap_rate": avg_cap_rate,
            "avg_cash_flow": avg_cash_flow,
            "total_investments": len(investments),
        },
    )
