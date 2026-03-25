from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.db.mls_watch_state import append_watch_events, get_watch_state, list_watch_events, update_watch_state
from app.db.saved_views import get_saved_view, list_saved_views, update_saved_view
from app.schemas.mls import MlsBuyerMatchResponse, MlsWatchSummaryResponse
from app.services.lead_scoring import compute_heat_score
from app.services.simplyrets import SimplyRetsError, fetch_listings


WATCH_CACHE_MINUTES = 45


def _normalize_preferences(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def _listing_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    address_data = raw.get("address") or {}
    property_data = raw.get("property") or {}
    status = raw.get("status") or raw.get("mls", {}).get("status")
    return {
        "mls_id": str(raw.get("mlsId") or raw.get("mls_id") or ""),
        "address": address_data.get("full") or "MLS listing",
        "city": address_data.get("city"),
        "state": address_data.get("state"),
        "status": status,
        "list_price": raw.get("listPrice") or raw.get("list_price"),
        "bedrooms": property_data.get("bedrooms") or raw.get("bedrooms"),
        "bathrooms": property_data.get("bathrooms") or property_data.get("bathsFull") or raw.get("bathrooms"),
        "sqft": property_data.get("area") or raw.get("sqft"),
        "photo": (raw.get("photos") or [None])[0],
    }


def score_listing_for_lead(raw_listing: dict[str, Any], lead) -> MlsBuyerMatchResponse:
    listing = _listing_snapshot(raw_listing)
    score = 40
    reasons: list[str] = []
    preferences = _normalize_preferences(getattr(lead, "preferences", None))
    city = (listing.get("city") or "").lower()
    address = (listing.get("address") or "").lower()

    if city and any(city in preference for preference in preferences):
        score += 18
        reasons.append("city preference match")

    property_address = str(getattr(lead, "property_address", "") or "").lower()
    if city and city in property_address:
        score += 8
        reasons.append("location alignment")
    if address and property_address and (address in property_address or property_address in address):
        score += 15
        reasons.append("address alignment")

    budget = getattr(lead, "budget", None)
    list_price = listing.get("list_price") or 0
    if budget and list_price:
        if list_price <= budget:
            score += 14
            reasons.append("within budget")
        elif list_price <= budget * 1.08:
            score += 6
            reasons.append("near budget")
        else:
            score -= 8

    bedrooms = int(listing.get("bedrooms") or 0)
    bathrooms = int(listing.get("bathrooms") or 0)
    for preference in preferences:
        if "bed" in preference:
            try:
                target = int("".join(ch for ch in preference if ch.isdigit()) or "0")
                if target and bedrooms >= target:
                    score += 6
                    reasons.append("bedroom target met")
            except ValueError:
                pass
        if "bath" in preference:
            try:
                target = int("".join(ch for ch in preference if ch.isdigit()) or "0")
                if target and bathrooms >= target:
                    score += 5
                    reasons.append("bath target met")
            except ValueError:
                pass

    heat_score = compute_heat_score(
        stage=getattr(lead, "status", "new"),
        last_contacted_at=getattr(lead, "last_contacted_at", None),
        next_follow_up_at=getattr(lead, "next_follow_up_at", None),
        interaction_count=0,
        has_pipeline_item=False,
    )
    if heat_score == "hot":
        score += 8
    elif heat_score == "warm":
        score += 3

    stage = getattr(lead, "status", "new")
    if stage in {"touring", "offer"}:
        score += 8
        reasons.append("late-stage lead")
    elif stage == "contacted":
        score += 3

    score = max(0, min(score, 100))
    priority = "high" if score >= 80 else "medium" if score >= 60 else "low"
    summary = "Match is driven by " + ", ".join(reasons[:3]) + "." if reasons else "Match is based on baseline location and budget fit."

    return MlsBuyerMatchResponse(
        mls_id=listing["mls_id"],
        address=listing["address"],
        city=listing["city"],
        state=listing["state"],
        status=listing["status"],
        list_price=listing["list_price"],
        bedrooms=listing["bedrooms"],
        bathrooms=listing["bathrooms"],
        sqft=listing["sqft"],
        photo=listing["photo"],
        score=score,
        priority=priority,
        summary=summary,
        lead_id=lead.id,
        lead_name=lead.lead_name,
        lead_heat_score=heat_score,
        listing_payload=raw_listing,
    )


def evaluate_mls_watches(*, leads, db=None, tasks=None, auto_refresh: bool = False) -> list[MlsWatchSummaryResponse]:
    watch_views = [view for view in list_saved_views() if view.get("route") == "mls" and view.get("watch_status") != "archived"]
    state = get_watch_state()
    summaries: list[MlsWatchSummaryResponse] = []

    for view in watch_views:
        if auto_refresh and db is not None and tasks is not None and _watch_needs_refresh(view):
            try:
                summaries.append(refresh_mls_watch(db=db, watch_id=view["id"], leads=leads, tasks=tasks))
                continue
            except Exception:
                pass
        cached = state.get(view.get("id"), {})
        cache_status, next_refresh_at, refresh_recommended = _watch_cache_metadata(view, cached)
        summaries.append(
            MlsWatchSummaryResponse(
                id=view.get("id", ""),
                name=view.get("name", "MLS Watch"),
                route="mls",
                watch_status=view.get("watch_status", "active"),
                last_refreshed_at=view.get("last_refreshed_at"),
                last_error=view.get("last_error"),
                cache_status=cache_status,
                next_refresh_at=next_refresh_at,
                refresh_recommended=refresh_recommended,
                event_count=_watch_event_count(view.get("id", "")),
                result_count=int(cached.get("result_count") or 0),
                high_fit_count=int(cached.get("high_fit_count") or 0),
                top_matches=[MlsBuyerMatchResponse(**item) for item in (cached.get("top_matches") or [])],
                filters=dict(view.get("filters") or {}),
            )
        )

    summaries.sort(key=lambda item: (item.high_fit_count, item.result_count), reverse=True)
    return summaries


def build_lead_mls_shortlist(*, lead, limit: int = 5) -> list[MlsBuyerMatchResponse]:
    filters: dict[str, str] = {"limit": str(max(limit * 2, 6)), "status": "Active"}
    property_address = str(getattr(lead, "property_address", "") or "")
    if property_address:
        city_guess = property_address.split(",")[-1].strip()
        if city_guess and len(city_guess) > 2:
            filters["cities"] = city_guess

    try:
        listings, _ = fetch_listings(filters)
    except Exception:
        return []

    matches = [score_listing_for_lead(listing, lead) for listing in listings]
    matches = [item for item in matches if item.score >= 55]
    matches.sort(key=lambda item: item.score, reverse=True)
    return matches[:limit]


def refresh_mls_watch(*, db, watch_id: str, leads, tasks) -> MlsWatchSummaryResponse:
    view = get_saved_view(watch_id)
    if view is None or view.get("route") != "mls":
        raise ValueError("MLS watch not found")
    if view.get("watch_status") == "archived":
        raise ValueError("Archived watch cannot be refreshed")

    cached = get_watch_state().get(watch_id, {})
    if view.get("watch_status") == "paused":
        return MlsWatchSummaryResponse(
            id=view["id"],
            name=view["name"],
            route="mls",
            watch_status="paused",
            last_refreshed_at=view.get("last_refreshed_at"),
            last_error=view.get("last_error"),
            cache_status="stale" if cached.get("last_refreshed_at") else "empty",
            next_refresh_at=_next_refresh_at(view.get("last_refreshed_at")),
            refresh_recommended=True,
            event_count=_watch_event_count(view["id"]),
            result_count=int(cached.get("result_count") or 0),
            high_fit_count=int(cached.get("high_fit_count") or 0),
            top_matches=[MlsBuyerMatchResponse(**item) for item in (cached.get("top_matches") or [])],
            filters=dict(view.get("filters") or {}),
        )

    filters = dict(view.get("filters") or {})
    query: dict[str, str] = {"limit": "8", "status": filters.get("status") or "Active"}
    for key in ["q", "minprice", "maxprice", "minbeds", "minbaths", "type"]:
        if filters.get(key):
            query[key] = filters[key]
    if filters.get("city"):
        query["cities"] = filters["city"]

    previous_matches = {item.get("mls_id"): item for item in (cached.get("top_matches") or []) if item.get("mls_id")}
    now = datetime.now(timezone.utc).isoformat()

    listings, _ = fetch_listings(query)
    matches: list[MlsBuyerMatchResponse] = []
    for listing in listings:
        for lead in leads:
            match = score_listing_for_lead(listing, lead)
            if match.score < 65:
                continue
            match.source_view_id = view.get("id")
            match.source_view_name = view.get("name")
            matches.append(match)

    matches.sort(key=lambda item: item.score, reverse=True)
    top_matches = matches[:4]

    events = _diff_watch_events(view=view, top_matches=top_matches, previous_matches=previous_matches, created_at=now)
    _create_tasks_from_events(db=db, tasks=tasks, events=events)
    append_watch_events(events)
    update_watch_state(
        watch_id,
        {
            "result_count": len(listings),
            "high_fit_count": len([item for item in matches if item.score >= 80]),
            "top_matches": [item.model_dump() for item in top_matches],
            "last_refreshed_at": now,
            "last_checked_at": now,
            "last_error": None,
        },
    )
    update_saved_view(watch_id, {"last_refreshed_at": now, "last_error": None})
    return MlsWatchSummaryResponse(
        id=view["id"],
        name=view["name"],
        route="mls",
        watch_status=view.get("watch_status", "active"),
        last_refreshed_at=now,
        last_error=None,
        cache_status="fresh",
        next_refresh_at=_next_refresh_at(now),
        refresh_recommended=False,
        event_count=_watch_event_count(view["id"]),
        result_count=len(listings),
        high_fit_count=len([item for item in matches if item.score >= 80]),
        top_matches=top_matches,
        filters=filters,
    )


def refresh_all_mls_watches(*, db, leads, tasks) -> list[MlsWatchSummaryResponse]:
    summaries: list[MlsWatchSummaryResponse] = []
    for view in list_saved_views():
        if view.get("route") != "mls" or view.get("watch_status") == "archived":
            continue
        try:
            summaries.append(refresh_mls_watch(db=db, watch_id=view["id"], leads=leads, tasks=tasks))
        except Exception:
            cached = get_watch_state().get(view.get("id"), {})
            summaries.append(
                MlsWatchSummaryResponse(
                    id=view.get("id", ""),
                    name=view.get("name", "MLS Watch"),
                    route="mls",
                    watch_status=view.get("watch_status", "active"),
                    last_refreshed_at=view.get("last_refreshed_at"),
                    last_error=view.get("last_error"),
                    cache_status="stale" if cached.get("last_refreshed_at") else "empty",
                    next_refresh_at=_next_refresh_at(view.get("last_refreshed_at")),
                    refresh_recommended=True,
                    event_count=_watch_event_count(view.get("id", "")),
                    result_count=int(cached.get("result_count") or 0),
                    high_fit_count=int(cached.get("high_fit_count") or 0),
                    top_matches=[MlsBuyerMatchResponse(**item) for item in (cached.get("top_matches") or [])],
                    filters=dict(view.get("filters") or {}),
                )
            )
    return summaries


def list_watch_history(*, watch_id: str | None = None, lead_id: int | None = None) -> list[dict]:
    events = list_watch_events()
    filtered = []
    for item in events:
        if watch_id and item.get("watch_id") != watch_id:
            continue
        if lead_id is not None and item.get("lead_id") != lead_id:
            continue
        filtered.append(item)
    return filtered[:20]


def _diff_watch_events(*, view: dict, top_matches: list[MlsBuyerMatchResponse], previous_matches: dict[str, dict], created_at: str) -> list[dict]:
    events: list[dict] = []
    for match in top_matches:
        previous = previous_matches.get(match.mls_id)
        if previous is None:
            events.append(
                _build_event(
                    watch=view,
                    event_type="new-match",
                    title=f"New MLS match for {match.lead_name}",
                    summary=f"{match.address} is a new high-fit match with score {match.score}/100.",
                    priority="high" if match.score >= 80 else "medium",
                    lead_id=match.lead_id,
                    lead_name=match.lead_name,
                    mls_id=match.mls_id,
                    address=match.address,
                    created_at=created_at,
                )
            )
            continue
        previous_price = previous.get("list_price")
        if previous_price and match.list_price and match.list_price < previous_price:
            events.append(
                _build_event(
                    watch=view,
                    event_type="price-drop",
                    title=f"Price drop on {match.address}",
                    summary=f"{match.address} dropped from ${previous_price:,.0f} to ${match.list_price:,.0f}.",
                    priority="high",
                    lead_id=match.lead_id,
                    lead_name=match.lead_name,
                    mls_id=match.mls_id,
                    address=match.address,
                    created_at=created_at,
                )
            )
        previous_score = int(previous.get("score") or 0)
        if previous_score < 80 <= match.score:
            events.append(
                _build_event(
                    watch=view,
                    event_type="score-upgrade",
                    title=f"Match strength improved for {match.lead_name}",
                    summary=f"{match.address} crossed into high-fit territory at {match.score}/100.",
                    priority="medium",
                    lead_id=match.lead_id,
                    lead_name=match.lead_name,
                    mls_id=match.mls_id,
                    address=match.address,
                    created_at=created_at,
                )
            )
        previous_status = previous.get("status")
        if previous_status and match.status and str(previous_status).lower() != str(match.status).lower():
            events.append(
                _build_event(
                    watch=view,
                    event_type="status-change",
                    title=f"Status change on {match.address}",
                    summary=f"{match.address} moved from {previous_status} to {match.status}.",
                    priority="medium",
                    lead_id=match.lead_id,
                    lead_name=match.lead_name,
                    mls_id=match.mls_id,
                    address=match.address,
                    created_at=created_at,
                )
            )
    return events


def _build_event(*, watch: dict, event_type: str, title: str, summary: str, priority: str, lead_id: int | None, lead_name: str | None, mls_id: str | None, address: str | None, created_at: str) -> dict:
    return {
        "id": f"watch-event-{uuid4().hex[:12]}",
        "watch_id": watch.get("id"),
        "watch_name": watch.get("name"),
        "event_type": event_type,
        "title": title,
        "summary": summary,
        "priority": priority,
        "created_at": created_at,
        "lead_id": lead_id,
        "lead_name": lead_name,
        "mls_id": mls_id,
        "address": address,
        "action_path": f"/leads/{lead_id}" if lead_id else "/mls",
    }


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _next_refresh_at(last_refreshed_at: str | None) -> str | None:
    refreshed = _parse_iso(last_refreshed_at)
    if refreshed is None:
        return None
    return (refreshed + timedelta(minutes=WATCH_CACHE_MINUTES)).isoformat()


def _watch_cache_metadata(view: dict, cached: dict) -> tuple[str, str | None, bool]:
    last_refreshed_at = view.get("last_refreshed_at") or cached.get("last_refreshed_at")
    refreshed = _parse_iso(last_refreshed_at)
    if refreshed is None:
        return "empty", None, True
    now = datetime.now(timezone.utc)
    refresh_at = refreshed + timedelta(minutes=WATCH_CACHE_MINUTES)
    is_stale = refresh_at <= now
    return ("stale" if is_stale else "fresh", refresh_at.isoformat(), is_stale)


def _watch_needs_refresh(view: dict) -> bool:
    if view.get("watch_status") != "active":
        return False
    cache_status, _, refresh_recommended = _watch_cache_metadata(view, get_watch_state().get(view.get("id"), {}))
    return cache_status == "empty" or refresh_recommended


def _watch_event_count(watch_id: str) -> int:
    return len(list_watch_history(watch_id=watch_id))


def _create_tasks_from_events(*, db, tasks, events: list[dict]) -> None:
    from app.db.tasks_dao import create_task

    existing_markers = {task.notes or "" for task in tasks if getattr(task, "status", "open") != "completed"}
    for event in events:
        if event["event_type"] not in {"new-match", "price-drop"} or not event.get("lead_id"):
            continue
        marker = f"watch-event:{event['id']}"
        if any(marker in notes for notes in existing_markers):
            continue
        create_task(
            db,
            {
                "title": event["title"],
                "due_date": datetime.now(timezone.utc) + timedelta(days=1),
                "priority": "high" if event["priority"] == "high" else "medium",
                "status": "open",
                "related_entity_type": "lead",
                "related_entity_id": event["lead_id"],
                "notes": f"{event['summary']} [{marker}]",
            },
        )
        existing_markers.add(marker)
