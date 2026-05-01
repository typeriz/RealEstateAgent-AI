from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.db import (
    create_pipeline_item,
    create_mls_opportunity,
    get_all_tasks,
    get_all_leads,
    get_all_mls_opportunities,
    get_lead_by_id,
    get_mls_opportunity_by_id,
    get_mls_opportunity_by_mls_id,
    update_mls_opportunity,
)
from app.db.saved_views import get_saved_view, update_saved_view
from app.schemas.generated_messages import GeneratedMessageResponse
from app.schemas.mls import (
    MlsAttachLeadRequest,
    MlsBuyerMatchResponse,
    MlsListingsResponse,
    MlsOutreachDraftRequest,
    MlsPromoteRequest,
    MlsTrackedOpportunityResponse,
    MlsTrackOpportunityRequest,
    MlsWatchEventResponse,
    MlsWatchSummaryResponse,
)
from app.services.lead_scoring import normalize_preferences
from app.services.mls_matching import (
    build_lead_mls_shortlist,
    evaluate_mls_watches,
    list_watch_history,
    refresh_all_mls_watches,
    refresh_mls_watch,
)
from app.services.mls_opportunities import score_mls_opportunity, serialize_tracked_opportunity
from app.services.simplyrets import SimplyRetsError, fetch_listing_detail, fetch_listings
from uuid import uuid4


router = APIRouter(prefix="/mls", tags=["mls"])


def _get_team_lead_or_404(db: Session, lead_id: int, *, team_id: int):
    lead = get_lead_by_id(db, lead_id, team_id=team_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


def _filter_watch_events_for_team(events: list[dict], team_lead_ids: set[int]) -> list[dict]:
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


@router.get("/listings", response_model=MlsListingsResponse)
def get_mls_listings(
    request: Request,
    q: str | None = Query(default=None),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    minprice: int | None = Query(default=None, ge=0),
    maxprice: int | None = Query(default=None, ge=0),
    minbeds: int | None = Query(default=None, ge=0),
    minbaths: float | None = Query(default=None, ge=0),
    cities: str | None = Query(default=None),
    type: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    try:
        items, total_count = fetch_listings(dict(request.query_params))
        return MlsListingsResponse(items=items, total_count=total_count, limit=limit, offset=offset)
    except SimplyRetsError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message) from err


@router.get("/listings/{mls_id}")
def get_mls_listing_detail(mls_id: str):
    try:
        return fetch_listing_detail(mls_id)
    except SimplyRetsError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message) from err


@router.get("/opportunities", response_model=list[MlsTrackedOpportunityResponse])
def list_tracked_mls_opportunities(
    lead_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    if lead_id is not None:
        _get_team_lead_or_404(db, lead_id, team_id=current_user.team_id)
    items = get_all_mls_opportunities(db, team_id=current_user.team_id)
    if lead_id is not None:
        items = [item for item in items if lead_id in (item.attached_lead_ids or [])]
    return [serialize_tracked_opportunity(item) for item in items]


@router.post("/opportunities/track", response_model=MlsTrackedOpportunityResponse)
def track_mls_opportunity(request: MlsTrackOpportunityRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    leads = get_all_leads(db, team_id=current_user.team_id)
    for lead_id in request.lead_ids:
        _get_team_lead_or_404(db, int(lead_id), team_id=current_user.team_id)
    listing_payload = request.model_dump()
    score, score_label, priority, summary = score_mls_opportunity(listing=listing_payload, leads=leads)

    existing = get_mls_opportunity_by_mls_id(db, request.mls_id, team_id=current_user.team_id)
    attached_lead_ids = sorted({int(item) for item in ((existing.attached_lead_ids if existing else []) or []) + request.lead_ids})
    source_payload = dict(request.source_payload)
    if existing and existing.list_price and request.list_price and request.list_price < existing.list_price:
        source_payload["previous_list_price"] = existing.list_price
    payload = {
        "address": request.address,
        "team_id": current_user.team_id,
        "city": request.city,
        "state": request.state,
        "status": request.status,
        "property_type": request.property_type,
        "list_price": request.list_price,
        "bedrooms": request.bedrooms,
        "bathrooms": request.bathrooms,
        "sqft": request.sqft,
        "photo": request.photo,
        "source_url": request.source_url,
        "source_payload": source_payload,
        "score": score,
        "score_label": score_label,
        "priority": priority,
        "summary": summary,
        "attached_lead_ids": attached_lead_ids,
    }

    if existing is None:
        opportunity = create_mls_opportunity(
            db,
            {"mls_id": request.mls_id, **payload},
        )
    else:
        opportunity = update_mls_opportunity(db, existing.id, payload, team_id=current_user.team_id)
        if opportunity is None:
            raise HTTPException(status_code=404, detail="Tracked opportunity not found")
    return serialize_tracked_opportunity(opportunity)


@router.post("/opportunities/{opportunity_id}/attach-lead", response_model=MlsTrackedOpportunityResponse)
def attach_lead_to_mls_opportunity(
    opportunity_id: int,
    request: MlsAttachLeadRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    opportunity = get_mls_opportunity_by_id(db, opportunity_id, team_id=current_user.team_id)
    if opportunity is None:
        raise HTTPException(status_code=404, detail="Tracked opportunity not found")
    _get_team_lead_or_404(db, request.lead_id, team_id=current_user.team_id)

    attached_lead_ids = sorted({int(item) for item in (opportunity.attached_lead_ids or []) + [request.lead_id]})
    updated = update_mls_opportunity(db, opportunity.id, {"attached_lead_ids": attached_lead_ids}, team_id=current_user.team_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Tracked opportunity not found")
    return serialize_tracked_opportunity(updated)


@router.post("/opportunities/{opportunity_id}/promote")
def promote_mls_opportunity_to_pipeline(
    opportunity_id: int,
    request: MlsPromoteRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    opportunity = get_mls_opportunity_by_id(db, opportunity_id, team_id=current_user.team_id)
    if opportunity is None:
        raise HTTPException(status_code=404, detail="Tracked opportunity not found")

    lead_id = request.lead_id
    if lead_id is not None:
        _get_team_lead_or_404(db, lead_id, team_id=current_user.team_id)

    pipeline_item = create_pipeline_item(
        db,
        {
            "team_id": current_user.team_id,
            "title": f"MLS {opportunity.address}",
            "stage": request.stage,
            "deal_value": opportunity.list_price or 0,
            "lead_id": lead_id,
            "listing_id": None,
            "client_name": None,
            "next_action": request.next_action or "Review MLS opportunity",
        },
    )
    return {
        "ok": True,
        "pipeline_item_id": pipeline_item.id,
        "pipeline_path": "/pipeline",
    }


@router.get("/watches/evaluate", response_model=list[MlsWatchSummaryResponse])
def evaluate_mls_watches_route(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    leads = get_all_leads(db, team_id=current_user.team_id)
    tasks = get_all_tasks(db, team_id=current_user.team_id)
    return evaluate_mls_watches(leads=leads, db=db, tasks=tasks, auto_refresh=True)


@router.post("/watches/refresh", response_model=list[MlsWatchSummaryResponse])
def refresh_all_mls_watches_route(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    leads = get_all_leads(db, team_id=current_user.team_id)
    tasks = get_all_tasks(db, team_id=current_user.team_id)
    return refresh_all_mls_watches(db=db, leads=leads, tasks=tasks)


@router.post("/watches/{watch_id}/refresh", response_model=MlsWatchSummaryResponse)
def refresh_mls_watch_route(watch_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    leads = get_all_leads(db, team_id=current_user.team_id)
    tasks = get_all_tasks(db, team_id=current_user.team_id)
    try:
        return refresh_mls_watch(db=db, watch_id=watch_id, leads=leads, tasks=tasks)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except SimplyRetsError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message) from err


@router.get("/watches/{watch_id}/history", response_model=list[MlsWatchEventResponse])
def list_mls_watch_history_route(watch_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    team_lead_ids = {lead.id for lead in get_all_leads(db, team_id=current_user.team_id)}
    events = _filter_watch_events_for_team(list_watch_history(watch_id=watch_id), team_lead_ids)
    return [MlsWatchEventResponse(**item) for item in events]


@router.get("/watches/history", response_model=list[MlsWatchEventResponse])
def list_all_mls_watch_history_route(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    team_lead_ids = {lead.id for lead in get_all_leads(db, team_id=current_user.team_id)}
    events = _filter_watch_events_for_team(list_watch_history(), team_lead_ids)
    return [MlsWatchEventResponse(**item) for item in events]


@router.post("/watches/{watch_id}/status", response_model=MlsWatchSummaryResponse)
def update_mls_watch_status_route(
    watch_id: str,
    status: str = Query(..., pattern="^(active|paused|archived)$"),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    watch = get_saved_view(watch_id)
    if watch is None or watch.get("route") != "mls":
        raise HTTPException(status_code=404, detail="MLS watch not found")
    updated = update_saved_view(watch_id, {"watch_status": status})
    if updated is None:
        raise HTTPException(status_code=404, detail="MLS watch not found")
    summaries = evaluate_mls_watches(leads=get_all_leads(db, team_id=current_user.team_id))
    return next(
        (item for item in summaries if item.id == watch_id),
        MlsWatchSummaryResponse(
            id=updated["id"],
            name=updated["name"],
            route="mls",
            watch_status=updated.get("watch_status", "active"),
            last_refreshed_at=updated.get("last_refreshed_at"),
            last_error=updated.get("last_error"),
            cache_status="empty",
            next_refresh_at=None,
            refresh_recommended=True,
            event_count=0,
            result_count=0,
            high_fit_count=0,
            top_matches=[],
            filters=updated.get("filters", {}),
        ),
    )


@router.get("/lead-matches/{lead_id}", response_model=list[MlsBuyerMatchResponse])
def get_lead_mls_matches_route(lead_id: int, limit: int = Query(default=5, ge=1, le=8), db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = _get_team_lead_or_404(db, lead_id, team_id=current_user.team_id)
    return build_lead_mls_shortlist(lead=lead, limit=limit)


@router.get("/lead-activity/{lead_id}", response_model=list[MlsWatchEventResponse])
def get_lead_mls_activity_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    _get_team_lead_or_404(db, lead_id, team_id=current_user.team_id)
    return [MlsWatchEventResponse(**item) for item in list_watch_history(lead_id=lead_id)]


@router.post("/outreach-draft", response_model=GeneratedMessageResponse)
def create_mls_outreach_draft_route(request: MlsOutreachDraftRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = _get_team_lead_or_404(db, request.lead_id, team_id=current_user.team_id)

    price_text = f"${request.list_price:,.0f}" if request.list_price else "the current asking price"
    preference_text = ", ".join(normalize_preferences(lead.preferences)) or "your current search"
    beds_text = f"{request.bedrooms} bed" if request.bedrooms else "updated"
    baths_text = f"{request.bathrooms} bath" if request.bathrooms else "home"
    sqft_text = f" with {request.sqft:,} sqft" if request.sqft else ""

    body = (
        f"Hi {lead.lead_name}, I found a new MLS opportunity at {request.address}"
        f"{', ' + request.city if request.city else ''} that lines up well with {preference_text}. "
        f"It is currently offered around {price_text} and presents as a {beds_text} / {baths_text}{sqft_text}. "
        f"If you want, I can send over the highlights and coordinate a showing window. - {lead.agent_name or 'Agent'}"
    )
    draft = GeneratedMessageResponse(
        id=f"lead-draft-{uuid4().hex[:10]}",
        type="followup",
        subject=f"{request.tone.title()} MLS match for {lead.lead_name}",
        body=body,
        tone=request.tone,
        status="draft",
    )
    drafts = list(lead.followup_drafts or [])
    drafts.append(draft.model_dump())
    lead.followup_drafts = drafts
    lead.reply = body
    db.commit()
    db.refresh(lead)
    return draft
