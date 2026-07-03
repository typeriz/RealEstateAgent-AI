from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.auth import require_current_user, require_roles
from app.core.database import get_db
from app.db import (
    create_task,
    create_lead,
    create_lead_interaction,
    get_all_leads,
    get_interactions_for_lead,
    get_lead_by_id,
    save_generation_history,
    update_lead,
    get_notes_for_lead,
    create_lead_note,
    update_lead_note,
    delete_lead_note,
)
from app.schemas.leads import (
    LeadAutomationRunResponse,
    LeadConversionDraftGenerateRequest,
    LeadCreateRequest,
    LeadDraftUpdateRequest,
    LeadFollowUpGenerateRequest,
    LeadInboundCreateRequest,
    LeadIntakeSourceResponse,
    LeadInteractionCreateRequest,
    LeadInteractionResponse,
    LeadNoteResponse,
    LeadReplyRequest,
    LeadReplyResponse,
    LeadResponse,
    LeadSendMessageRequest,
    LeadSendMessageResponse,
    LeadStudioDraftGenerateRequest,
    LeadStudioEventRequest,
    LeadStudioEventResponse,
    LeadStudioMetricSummaryResponse,
    LeadStudioPresetSuggestionResponse,
    ReplySuggestionRequest,
    ReplySuggestionResponse,
    LeadSequenceTemplateResponse,
    LeadSequenceTemplateUpdateRequest,
    LeadSummaryResponse,
    LeadUpdateRequest,
)
from app.schemas.deal_timeline import DealTimelineResponse
from app.schemas.transaction_coordinator import LeadTransactionCoordinatorResponse
from app.schemas.automation import LeadAutomationStateUpdateRequest, ReviewQueueDecisionRequest
from app.schemas.generated_messages import GeneratedMessageResponse
from app.schemas.recommendations import RecommendationResponse
from app.services.generator import generate_lead_reply
from app.services.lead_automation import run_sequence_automation
from app.services.lead_conversion import build_conversion_snapshot, generate_conversion_draft, persist_conversion_snapshot
from app.services.lead_intake import SOURCE_LABELS, ingest_inbound_lead, list_lead_sources
from app.services.reply_suggestions import generate_reply_suggestions
from app.services.lead_autosend import resolve_review_queue_item, update_lead_automation_state
from app.services.lead_scoring import compute_next_best_action, normalize_preferences
from app.services.lead_sequences import list_sequence_templates, serialize_sequence_template, update_sequence_template
from app.services.lead_communications import generate_lead_studio_draft, refresh_lead_studio_presets_with_ai, send_lead_message, suggest_lead_studio_presets
from app.services.post_lead_create_workflow import run_post_lead_create_workflow
from app.services.deal_timeline import compute_deal_timeline, invalidate_deal_timeline_cache, serialize_deal_timeline
from app.services.transaction_coordinator import compute_transaction_coordinator_snapshot, serialize_transaction_coordinator_snapshot
from app.services.webhook_security import validate_facebook_signature, validate_shared_webhook_secret
from app.services.billing import (
    METRIC_AI_MESSAGES,
    METRIC_LEADS_PROCESSED,
    require_billing_feature,
    track_usage_and_enforce_limit,
)


router = APIRouter(prefix="/leads", tags=["leads"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _serialize_interaction(interaction) -> LeadInteractionResponse:
    return LeadInteractionResponse(
        id=interaction.id,
        lead_id=interaction.lead_id,
        interaction_type=interaction.interaction_type,
        direction=interaction.direction or "internal",
        channel=interaction.channel or "note",
        content=interaction.content,
        metadata=interaction.interaction_metadata or {},
        created_at=_iso(interaction.created_at) or datetime.now(timezone.utc).isoformat(),
    )
    

def _serialize_note(note) -> LeadNoteResponse:
    return LeadNoteResponse(
        id=note.id,
        lead_id=note.lead_id,
        team_id=note.team_id,
        author_id=note.author_id,
        content=note.content,
        source=note.source,
        is_pinned=note.is_pinned,
        tags=note.tags or [],
        created_at=_iso(note.created_at) or datetime.now(timezone.utc).isoformat(),
        updated_at=_iso(note.updated_at) or datetime.now(timezone.utc).isoformat(),
    )


VALID_STAGES = {"new", "contacted", "qualified", "nurturing", "appointment_set", "active_buyer", "active_seller", "touring", "offer", "closed", "lost"}


def _serialize_lead(lead, interactions=None, notes=None) -> LeadResponse:
    stage = lead.status if lead.status in VALID_STAGES else "new"
    interaction_items = interactions or []
    snapshot = build_conversion_snapshot(lead, interaction_items)
    next_best_action = compute_next_best_action(
        name=lead.lead_name,
        stage=stage,
        next_follow_up_at=lead.next_follow_up_at,
        heat_score=snapshot.score_category,
    )
    return LeadResponse(
        id=lead.id,
        team_id=lead.team_id,
        assigned_agent_id=lead.assigned_agent_id,
        assigned_agent_email=lead.assigned_agent_email,
        name=lead.lead_name,
        phone=lead.phone,
        email=lead.email,
        budget=lead.budget,
        preferences=normalize_preferences(lead.preferences),
        stage=stage,
        heat_score=snapshot.score_category,
        notes=lead.notes,
        property_address=lead.property_address,
        source=lead.source,
        last_contacted_at=_iso(lead.last_contacted_at),
        next_follow_up_at=_iso(lead.next_follow_up_at),
        next_best_action=next_best_action,
        created_at=_iso(lead.created_at) or datetime.now(timezone.utc).isoformat(),
        updated_at=_iso(lead.updated_at),
        latest_reply=lead.reply,
        latest_message_preview=snapshot.latest_message_preview,
        unread_count=snapshot.unread_count,
        reply_needed=snapshot.reply_needed,
        ai_summary=snapshot.ai_summary,
        tags=snapshot.tags,
        qualification_summary=snapshot.qualification,
        score_details={"category": snapshot.score_category, "value": snapshot.score_value, "reason": snapshot.score_reason},
        next_best_actions=snapshot.next_best_actions,
        follow_up_sequence=snapshot.follow_up_sequence,
        appointment_intent=snapshot.appointment_intent,
        conversation_messages=snapshot.conversation_messages,
        interactions=[_serialize_interaction(item) for item in interaction_items],
        crm_notes=[_serialize_note(item) for item in (notes or [])],
        recommendations=[
            RecommendationResponse(
                id=f"lead-{lead.id}-action",
                title=next_best_action,
                reason=snapshot.score_reason,
                priority="high" if snapshot.score_category == "hot" else "medium",
                related_entity_type="lead",
                related_entity_id=lead.id,
                cta_label="Open lead",
            )
        ],
        followup_drafts=[GeneratedMessageResponse(**draft) for draft in (lead.followup_drafts or [])],
    )


def _serialize_preferences_for_storage(value):
    if value is None:
        return None
    if isinstance(value, list):
        return ", ".join(item.strip() for item in value if item and item.strip())
    return value


def _ensure_lead_access(lead, current_user) -> None:
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    if lead.team_id and lead.team_id != current_user.team_id:
        raise HTTPException(status_code=404, detail="Lead not found")
    if current_user.role == "agent" and lead.assigned_agent_id not in {None, current_user.id} and (lead.assigned_agent_email or "").lower() != current_user.email.lower():
        raise HTTPException(status_code=403, detail="You do not have access to this lead")


@router.get("/intake/sources", response_model=list[LeadIntakeSourceResponse])
def get_lead_intake_sources():
    return [LeadIntakeSourceResponse(**item) for item in list_lead_sources()]


@router.post("/intake", response_model=LeadResponse)
def ingest_lead_route(request: LeadInboundCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_LEADS_PROCESSED)
    lead = ingest_inbound_lead(
        db,
        source=request.source,
        payload=request.payload,
        sequence_template_id=request.sequence_template_id,
    )
    lead.team_id = current_user.team_id
    lead.assigned_agent_id = current_user.id if current_user.role == "agent" else lead.assigned_agent_id
    lead.assigned_agent_email = current_user.email if current_user.role == "agent" else lead.assigned_agent_email
    lead.agent_name = current_user.full_name or current_user.username
    db.commit()
    return _serialize_lead(lead, get_interactions_for_lead(db, lead.id), get_notes_for_lead(db, lead.id))


@router.post("/webhooks/{source}", response_model=LeadResponse)
async def ingest_source_webhook(
    source: str,
    request: Request,
    sequence_template_id: str | None = Query(default="new-lead-speed-to-lead"),
    x_webhook_secret: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    normalized_source = source.strip().lower()
    if normalized_source not in {key for key in SOURCE_LABELS if key != "manual"}:
        raise HTTPException(status_code=404, detail="Unsupported lead source")
    raw_body = await request.body()
    if normalized_source == "facebook":
        validate_facebook_signature(x_hub_signature_256, raw_body, request=request)
    else:
        validate_shared_webhook_secret(x_webhook_secret, request=request)
    payload = await request.json()
    lead = ingest_inbound_lead(
        db,
        source=normalized_source,
        payload=payload,
        sequence_template_id=sequence_template_id,
    )
    current_user = getattr(request.state, "current_user", None)
    if current_user is not None:
        lead.team_id = current_user.team_id
        if current_user.role == "agent":
            lead.assigned_agent_id = current_user.id
            lead.assigned_agent_email = current_user.email
        lead.agent_name = current_user.full_name or current_user.username
        db.commit()
        db.refresh(lead)
    return _serialize_lead(lead, get_interactions_for_lead(db, lead.id), get_notes_for_lead(db, lead.id))


@router.get("/sequence-templates", response_model=list[LeadSequenceTemplateResponse])
def get_sequence_templates(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    return [LeadSequenceTemplateResponse(**serialize_sequence_template(item)) for item in list_sequence_templates(db)]


@router.put("/sequence-templates/{template_id}", response_model=LeadSequenceTemplateResponse)
def update_sequence_template_route(
    template_id: str,
    request: LeadSequenceTemplateUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead")),
):
    template = update_sequence_template(db, template_id, request.model_dump(exclude_none=True))
    if template is None:
        raise HTTPException(status_code=404, detail="Sequence template not found")
    return LeadSequenceTemplateResponse(**serialize_sequence_template(template))


@router.post("/automation/run", response_model=LeadAutomationRunResponse)
def run_lead_automation(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "automation_execution")
    return LeadAutomationRunResponse(**run_sequence_automation(db, limit=limit, team_id=current_user.team_id))


@router.put("/{lead_id}/automation-state", response_model=LeadResponse)
def update_lead_automation_state_route(lead_id: int, request: LeadAutomationStateUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "automation_center")
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    try:
        lead = update_lead_automation_state(
            db,
            lead_id=lead_id,
            team_id=current_user.team_id,
            enabled=request.enabled,
            force_manual=request.force_manual,
            require_review=request.require_review,
            pause_reason=request.pause_reason,
            automation_mode=request.automation_mode,
            sequence_template_id=request.sequence_template_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _serialize_lead(lead, get_interactions_for_lead(db, lead_id), get_notes_for_lead(db, lead_id))


@router.post("/{lead_id}/followup-drafts/{draft_id}/review", response_model=LeadResponse)
def resolve_review_queue_item_route(
    lead_id: int,
    draft_id: str,
    request: ReviewQueueDecisionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "approvals")
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    try:
        resolved = resolve_review_queue_item(
            db,
            lead_id=lead_id,
            draft_id=draft_id,
            action=request.action,
            provider=request.provider,
            team_id=current_user.team_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422 if "phone number" in str(exc).lower() else 404, detail=str(exc)) from exc
    lead = resolved["lead"]
    return _serialize_lead(lead, get_interactions_for_lead(db, lead_id), get_notes_for_lead(db, lead_id))


@router.get("/", response_model=list[LeadSummaryResponse])
def list_leads(
    stage: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    leads = get_all_leads(
        db,
        team_id=current_user.team_id,
        stage=stage,
        search=search,
        assigned_agent_id=current_user.id if current_user.role == "agent" else None,
        assigned_agent_email=current_user.email if current_user.role == "agent" else None,
    )
    responses = []
    for lead in leads:
        interactions = get_interactions_for_lead(db, lead.id)
        snapshot = build_conversion_snapshot(lead, interactions)
        responses.append(
            LeadSummaryResponse(
            id=lead.id,
            team_id=lead.team_id,
            assigned_agent_id=lead.assigned_agent_id,
            assigned_agent_email=lead.assigned_agent_email,
            name=lead.lead_name,
            phone=lead.phone,
            email=lead.email,
            budget=lead.budget,
            preferences=normalize_preferences(lead.preferences),
            stage=lead.status if lead.status in VALID_STAGES else "new",
            heat_score=snapshot.score_category,
            notes=lead.notes,
            property_address=lead.property_address,
            source=lead.source,
            last_contacted_at=_iso(lead.last_contacted_at),
            next_follow_up_at=_iso(lead.next_follow_up_at),
            next_best_action=compute_next_best_action(
                name=lead.lead_name,
                stage=lead.status,
                next_follow_up_at=lead.next_follow_up_at,
                heat_score=snapshot.score_category,
            ),
            created_at=_iso(lead.created_at) or datetime.now(timezone.utc).isoformat(),
            latest_message_preview=snapshot.latest_message_preview,
            unread_count=snapshot.unread_count,
            reply_needed=snapshot.reply_needed,
            ai_summary=snapshot.ai_summary,
            tags=snapshot.tags,
            score_details={
                "category": snapshot.score_category,
                "value": snapshot.score_value,
                "reason": snapshot.score_reason,
            },
        )
        )
    return responses


@router.post("/", response_model=LeadResponse)
def create_lead_route(request: LeadCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_LEADS_PROCESSED)
    payload = {
        "lead_name": request.name,
        "lead_message": request.lead_message,
        "property_address": request.property_address or "",
        "agent_name": request.agent_name,
        "team_id": current_user.team_id,
        "assigned_agent_id": current_user.id if current_user.role == "agent" else None,
        "assigned_agent_email": current_user.email if current_user.role == "agent" else None,
        "email": request.email,
        "status": request.stage,
        "source": request.source,
        "budget": request.budget,
        "phone": request.phone,
        "preferences": _serialize_preferences_for_storage(request.preferences),
        "notes": request.notes,
        "last_contacted_at": request.last_contacted_at,
        "next_follow_up_at": request.next_follow_up_at,
        "reply": request.reply,
    }
    lead = create_lead(db, payload)
    snapshot = build_conversion_snapshot(lead, [])
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    run_post_lead_create_workflow(
        db,
        lead=lead,
        actor_context={
            "team_id": current_user.team_id,
            "user_id": current_user.id,
            "user_name": current_user.full_name or current_user.username,
        },
        ensure_sequence=True,
        ensure_first_response_draft=True,
    )
    return _serialize_lead(lead, interactions=None, notes=get_notes_for_lead(db, lead.id))


@router.get("/{lead_id}", response_model=LeadResponse)
def get_lead_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    return _serialize_lead(lead, get_interactions_for_lead(db, lead_id), get_notes_for_lead(db, lead_id))


@router.get("/{lead_id}/deal-timeline", response_model=DealTimelineResponse)
def get_lead_deal_timeline_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    bundle = compute_deal_timeline(db, lead_id=lead_id, team_id=current_user.team_id)
    return serialize_deal_timeline(bundle)


@router.get("/{lead_id}/transaction-coordinator", response_model=LeadTransactionCoordinatorResponse)
def get_lead_transaction_coordinator_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    snapshot = compute_transaction_coordinator_snapshot(db, lead_id=lead_id, team_id=current_user.team_id)
    return serialize_transaction_coordinator_snapshot(snapshot)


@router.put("/{lead_id}", response_model=LeadResponse)
def update_lead_route(lead_id: int, request: LeadUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    existing = get_lead_by_id(db, lead_id)
    _ensure_lead_access(existing, current_user)
    payload = request.model_dump(exclude_none=True)
    if "name" in payload:
        payload["lead_name"] = payload.pop("name")
    if "stage" in payload:
        payload["status"] = payload.pop("stage")
    if "preferences" in payload:
        payload["preferences"] = _serialize_preferences_for_storage(payload["preferences"])
    lead = update_lead(db, lead_id, payload)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead_id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    invalidate_deal_timeline_cache(lead_id=lead_id, team_id=current_user.team_id)
    return _serialize_lead(lead, get_interactions_for_lead(db, lead_id), get_notes_for_lead(db, lead_id))


@router.post("/{lead_id}/interactions", response_model=LeadInteractionResponse)
def add_lead_interaction_route(lead_id: int, request: LeadInteractionCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    interaction = create_lead_interaction(
        db,
        {
            "lead_id": lead_id,
            "interaction_type": request.interaction_type,
            "direction": request.direction,
            "channel": request.channel or ("email" if request.interaction_type == "email" else "call" if request.interaction_type == "call" else "text" if request.interaction_type == "note" and request.direction != "internal" else "note"),
            "content": request.content,
            "interaction_metadata": request.metadata,
        },
    )
    updated_lead = get_lead_by_id(db, lead_id)
    if updated_lead is not None:
        if request.direction == "inbound":
            updated_lead.last_inbound_at = datetime.now(timezone.utc)
        elif request.direction == "outbound":
            updated_lead.last_contacted_at = datetime.now(timezone.utc)
        snapshot = build_conversion_snapshot(updated_lead, get_interactions_for_lead(db, lead_id))
        persist_conversion_snapshot(updated_lead, snapshot)
        db.commit()
    invalidate_deal_timeline_cache(lead_id=lead_id, team_id=current_user.team_id)
    return _serialize_interaction(interaction)


@router.get("/{lead_id}/notes", response_model=list[LeadNoteResponse])
def get_lead_notes_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    notes = get_notes_for_lead(db, lead_id, team_id=current_user.team_id)
    return [_serialize_note(note) for note in notes]


@router.post("/{lead_id}/notes", response_model=LeadNoteResponse)
def add_lead_note_route(lead_id: int, content: str = Body(..., embed=True), db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    note = create_lead_note(db, lead_id=lead_id, team_id=current_user.team_id, author_id=current_user.id, content=content, source="manual")
    invalidate_deal_timeline_cache(lead_id=lead_id, team_id=current_user.team_id)
    return _serialize_note(note)


@router.put("/{lead_id}/notes/{note_id}", response_model=LeadNoteResponse)
def update_lead_note_route(lead_id: int, note_id: int, content: str = Body(..., embed=True), db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    note = update_lead_note(db, note_id=note_id, team_id=current_user.team_id, updates={"content": content})
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    invalidate_deal_timeline_cache(lead_id=lead_id, team_id=current_user.team_id)
    return _serialize_note(note)


@router.delete("/{lead_id}/notes/{note_id}")
def delete_lead_note_route(lead_id: int, note_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    success = delete_lead_note(db, note_id=note_id, team_id=current_user.team_id)
    if not success:
        raise HTTPException(status_code=404, detail="Note not found")
    invalidate_deal_timeline_cache(lead_id=lead_id, team_id=current_user.team_id)
    return {"status": "ok"}


@router.post("/{lead_id}/messages/send", response_model=LeadSendMessageResponse)
def send_lead_message_route(
    lead_id: int,
    request: LeadSendMessageRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    payload = send_lead_message(
        db,
        lead=lead,
        channel=request.channel,
        body=request.body,
        subject=request.subject,
        provider=request.provider,
        context={
            "team_id": current_user.team_id,
            "user_id": current_user.id,
            "user_email": current_user.email,
            "user_role": current_user.role,
            "session_id": None,
        },
    )
    return LeadSendMessageResponse(**payload)


@router.post("/{lead_id}/draft-follow-up", response_model=LeadReplyResponse)
def draft_follow_up_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id, team_id=current_user.team_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    _ensure_lead_access(lead, current_user)
    require_billing_feature(db, current_user, "smart_drafts")
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_AI_MESSAGES)

    reply = generate_lead_reply(
        LeadReplyRequest(
            lead_name=lead.lead_name,
            lead_message=lead.lead_message or "Following up on your interest.",
            property_address=lead.property_address or "the property",
            agent_name=lead.agent_name or "Agent",
            email=lead.email,
            source=lead.source,
            status=lead.status,
            budget=lead.budget,
            phone=lead.phone,
            preferences=_serialize_preferences_for_storage(lead.preferences),
            notes=lead.notes,
            next_follow_up_at=lead.next_follow_up_at,
        )
    )
    drafts = list(lead.followup_drafts or [])
    drafts.append(
        GeneratedMessageResponse(
            id=f"lead-draft-{uuid4().hex[:10]}",
            type="followup",
            subject=f"Follow-up for {lead.lead_name}",
            body=reply,
            tone="warm",
            channel="email",
            template="follow_up",
            status="draft",
        ).model_dump()
    )
    lead.followup_drafts = drafts
    lead.reply = reply
    lead.last_contacted_at = datetime.now(timezone.utc)
    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead_id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    save_generation_history("lead", {"lead_id": lead.id}, {"reply": reply})
    return LeadReplyResponse(id=lead.id, reply=reply)


@router.post("/{lead_id}/followup-drafts/generate", response_model=GeneratedMessageResponse)
def generate_follow_up_draft_route(
    lead_id: int,
    request: LeadFollowUpGenerateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    require_billing_feature(db, current_user, "smart_drafts")
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_AI_MESSAGES)

    reply = generate_lead_reply(
        LeadReplyRequest(
            lead_name=lead.lead_name,
            lead_message=lead.lead_message or "Following up on your interest.",
            property_address=lead.property_address or "the property",
            agent_name=lead.agent_name or "Agent",
            email=lead.email,
            source=lead.source,
            status=lead.status,
            budget=lead.budget,
            phone=lead.phone,
            preferences=_serialize_preferences_for_storage(lead.preferences),
            notes=f"{lead.notes or ''}\nTone: {request.tone}".strip(),
            next_follow_up_at=lead.next_follow_up_at,
        )
    )
    draft = GeneratedMessageResponse(
        id=f"lead-draft-{uuid4().hex[:10]}",
        type="followup",
        subject=f"{request.tone.title()} follow-up for {lead.lead_name}",
        body=reply,
        tone=request.tone,
        channel="email",
        template="follow_up",
        status="draft",
    )
    drafts = list(lead.followup_drafts or [])
    drafts.append(draft.model_dump())
    lead.followup_drafts = drafts
    lead.reply = reply
    lead.last_contacted_at = datetime.now(timezone.utc)
    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead_id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    save_generation_history("lead", {"lead_id": lead.id, "tone": request.tone}, draft.model_dump())
    return draft


@router.post("/{lead_id}/smart-drafts/generate", response_model=GeneratedMessageResponse)
def generate_smart_draft_route(
    lead_id: int,
    request: LeadConversionDraftGenerateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    require_billing_feature(db, current_user, "smart_drafts")
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_AI_MESSAGES)

    interactions = get_interactions_for_lead(db, lead_id)
    snapshot = build_conversion_snapshot(lead, interactions)
    draft = generate_conversion_draft(
        lead=lead,
        snapshot=snapshot,
        channel=request.channel,
        tone=request.tone,
        draft_kind=request.draft_kind,
    )
    drafts = list(lead.followup_drafts or [])
    drafts.append(draft.model_dump())
    lead.followup_drafts = drafts
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    return draft


@router.post("/{lead_id}/studio-drafts/generate", response_model=GeneratedMessageResponse)
def generate_lead_studio_draft_route(
    lead_id: int,
    request: LeadStudioDraftGenerateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    require_billing_feature(db, current_user, "smart_drafts")
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_AI_MESSAGES)

    draft = generate_lead_studio_draft(
        lead=lead,
        draft_kind=request.draft_kind,
        tone=request.tone,
        goal=request.goal,
        extra_instructions=request.extra_instructions,
    )
    drafts = list(lead.followup_drafts or [])
    drafts.append(draft.model_dump())
    lead.followup_drafts = drafts
    studio_events = list(lead.studio_events or [])
    studio_events.append(
        {
            "event_type": "draft_generated",
            "preset_id": None,
            "draft_kind": request.draft_kind,
            "tone": request.tone,
            "metadata": {"source": "studio-generate"},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    lead.studio_events = studio_events
    interactions = get_interactions_for_lead(db, lead_id)
    snapshot = build_conversion_snapshot(lead, interactions)
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(lead)
    save_generation_history(
        "lead",
        {
            "lead_id": lead.id,
            "draft_kind": request.draft_kind,
            "tone": request.tone,
            "goal": request.goal,
        },
        draft.model_dump(),
    )
    return draft


@router.get("/analytics/studio-metrics", response_model=list[LeadStudioMetricSummaryResponse])
def list_global_lead_studio_metrics_route(
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    leads = get_all_leads(db)
    visible_leads = []
    for lead in leads:
        try:
            _ensure_lead_access(lead, current_user)
            visible_leads.append(lead)
        except HTTPException:
            continue
    metrics: dict[str, dict[str, Any]] = {}
    for lead in visible_leads:
        _accumulate_studio_metrics(metrics, lead.id, list(lead.studio_events or []))
    return _serialize_studio_metric_buckets(metrics)


@router.get("/{lead_id}/studio-presets", response_model=list[LeadStudioPresetSuggestionResponse])
def list_lead_studio_presets_route(
    lead_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    return suggest_lead_studio_presets(lead=lead)


@router.post("/{lead_id}/studio-presets/refresh", response_model=list[LeadStudioPresetSuggestionResponse])
def refresh_lead_studio_presets_route(
    lead_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    require_billing_feature(db, current_user, "smart_drafts")
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_AI_MESSAGES)
    return refresh_lead_studio_presets_with_ai(lead=lead)


@router.post("/{lead_id}/studio-events", response_model=LeadStudioEventResponse)
def create_lead_studio_event_route(
    lead_id: int,
    request: LeadStudioEventRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    events = list(lead.studio_events or [])
    event = {
        "event_type": request.event_type,
        "preset_id": request.preset_id,
        "draft_kind": request.draft_kind,
        "tone": request.tone,
        "metadata": request.metadata or {},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    events.append(event)
    lead.studio_events = events
    db.commit()
    db.refresh(lead)
    return LeadStudioEventResponse(**event)


def _accumulate_studio_metrics(metrics: dict[str, dict[str, Any]], lead_id: int, events: list[dict[str, Any]]) -> None:
    for event in events:
        preset_id = str(event.get("preset_id") or "unknown")
        bucket = metrics.setdefault(
            preset_id,
            {
                "preset_id": preset_id,
                "lead_ids": set(),
                "selected_count": 0,
                "generated_count": 0,
                "edited_saved_count": 0,
                "mail_opened_count": 0,
                "sent_ready_count": 0,
                "sent_count": 0,
            },
        )
        cast_lead_ids = bucket["lead_ids"]
        cast_lead_ids.add(lead_id)
        event_type = event.get("event_type")
        if event_type == "preset_selected":
            bucket["selected_count"] += 1
        elif event_type == "draft_generated":
            bucket["generated_count"] += 1
        elif event_type == "draft_edited_saved":
            bucket["edited_saved_count"] += 1
        elif event_type == "mail_opened":
            bucket["mail_opened_count"] += 1
        elif event_type == "draft_sent_ready":
            bucket["sent_ready_count"] += 1
        elif event_type == "draft_sent":
            bucket["sent_count"] += 1


def _serialize_studio_metric_buckets(metrics: dict[str, dict[str, Any]]) -> list[LeadStudioMetricSummaryResponse]:
    output: list[LeadStudioMetricSummaryResponse] = []
    for bucket in metrics.values():
        selected_count = int(bucket["selected_count"])
        mail_opened_count = int(bucket["mail_opened_count"])
        sent_count = int(bucket["sent_count"])
        output.append(
            LeadStudioMetricSummaryResponse(
                preset_id=str(bucket["preset_id"]),
                lead_count=len(bucket["lead_ids"]),
                selected_count=selected_count,
                generated_count=int(bucket["generated_count"]),
                edited_saved_count=int(bucket["edited_saved_count"]),
                mail_opened_count=mail_opened_count,
                sent_ready_count=int(bucket["sent_ready_count"]),
                sent_count=sent_count,
                mail_open_rate=(mail_opened_count / selected_count) if selected_count else 0.0,
                sent_rate=(sent_count / selected_count) if selected_count else 0.0,
            )
        )
    return sorted(output, key=lambda item: (item.sent_count, item.mail_opened_count, item.selected_count), reverse=True)


@router.get("/{lead_id}/studio-metrics", response_model=list[LeadStudioMetricSummaryResponse])
def list_lead_studio_metrics_route(
    lead_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    metrics: dict[str, dict[str, Any]] = {}
    _accumulate_studio_metrics(metrics, lead.id, list(lead.studio_events or []))
    return _serialize_studio_metric_buckets(metrics)


@router.post("/{lead_id}/reply-suggestions", response_model=list[ReplySuggestionResponse])
def generate_reply_suggestions_route(
    lead_id: int,
    request: ReplySuggestionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    require_billing_feature(db, current_user, "reply_suggestions")
    track_usage_and_enforce_limit(db, current_user.team_id, METRIC_AI_MESSAGES)

    interactions = get_interactions_for_lead(db, lead_id)
    snapshot = build_conversion_snapshot(lead, interactions)
    return generate_reply_suggestions(
        db=db,
        lead=lead,
        snapshot=snapshot,
        request=request,
        team_id=current_user.team_id,
        user_id=current_user.id,
    )


@router.get("/{lead_id}/followup-drafts", response_model=list[GeneratedMessageResponse])
def list_follow_up_drafts_route(lead_id: int, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)
    return [GeneratedMessageResponse(**draft) for draft in (lead.followup_drafts or [])]


@router.put("/{lead_id}/followup-drafts/{draft_id}", response_model=GeneratedMessageResponse)
def update_follow_up_draft_route(
    lead_id: int,
    draft_id: str,
    request: LeadDraftUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    lead = get_lead_by_id(db, lead_id)
    _ensure_lead_access(lead, current_user)

    drafts = list(lead.followup_drafts or [])
    updated_draft = None
    for index, draft in enumerate(drafts):
        if draft.get("id") != draft_id:
            continue
        if request.subject is not None:
            draft["subject"] = request.subject
        if request.body is not None:
            draft["body"] = request.body
        if request.tone is not None:
            draft["tone"] = request.tone
        if request.status is not None:
            draft["status"] = request.status
        drafts[index] = draft
        updated_draft = draft
        break

    if updated_draft is None:
        raise HTTPException(status_code=404, detail="Follow-up draft not found")

    lead.followup_drafts = drafts
    studio_events = list(lead.studio_events or [])
    studio_event_type = "draft_edited_saved"
    if request.status == "sent-ready":
        studio_event_type = "draft_sent_ready"
        lead.reply = updated_draft["body"]
    if request.status == "sent":
        studio_event_type = "draft_sent"
        lead.reply = updated_draft["body"]
        lead.last_contacted_at = datetime.now(timezone.utc)
        draft_channel = (updated_draft.get("channel") or "email").lower()
        if request.log_interaction:
            create_lead_interaction(
                db,
                {
                    "lead_id": lead.id,
                    "interaction_type": "email" if draft_channel == "email" else "note",
                    "direction": "outbound",
                    "channel": "email" if draft_channel == "email" else "text",
                    "content": updated_draft["body"],
                    "interaction_metadata": {"draft_id": draft_id},
                },
            )
        if lead.next_follow_up_at is None:
            create_task(
                db,
                {
                    "title": f"Check back with {lead.lead_name}",
                    "due_date": datetime.now(timezone.utc) + timedelta(days=3),
                    "priority": "medium",
                    "status": "open",
                    "related_entity_type": "lead",
                    "related_entity_id": lead.id,
                    "notes": "Auto-created after logging the outbound follow-up as sent.",
                },
            )
    studio_events.append(
        {
            "event_type": studio_event_type,
            "preset_id": None,
            "draft_kind": (updated_draft.get("metadata") or {}).get("studio_draft_kind"),
            "tone": updated_draft.get("tone"),
            "metadata": {"draft_id": draft_id},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    lead.studio_events = studio_events
    db.commit()
    db.refresh(lead)
    return GeneratedMessageResponse(**updated_draft)


@router.post("/reply", response_model=LeadReplyResponse)
def reply_to_lead(
    request: LeadReplyRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    reply = generate_lead_reply(request)
    payload = {
        "lead_name": request.lead_name,
        "lead_message": request.lead_message,
        "property_address": request.property_address,
        "agent_name": request.agent_name,
        "team_id": current_user.team_id,
        "email": request.email,
        "status": request.status,
        "source": request.source,
        "budget": request.budget,
        "phone": request.phone,
        "preferences": _serialize_preferences_for_storage(request.preferences),
        "notes": request.notes,
        "next_follow_up_at": request.next_follow_up_at,
        "last_contacted_at": datetime.now(timezone.utc),
        "reply": reply,
    }
    if current_user.role == "agent":
        payload["assigned_agent_id"] = current_user.id
        payload["assigned_agent_email"] = current_user.email
        payload["agent_name"] = current_user.full_name or current_user.username or request.agent_name
    lead = create_lead(db, payload)
    create_lead_interaction(db, {"lead_id": lead.id, "interaction_type": "email", "content": reply})
    snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
    persist_conversion_snapshot(lead, snapshot)
    db.commit()
    save_generation_history("lead", request.model_dump(), {"id": lead.id, "reply": reply})
    return LeadReplyResponse(id=lead.id, reply=reply)
