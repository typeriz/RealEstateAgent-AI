from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Any, Literal
from uuid import uuid4

from app.models.lead import Lead
from app.models.lead_interaction import LeadInteraction
from app.schemas.generated_messages import GeneratedMessageResponse


LeadScoreCategory = Literal["hot", "warm", "cold"]
LeadTone = Literal["professional", "friendly", "urgent", "luxury"]
LeadChannel = Literal["email", "text"]
LeadDraftKind = Literal[
    "first_response",
    "follow_up",
    "nurture",
    "appointment_booking",
    "offer_support",
    "listing_intro",
    "open_house_invite",
    "check_in",
    "reactivation",
]

STAGE_LABELS = {
    "new": "New lead",
    "contacted": "Contacted",
    "qualified": "Qualified",
    "nurturing": "Nurturing",
    "appointment_set": "Appointment set",
    "active_buyer": "Active buyer",
    "active_seller": "Active seller",
    "touring": "Touring",
    "offer": "Offer",
    "closed": "Closed",
    "lost": "Lost",
}


@dataclass
class LeadConversionSnapshot:
    score_category: LeadScoreCategory
    score_value: int
    score_reason: str
    qualification: dict[str, Any]
    tags: list[str]
    next_best_actions: list[dict[str, Any]]
    follow_up_sequence: dict[str, Any]
    appointment_intent: dict[str, Any]
    ai_summary: str
    unread_count: int
    reply_needed: bool
    latest_message_preview: str | None
    conversation_messages: list[dict[str, Any]]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_tz(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _join_context(lead: Lead, interactions: list[LeadInteraction]) -> str:
    parts = [
        lead.lead_message or "",
        lead.notes or "",
        lead.preferences or "",
        " ".join(item.content for item in interactions[-6:]),
    ]
    return " ".join(part for part in parts if part).strip().lower()


def _extract_timeline(text: str, stage: str) -> str | None:
    patterns = [
        (r"(\d+)\s*(day|days)", lambda n, unit: f"{n} days"),
        (r"(\d+)\s*(week|weeks)", lambda n, unit: f"{n} weeks"),
        (r"(\d+)\s*(month|months)", lambda n, unit: f"{n} months"),
    ]
    for pattern, formatter in patterns:
        match = re.search(pattern, text)
        if match:
            return formatter(match.group(1), match.group(2))
    if "asap" in text or "immediately" in text or "urgent" in text:
        return "ASAP"
    if stage in {"offer", "appointment_set", "active_buyer", "touring"}:
        return "0-30 days"
    if stage in {"contacted", "qualified"}:
        return "1-3 months"
    return None


def _extract_motivation(text: str, stage: str) -> str | None:
    if "investor" in text or "investment" in text or "cash-flow" in text:
        return "Investor criteria"
    if "first-time" in text or "first time buyer" in text:
        return "First-time buyer"
    if "relocat" in text or "move" in text:
        return "Upcoming move"
    if "seller" in text or "list my home" in text:
        return "Seller planning"
    if stage in {"offer", "touring"}:
        return "Active home search"
    return None


def _extract_financing(text: str) -> str:
    if "cash" in text:
        return "Cash buyer"
    if "pre-approved" in text or "preapproved" in text:
        return "Pre-approved"
    if "needs financing" in text or "lender" in text or "mortgage" in text or "loan" in text:
        return "Needs financing guidance"
    return "Financing status unknown"


def _extract_locations(lead: Lead, text: str) -> list[str]:
    locations: list[str] = []
    if lead.property_address:
        for token in re.split(r"[,/]", lead.property_address):
            cleaned = token.strip()
            if cleaned and cleaned not in locations:
                locations.append(cleaned)
    for phrase in ["silver lake", "echo park", "irvine", "fremont", "belmont shore", "orange county", "los angeles", "long beach"]:
        if phrase in text and phrase.title() not in locations:
            locations.append(phrase.title())
    return locations[:3]


def _extract_property_type(text: str) -> str | None:
    for candidate in ["condo", "townhome", "single-family", "single family", "estate", "investment property", "duplex"]:
        if candidate in text:
            return candidate.replace("-", " ").title()
    return None


def _interaction_channel(item: LeadInteraction) -> str:
    channel = (item.channel or "").strip().lower()
    if channel:
        return channel
    interaction_type = (item.interaction_type or "").strip().lower()
    if interaction_type in {"email", "call", "text", "sms"}:
        return interaction_type
    return "note"


def _conversation_messages(lead: Lead, interactions: list[LeadInteraction]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    created_at = _ensure_tz(getattr(lead, "created_at", None)) or _now()
    if lead.lead_message:
        messages.append(
            {
                "id": f"lead-inbound-{lead.id}",
                "direction": "inbound",
                "channel": "email" if lead.email else "text",
                "content": lead.lead_message,
                "created_at": created_at.isoformat(),
                "author_label": lead.lead_name,
                "metadata": {},
            }
        )
    for item in reversed(interactions):
        direction = (item.direction or "internal").lower()
        messages.append(
            {
                "id": f"interaction-{item.id}",
                "direction": direction,
                "channel": _interaction_channel(item),
                "content": item.content,
                "created_at": (_ensure_tz(item.created_at) or _now()).isoformat(),
                "author_label": "Agent" if direction == "outbound" else lead.lead_name if direction == "inbound" else "CRM",
                "metadata": item.interaction_metadata or {},
            }
        )
    if lead.reply:
        last_contact = _ensure_tz(lead.last_contacted_at) or created_at
        messages.append(
            {
                "id": f"lead-reply-{lead.id}",
                "direction": "outbound",
                "channel": "email" if lead.email else "text",
                "content": lead.reply,
                "created_at": last_contact.isoformat(),
                "author_label": "Agent",
                "metadata": {},
            }
        )
    return sorted(messages, key=lambda item: item["created_at"])


def _count_recent_inbound(interactions: list[LeadInteraction]) -> int:
    last_outbound_at: datetime | None = None
    for item in interactions:
        if (item.direction or "").lower() == "outbound":
            created_at = _ensure_tz(item.created_at)
            if created_at and (last_outbound_at is None or created_at > last_outbound_at):
                last_outbound_at = created_at
    count = 0
    for item in interactions:
        if (item.direction or "").lower() == "inbound":
            created_at = _ensure_tz(item.created_at)
            if last_outbound_at and created_at and created_at <= last_outbound_at:
                continue
            count += 1
    return count


def _latest_message_preview(messages: list[dict[str, Any]]) -> str | None:
    if not messages:
        return None
    return messages[-1]["content"][:140]


def _compute_score(*, lead: Lead, interactions: list[LeadInteraction], qualification: dict[str, Any], tags: list[str], appointment_ready: bool) -> tuple[int, LeadScoreCategory, str, list[str]]:
    score = 0
    signals: list[str] = []
    stage = lead.status or "new"
    if stage in {"appointment_set", "offer", "active_buyer", "active_seller", "touring"}:
        score += 4
        signals.append("advanced pipeline stage")
    elif stage in {"qualified", "contacted"}:
        score += 2
        signals.append("engaged in qualification flow")
    elif stage == "new":
        score += 1
        signals.append("fresh inbound lead")

    if qualification.get("timeline") in {"ASAP", "0-30 days"}:
        score += 3
        signals.append("urgent buying timeline")
    elif qualification.get("timeline"):
        score += 1
        signals.append("timeline shared")

    financing = qualification.get("financing_status", "")
    if financing == "Pre-approved":
        score += 2
        signals.append("pre-approved")
    elif financing == "Cash buyer":
        score += 3
        signals.append("cash-ready")
    elif financing == "Needs financing guidance":
        score += 1
        signals.append("financing discussion started")

    if lead.budget:
        score += 1
        signals.append("budget shared")
    if len(interactions) >= 4:
        score += 2
        signals.append("repeated engagement")
    elif len(interactions) >= 2:
        score += 1
        signals.append("multiple interactions")

    if appointment_ready:
        score += 3
        signals.append("appointment-ready")
    if "High intent" in tags:
        score += 2
    if "Needs financing" in tags:
        score += 1

    category: LeadScoreCategory = "cold"
    if score >= 9:
        category = "hot"
    elif score >= 5:
        category = "warm"
    reason = ", ".join(signals[:4]) if signals else "Needs more engagement signals"
    return score, category, reason, signals


def _build_tags(*, lead: Lead, qualification: dict[str, Any], score_category: LeadScoreCategory, appointment_ready: bool) -> list[str]:
    tags: list[str] = []
    for existing in lead.tags or []:
        if existing and existing not in tags:
            tags.append(str(existing))

    def add_tag(tag: str) -> None:
        if tag not in tags:
            tags.append(tag)

    text = " ".join(filter(None, [lead.preferences or "", lead.notes or "", lead.lead_message or ""])).lower()
    if "first-time" in text:
        add_tag("First-time buyer")
    if "investor" in text or "cash-flow" in text:
        add_tag("Investor")
    if "seller" in text:
        add_tag("Seller")
    if (lead.budget or 0) >= 1800000:
        add_tag("Luxury")
    if qualification["financing_status"] == "Needs financing guidance":
        add_tag("Needs financing")
    if appointment_ready:
        add_tag("Appointment ready")
    if score_category == "hot":
        add_tag("High intent")
    if lead.status in {"nurturing", "lost"} or score_category == "cold":
        add_tag("Nurture")
    return tags


def _follow_up_sequence(*, lead: Lead, category: LeadScoreCategory, unread_count: int) -> dict[str, Any]:
    now = _now()
    next_touch = _ensure_tz(lead.next_follow_up_at)
    existing = dict(lead.follow_up_sequence or {})
    status = "active"
    if existing.get("status") in {"paused", "blocked", "queued_for_review", "completed", "stopped"}:
        status = str(existing.get("status"))
    elif unread_count > 0 and existing.get("pause_on_reply", True):
        status = "reply_needed"
    elif lead.status in {"closed", "lost"}:
        status = "stopped"
    elif existing.get("status") and existing.get("status") != "reply_needed":
        status = str(existing.get("status"))
    current_step = "Immediate first response" if lead.status == "new" else "High-intent follow-up" if category == "hot" else "Nurture check-in"
    cadence_hours = 2 if category == "hot" else 18 if category == "warm" else 72
    scheduled_for = existing.get("scheduled_for") or (next_touch or now + timedelta(hours=cadence_hours)).isoformat()
    touchpoints = existing.get("touchpoints") or [
        "Immediate first response",
        "Same-day follow-up",
        "Next-day check-in",
        "Nurture touch",
    ]
    return {
        "template_id": existing.get("template_id"),
        "template": existing.get("template") or "Smart lead conversion",
        "enabled": bool(existing.get("enabled", True)),
        "mode": existing.get("mode"),
        "mode_override": existing.get("mode_override"),
        "force_manual": bool(existing.get("force_manual", False)),
        "require_review": bool(existing.get("require_review", False)),
        "status": status,
        "current_step": existing.get("current_step") or current_step,
        "current_step_index": existing.get("current_step_index", 0),
        "scheduled_for": scheduled_for,
        "touchpoints": touchpoints,
        "pause_on_reply": bool(existing.get("pause_on_reply", True)),
        "default_channel": existing.get("default_channel", "text" if lead.phone else "email"),
        "default_tone": existing.get("default_tone", "friendly" if category != "cold" else "professional"),
        "execution_status": existing.get("execution_status", "pending"),
        "last_executed_at": existing.get("last_executed_at"),
        "review_required": bool(existing.get("review_required", False)),
        "review_reason": existing.get("review_reason"),
        "pause_reason": existing.get("pause_reason"),
        "blocked_reason": existing.get("blocked_reason"),
        "unanswered_outbound_count": int(existing.get("unanswered_outbound_count", 0)),
        "last_guardrail_decision": existing.get("last_guardrail_decision"),
        "metrics": existing.get("metrics", {
            "attempted": 0,
            "sent": 0,
            "delivery_failures": 0,
            "reply_detected": False,
            "last_outcome_summary": "Sequence initialized.",
        }),
    }


def _appointment_intent(*, lead: Lead, qualification: dict[str, Any], score_category: LeadScoreCategory) -> dict[str, Any]:
    timeline = qualification.get("timeline")
    scheduling_intent = qualification.get("scheduling_intent")
    ready = score_category == "hot" or lead.status in {"touring", "appointment_set", "offer"}
    
    if timeline == "ASAP" or scheduling_intent in {"showing", "consultation", "call", "listing_appointment"}:
        ready = True
        
    confidence = "high" if (ready and scheduling_intent) else "medium" if ready else "low"
    recommended_type = scheduling_intent or ("showing" if lead.property_address else "consultation")
    
    return {
        "ready": ready,
        "confidence": confidence,
        "recommended_type": recommended_type,
        "suggested_message": (
            f"Would it be helpful to lock in a quick {recommended_type.replace('_', ' ')} this week so we can move the next step forward?"
            if ready
            else "Keep qualifying needs before proposing a booking."
        ),
    }


def _next_best_actions(*, lead: Lead, category: LeadScoreCategory, qualification: dict[str, Any], appointment_intent: dict[str, Any], sequence: dict[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    if sequence["status"] == "reply_needed":
        actions.append({
            "title": f"Reply to {lead.lead_name} now",
            "reason": "There is inbound activity waiting for a response.",
            "priority": "high",
            "kind": "reply",
        })
    if qualification.get("financing_status") == "Needs financing guidance":
        actions.append({
            "title": "Send financing overview",
            "reason": "Financing readiness is still open and should be qualified early.",
            "priority": "medium",
            "kind": "finance",
        })
    if appointment_intent.get("ready"):
        actions.append({
            "title": f"Invite {lead.lead_name} to book a {appointment_intent['recommended_type']}",
            "reason": "The lead is showing appointment-ready behavior.",
            "priority": "high",
            "kind": "appointment",
        })
    if lead.status in {"new", "contacted"}:
        actions.append({
            "title": "Confirm timeline, budget, and location",
            "reason": "Qualification details are still incomplete.",
            "priority": "medium",
            "kind": "qualify",
        })
    if not actions:
        actions.append({
            "title": f"Re-engage {lead.lead_name}",
            "reason": "Maintain momentum with a short follow-up and a concrete next step.",
            "priority": "medium" if category != "cold" else "low",
            "kind": "nurture",
        })
    return actions[:4]


def _ai_summary(*, lead: Lead, qualification: dict[str, Any], category: LeadScoreCategory, score_reason: str, tags: list[str]) -> str:
    locations = ", ".join(qualification["location_preference"]) if qualification["location_preference"] else "broad market"
    budget = f"${lead.budget:,.0f}" if lead.budget else "budget not shared yet"
    timeline = qualification.get("timeline") or "timeline still unclear"
    financing = qualification.get("financing_status") or "financing status unclear"
    tag_summary = ", ".join(tags[:4]) if tags else "untagged"
    return (
        f"{lead.lead_name} is a {category} lead looking in {locations} with {budget}. "
        f"Timeline: {timeline}. Financing: {financing}. "
        f"Current signal mix: {score_reason}. Tags: {tag_summary}."
    )


def build_conversion_snapshot(lead: Lead, interactions: list[LeadInteraction]) -> LeadConversionSnapshot:
    text = _join_context(lead, interactions)
    qualification = {
        "budget": lead.budget,
        "timeline": _extract_timeline(text, lead.status or "new"),
        "motivation": _extract_motivation(text, lead.status or "new"),
        "financing_status": _extract_financing(text),
        "location_preference": _extract_locations(lead, text),
        "property_type_interest": _extract_property_type(text),
        "readiness": "high" if (lead.status in {"offer", "touring", "appointment_set"} or "showing" in text or "tour" in text) else "medium" if lead.status in {"contacted", "qualified"} else "early",
    }
    conversation_messages = _conversation_messages(lead, interactions)
    unread_count = _count_recent_inbound(interactions)
    appointment_intent = _appointment_intent(lead=lead, qualification=qualification, score_category="warm")
    score_value, score_category, score_reason, _signals = _compute_score(
        lead=lead,
        interactions=interactions,
        qualification=qualification,
        tags=[],
        appointment_ready=bool(appointment_intent["ready"]),
    )
    tags = _build_tags(lead=lead, qualification=qualification, score_category=score_category, appointment_ready=bool(appointment_intent["ready"]))
    appointment_intent = _appointment_intent(lead=lead, qualification=qualification, score_category=score_category)
    sequence = _follow_up_sequence(lead=lead, category=score_category, unread_count=unread_count)
    next_actions = _next_best_actions(
        lead=lead,
        category=score_category,
        qualification=qualification,
        appointment_intent=appointment_intent,
        sequence=sequence,
    )
    summary = _ai_summary(
        lead=lead,
        qualification=qualification,
        category=score_category,
        score_reason=score_reason,
        tags=tags,
    )
    return LeadConversionSnapshot(
        score_category=score_category,
        score_value=score_value,
        score_reason=score_reason,
        qualification=qualification,
        tags=tags,
        next_best_actions=next_actions,
        follow_up_sequence=sequence,
        appointment_intent=appointment_intent,
        ai_summary=summary,
        unread_count=unread_count,
        reply_needed=sequence["status"] == "reply_needed",
        latest_message_preview=_latest_message_preview(conversation_messages),
        conversation_messages=conversation_messages,
    )


def persist_conversion_snapshot(lead: Lead, snapshot: LeadConversionSnapshot) -> None:
    lead.tags = snapshot.tags
    lead.qualification_summary = snapshot.qualification
    lead.ai_summary = snapshot.ai_summary
    lead.score_details = {
        "category": snapshot.score_category,
        "value": snapshot.score_value,
        "reason": snapshot.score_reason,
    }
    lead.next_best_actions = snapshot.next_best_actions
    lead.follow_up_sequence = snapshot.follow_up_sequence
    lead.appointment_intent = snapshot.appointment_intent
    lead.unread_count = snapshot.unread_count


def generate_conversion_draft(
    *,
    lead: Lead,
    snapshot: LeadConversionSnapshot,
    channel: LeadChannel,
    tone: LeadTone,
    draft_kind: LeadDraftKind,
) -> GeneratedMessageResponse:
    subject = _draft_subject(lead=lead, draft_kind=draft_kind, tone=tone, channel=channel)
    body = _draft_body(lead=lead, snapshot=snapshot, tone=tone, draft_kind=draft_kind, channel=channel)
    return GeneratedMessageResponse(
        id=f"lead-draft-{uuid4().hex[:10]}",
        type="followup",
        subject=subject if channel == "email" else None,
        body=body,
        tone=f"{tone}:{channel}:{draft_kind}",
        channel=channel,
        template=draft_kind,
        status="draft",
    )


def _greeting(lead_name: str, channel: LeadChannel, tone: LeadTone) -> str:
    if channel == "text":
        return f"Hi {lead_name},"
    if tone == "luxury":
        return f"Hello {lead_name},"
    return f"Hi {lead_name},"


def _draft_subject(*, lead: Lead, draft_kind: LeadDraftKind, tone: LeadTone, channel: LeadChannel) -> str:
    if channel == "text":
        return ""
    mapping = {
        "first_response": f"Quick follow-up on your inquiry{f' for {lead.property_address}' if lead.property_address else ''}",
        "follow_up": f"Next step for your home search, {lead.lead_name}",
        "nurture": f"Checking in on your plans, {lead.lead_name}",
        "appointment_booking": f"Let's lock in a time to connect",
        "offer_support": "Offer strategy and next steps",
        "listing_intro": "Listing details and next steps",
        "open_house_invite": "Open house invitation",
        "check_in": "Quick check-in",
        "reactivation": "Still exploring your move?",
    }
    return mapping[draft_kind]


def _draft_body(*, lead: Lead, snapshot: LeadConversionSnapshot, tone: LeadTone, draft_kind: LeadDraftKind, channel: LeadChannel) -> str:
    greeting = _greeting(lead.lead_name, channel, tone)
    property_ref = lead.property_address or "the homes you're considering"
    financing = snapshot.qualification["financing_status"]
    timeline = snapshot.qualification["timeline"] or "your timing"
    if draft_kind == "first_response":
        base = (
            f"{greeting} thanks for reaching out about {property_ref}. "
            f"I'd love to help quickly narrow the right fit. Are you looking to move in {timeline.lower() if isinstance(timeline, str) else 'the near term'}, "
            f"and have you already started the financing conversation?"
        )
    elif draft_kind == "appointment_booking":
        base = (
            f"{greeting} based on what you've shared so far, I think the best next step is a quick "
            f"{'showing' if lead.property_address else 'buyer consult'} so we can align on goals, budget, and timing. "
            "Would this week or early next week be better for you?"
        )
    elif draft_kind == "reactivation":
        base = (
            f"{greeting} just checking back in on your plans. If you're still exploring, I can send a short shortlist, "
            "refresh pricing, or map out next steps whenever you're ready."
        )
    elif draft_kind == "offer_support":
        base = (
            f"{greeting} I wanted to make the next step easy. If you're serious about moving on {property_ref}, "
            "I can walk you through offer timing, disclosures, and what to expect from the financing side."
        )
    elif draft_kind == "listing_intro":
        base = (
            f"{greeting} I pulled together the key details for {property_ref}. "
            "If you want, I can send disclosures, neighborhood context, and a couple of matching options to compare."
        )
    elif draft_kind == "open_house_invite":
        base = (
            f"{greeting} I wanted to invite you to an upcoming open house opportunity. "
            f"If {property_ref} is still on your radar, I can reserve time and send over the key details ahead of your visit."
        )
    elif draft_kind == "check_in":
        base = (
            f"{greeting} I wanted to follow up and keep your search moving. "
            f"I still have you looking around {', '.join(snapshot.qualification['location_preference']) or 'your target areas'} with {financing.lower()}."
        )
    elif draft_kind == "nurture":
        base = (
            f"{greeting} I know timing can shift, so I wanted to stay helpful without crowding you. "
            "If you'd like, I can send a concise market update or a few options that better fit what you're looking for."
        )
    else:
        base = (
            f"{greeting} I wanted to follow up on {property_ref}. "
            f"I still have your timeline around {timeline} and can help with financing, property options, or booking the next conversation."
        )

    if tone == "urgent":
        base += " If you're still serious, let's move quickly while inventory and leverage are favorable."
    elif tone == "luxury":
        base += " I can keep the process streamlined, discreet, and highly curated."
    elif tone == "friendly":
        base += " Happy to make this easy and meet you wherever you are in the process."
    else:
        base += " I can keep the next step simple and efficient."

    if channel == "text":
        return base
    return f"{base}\n\nBest,\n{lead.agent_name or 'Agent'}"
