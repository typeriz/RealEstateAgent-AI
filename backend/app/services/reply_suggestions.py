from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.schemas.leads import (
    ReplySuggestionRequest,
    ReplySuggestionResponse,
    ReplySuggestionStrategy,
    ReplySuggestionTone,
)
from app.services.assistant_learning import apply_learning_to_reply_suggestions
from app.services.assistant_llm import (
    configured_provider_name,
    fallback_provider_name,
    generate_json_response,
    model_for_provider,
    parse_json_payload,
    provider_is_configured,
)
from app.services.assistant_operator_policy import load_operator_policy
from app.services.lead_conversion import LeadConversionSnapshot


def generate_reply_suggestions(
    *,
    db: Session,
    lead: Lead,
    snapshot: LeadConversionSnapshot,
    request: ReplySuggestionRequest,
    team_id: int | None = None,
    user_id: int | None = None,
) -> list[ReplySuggestionResponse]:
    fallback = _build_fallback_suggestions(lead=lead, snapshot=snapshot, request=request)
    refined = _refine_with_ai(lead=lead, snapshot=snapshot, request=request, fallback=fallback)
    return apply_learning_to_reply_suggestions(
        db,
        refined or fallback,
        team_id=team_id,
        user_id=user_id,
    )


def _build_fallback_suggestions(
    *,
    lead: Lead,
    snapshot: LeadConversionSnapshot,
    request: ReplySuggestionRequest,
) -> list[ReplySuggestionResponse]:
    latest_inbound = next((item for item in reversed(snapshot.conversation_messages) if item["direction"] == "inbound"), None)
    latest_text = (latest_inbound or {}).get("content", "").lower()
    tone = request.tone
    strategy = request.strategy
    lead_name = lead.lead_name
    property_ref = lead.property_address or "this home"
    timeline = snapshot.qualification.get("timeline") or "the next few months"
    financing = snapshot.qualification.get("financing_status") or "unknown"
    budget_known = bool(snapshot.qualification.get("budget"))
    location_known = bool(snapshot.qualification.get("location_preference"))
    appointment_ready = bool(snapshot.appointment_intent.get("ready"))

    variants: list[tuple[ReplySuggestionStrategy, str, float, str]] = []

    if latest_inbound and any(term in latest_text for term in ["still available", "available", "is this available"]):
        variants.extend(
            [
                ("qualify", _style(f"Yes, it is. Are you looking to buy soon, or just starting to explore options?", tone), 0.93, "Latest inbound asked availability."),
                ("qualify", _style(f"Yes, {property_ref} is still available. Are you comparing a few neighborhoods right now, or focused on this area?", tone), 0.9, "Availability question with location qualification."),
                ("finance", _style("It is. Have you already been pre-approved, or would a simple financing overview help as you narrow things down?", tone), 0.88, "Availability question with financing qualification."),
            ]
        )
    elif latest_inbound and any(term in latest_text for term in ["3-6 months", "3–6 months", "months out", "few months", "later this year"]):
        variants.extend(
            [
                ("qualify", _style("That is a great window to start narrowing areas and price range. Do you already have a target budget in mind?", tone), 0.92, "Lead shared a later timeline."),
                ("qualify", _style("Perfect. Are you looking for a primary home, move-up purchase, or investment property so I can tailor what I send?", tone), 0.89, "Timeline shared but property intent still needs qualifying."),
                ("finance", _style("Got it. Have you connected with a lender yet, or would a simple financing overview help while you plan ahead?", tone), 0.87, "Timeline shared with financing gap."),
            ]
        )
    elif strategy == "book_appointment" or appointment_ready:
        variants.extend(
            [
                ("book_appointment", _style(f"It sounds like the next best step is a quick {'showing' if lead.property_address else 'call'}. Would this week or early next week be better for you?", tone), 0.92, "Lead shows appointment-ready signals."),
                ("book_appointment", _style(f"I can make this easy and line up the next step for {property_ref}. Do you want to lock a time on the calendar?", tone), 0.88, "Appointment-ready lead with direct booking nudge."),
                ("follow_up", _style("Before I line anything up, is there anything that would hold you back from moving forward this month?", tone), 0.82, "Appointment-ready but confirming objection handling."),
            ]
        )
    elif strategy == "finance" or ("financing" in latest_text or "afford" in latest_text or financing == "Financing status unknown"):
        variants.extend(
            [
                ("finance", _style("Happy to break that down. Are you already pre-approved, or are you still comparing financing options?", tone), 0.91, "Financing discussion detected."),
                ("finance", _style("I can put together a simple affordability breakdown. What monthly payment range feels comfortable for you?", tone), 0.87, "Affordability question detected."),
                ("qualify", _style("Before I tailor the next options, do you already know your price range and down-payment plan?", tone), 0.84, "Financing gap still open."),
            ]
        )
    elif snapshot.reply_needed or strategy == "follow_up":
        variants.extend(
            [
                ("follow_up", _style(f"Thanks for the note. I can help quickly narrow the right next move for {property_ref}. What matters most right now: timing, financing, or the right location?", tone), 0.9, "Lead reply is recommended."),
                ("qualify", _style("To point you in the right direction, what timeline are you working with and have you already set a target budget?", tone), 0.86, "Reply needed and qualification still open."),
                ("follow_up", _style("I can keep this simple. If you share where you are in the process, I can recommend the cleanest next step.", tone), 0.8, "Reply needed with low-friction prompt."),
            ]
        )
    else:
        variants.extend(
            [
                ("re_engage", _style(f"Just checking in on your plans. Are you still aiming to move in {timeline}, or has the timing shifted a bit?", tone), 0.83, "Stale lead follow-up."),
                ("re_engage", _style("Wanted to circle back and keep things easy on your side. If you are still exploring, I can send a short shortlist or financing overview.", tone), 0.8, "Stale lead follow-up with value offer."),
                ("qualify", _style("Before I send the next options, what would be most helpful right now: area guidance, budget clarity, or financing direction?", tone), 0.78, "No fresh inbound, but context suggests a soft check-in."),
            ]
        )

    if strategy != "auto":
        variants = [item for item in variants if item[0] == strategy] or variants

    deduped: list[ReplySuggestionResponse] = []
    seen: set[str] = set()
    for item_strategy, text, confidence, source_summary in variants:
        if text in seen:
            continue
        seen.add(text)
        deduped.append(
            ReplySuggestionResponse(
                id=f"reply-suggestion-{uuid4().hex[:10]}",
                text=text,
                strategy=item_strategy,
                tone=tone,
                confidence=confidence,
                source_context_summary=source_summary,
                generated_at=datetime.now(timezone.utc).isoformat(),
            )
        )
        if len(deduped) >= request.count:
            break

    if not deduped:
        deduped.append(
            ReplySuggestionResponse(
                id=f"reply-suggestion-{uuid4().hex[:10]}",
                text=_style(f"Hi {lead_name}, I wanted to follow up and make the next step easy. What would be most helpful right now?", tone),
                strategy="follow_up",
                tone=tone,
                confidence=0.72,
                source_context_summary="Fallback follow-up suggestion.",
                generated_at=datetime.now(timezone.utc).isoformat(),
            )
        )
    return deduped


def _refine_with_ai(
    *,
    lead: Lead,
    snapshot: LeadConversionSnapshot,
    request: ReplySuggestionRequest,
    fallback: list[ReplySuggestionResponse],
) -> list[ReplySuggestionResponse] | None:
    provider = configured_provider_name().lower()
    candidates = [provider]
    fallback_provider = fallback_provider_name().lower()
    if fallback_provider not in candidates:
        candidates.append(fallback_provider)

    system_prompt = (
        "You generate short, natural real-estate lead reply suggestions for a real estate AI operator. "
        "Return JSON only in the shape {\"suggestions\":[{\"text\":\"...\",\"strategy\":\"qualify\",\"tone\":\"friendly\",\"confidence\":0.9,\"source_context_summary\":\"...\"}]}. "
        "Rules: keep each suggestion concise, human, and non-robotic; vary the angle across suggestions; never output more than four suggestions; "
        "do not include greetings if they slow the message down; optimize for conversion, qualification, and next-step momentum; frame each option like the next operator move instead of passive chat. "
        f"Operator policy: {load_operator_policy().compiled_blocks['proactive_behavior']}"
    )
    latest_messages = snapshot.conversation_messages[-6:]
    fallback_payload = [
        {
            "text": item.text,
            "strategy": item.strategy,
            "tone": item.tone,
            "confidence": item.confidence,
            "source_context_summary": item.source_context_summary,
        }
        for item in fallback
    ]
    recent_thread_text = " ".join(str(item.get("content") or "") for item in latest_messages).lower()
    salient_terms: list[str] = []
    if "available" in recent_thread_text:
        salient_terms.append("available")
    if "afford" in recent_thread_text or "financ" in recent_thread_text:
        salient_terms.append("financing")
    user_prompt = (
        f"Lead name: {lead.lead_name}\n"
        f"Stage: {lead.status}\n"
        f"Heat: {snapshot.score_category}\n"
        f"Next best action: {snapshot.next_best_actions[0]['title'] if snapshot.next_best_actions else 'None'}\n"
        f"AI summary: {snapshot.ai_summary}\n"
        f"Qualification: {snapshot.qualification}\n"
        f"Desired tone: {request.tone}\n"
        f"Desired strategy: {request.strategy}\n"
        f"Recent thread: {latest_messages}\n"
        f"Fallback suggestions: {fallback_payload}\n"
        "Rewrite and improve these suggestions while keeping them concise and realistic."
    )

    for candidate in candidates:
        if candidate == "fallback" or not provider_is_configured(candidate):
            continue
        model = model_for_provider(candidate)
        llm_result = generate_json_response(provider=candidate, model=model, system_prompt=system_prompt, user_prompt=user_prompt)
        if not llm_result:
            continue
        parsed = parse_json_payload(llm_result.content)
        suggestions = (parsed or {}).get("suggestions")
        if not isinstance(suggestions, list):
            continue
        cleaned: list[ReplySuggestionResponse] = []
        for index, item in enumerate(suggestions[: request.count]):
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            fallback_summary = fallback[index].source_context_summary if index < len(fallback) else "AI-refined suggestion."
            source_context_summary = str(item.get("source_context_summary") or fallback_summary)
            if salient_terms and not any(term in source_context_summary.lower() for term in salient_terms):
                source_context_summary = fallback_summary
            cleaned.append(
                ReplySuggestionResponse(
                    id=f"reply-suggestion-{uuid4().hex[:10]}",
                    text=text,
                    strategy=_coerce_strategy(str(item.get("strategy") or request.strategy)),
                    tone=_coerce_tone(str(item.get("tone") or request.tone)),
                    confidence=float(item.get("confidence") or 0.8),
                    source_context_summary=source_context_summary,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                )
            )
        if cleaned:
            return cleaned
    return None


def _coerce_strategy(value: str) -> ReplySuggestionStrategy:
    normalized = value.strip().lower()
    mapping: dict[str, ReplySuggestionStrategy] = {
        "qualify": "qualify",
        "book_appointment": "book_appointment",
        "appointment": "book_appointment",
        "finance": "finance",
        "re_engage": "re_engage",
        "reengage": "re_engage",
        "follow_up": "follow_up",
        "followup": "follow_up",
        "auto": "auto",
    }
    return mapping.get(normalized, "follow_up")


def _coerce_tone(value: str) -> ReplySuggestionTone:
    normalized = value.strip().lower()
    return normalized if normalized in {"professional", "friendly", "urgent", "luxury"} else "friendly"  # type: ignore[return-value]


def _style(text: str, tone: ReplySuggestionTone) -> str:
    normalized = " ".join(text.split())
    if tone == "urgent":
        return normalized.replace("would be most helpful right now", "would help us move this forward quickly")
    if tone == "luxury":
        return normalized.replace("keep this simple", "keep this streamlined").replace("right next move", "best next step")
    if tone == "professional":
        return normalized.replace("Happy to", "I can").replace("keep this easy", "keep this efficient")
    return normalized
