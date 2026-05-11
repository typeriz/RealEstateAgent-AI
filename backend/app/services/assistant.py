from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
from typing import Any, AsyncIterator
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import get_lead_by_id, get_listing_by_id
from app.db.models import User
from app.models.assistant_action import AssistantAction
from app.models.assistant_attachment import AssistantAttachment
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_email_draft import AssistantEmailDraft
from app.models.assistant_message import AssistantMessage
from app.models.assistant_preference import AssistantPreference
from app.models.assistant_session import AssistantSession
from app.models.agent_run import AgentRun
from app.models.agent_run_step import AgentRunStep
from app.models.lead import Lead
from app.models.listing import Listing
from app.models.task import Task
from app.schemas.assistant import (
    AssistantActionCardResponse,
    AssistantAttachmentResponse,
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantContext,
    AssistantMessageCreateRequest,
    AssistantMessageResponse,
    AssistantPreferenceResponse,
    AssistantPreferenceUpdateRequest,
    AssistantProviderStatusResponse,
    AssistantSessionSummaryResponse,
    AssistantSessionCreateRequest,
    AssistantSessionUpdateRequest,
    AssistantSessionResponse,
)
from app.services.assistant_llm import (
    AssistantStreamCancelled,
    configured_provider_name,
    fallback_provider_name,
    generate_json_response,
    model_for_provider,
    parse_json_payload,
    provider_is_configured,
    provider_status_snapshot,
    stream_json_response,
    SUPPORTED_PROVIDER_IDS,
)
from app.services.assistant_stream_control import stream_registry
from app.services.assistant_attachments import (
    list_message_attachments,
    list_session_attachments,
    link_attachments_to_message,
)
from app.services.assistant_calendar_intents import (
    CALENDAR_CREATE_PHRASES,
    CALENDAR_CREATE_TERM_PATTERN,
    CALENDAR_CREATE_TERMS,
    CALENDAR_LOOKUP_TERM_PATTERN,
    CALENDAR_LOOKUP_TERMS,
    calendar_event_label,
    calendar_event_title,
)
from app.services.assistant_crm_updates import build_crm_update_plan, is_crm_update_request
from app.services.assistant_daily_ops import build_daily_ops_plan, build_lead_message_action_arguments, is_daily_ops_request
from app.services.assistant_download_review import infer_download_category_hint, infer_review_mode
from app.services.assistant_lead_creation import build_lead_creation_plan, is_lead_creation_request
from app.services.assistant_auto_mode import execution_label, get_action_policy, normalize_auto_mode
from app.services.assistant_learning import (
    build_learning_insights,
    reconcile_learning_state,
    record_assistant_action_confirmation,
    record_assistant_action_created,
    record_recommendation_feedback,
    reset_learning_profile,
)
from app.services.assistant_operator_policy import build_operator_system_prompt
from app.services.assistant_page_review import build_page_context_summary
from app.services.assistant_tools import execute_tool, tool_manifest
from app.services.billing import METRIC_AI_MESSAGES, require_billing_feature_for_team, track_usage_and_enforce_limit
from app.services.intelligence_service import sync_lead_intelligence, sync_document_intelligence
from app.services.assistant_context import get_global_assistant_context
from app.services.assistant_agent_runtime import (
    attach_run_to_message,
    build_active_run_fields,
    classify_agent_runtime_request,
    execute_agent_runtime_turn,
    get_active_run,
    serialize_agent_run,
)
from app.services.assistant_orchestrator import (
    OrchestrationTrace,
    OrchestrationStep,
    build_tool_result_context,
    should_halt_on_step,
)
from app.services.california_real_estate_kb import (
    build_grounded_ca_real_estate_answer,
    kb_match_needs_web_fallback,
    search_ca_real_estate_kb,
)
from app.services.document_intelligence import (
    analyze_document_intelligence,
    build_document_intelligence_answer,
)
from app.services.document_kb_comparison import (
    analyze_document_against_ca_real_estate_kb,
    build_document_kb_comparison_answer,
)
from app.services.deal_timeline import build_deal_timeline_answer, compute_deal_timeline
from app.services.transaction_coordinator import build_transaction_coordinator_answer, compute_transaction_coordinator_snapshot
from app.services.policy_lab import get_active_policy_runtime, policy_prompt_overlay


logger = logging.getLogger(__name__)

try:
    ASSISTANT_LOCAL_TZ = ZoneInfo(settings.app_timezone)
except ZoneInfoNotFoundError:
    ASSISTANT_LOCAL_TZ = datetime.now().astimezone().tzinfo or timezone.utc

RETIRED_OLLAMA_MODELS = {
    "qwen3.6:27b-q4_K_M",
    "qwen36-27b-gpu:latest",
    "qwen3.6:latest",
    "qwen3.5:9b",
    "qwen3-coder:30b-a3b-q4_K_M",
    "gemma4-26b-unsloth:latest",
    "gemma4:26b",
    "gemma4-xl:latest",
    "gemma4:e4b",
}

DOCUMENT_INFORMATIONAL_TOOLS = {
    "getDocumentContent",
    "analyzeDocumentIntelligence",
    "compareDocumentToKnowledgeBase",
    "searchCaliforniaRealEstateKnowledgeBase",
    "reviewManagedDownload",
    "reviewCurrentPage",
}
DOCUMENT_FOLLOWUP_TOOLS = {
    "createTask",
    "updateTask",
}
DOCUMENT_TURN_STATE_KEY = "document_turn_state"


@dataclass
class DocumentTurnExecutionState:
    informational_action_ids: list[str] = field(default_factory=list)
    followup_action_ids: list[str] = field(default_factory=list)
    dedupe_results: list[dict[str, Any]] = field(default_factory=list)
    task_failures: list[str] = field(default_factory=list)
    document_origin_context: dict[str, Any] = field(default_factory=dict)


def _iso(value) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if hasattr(value, "isoformat"):
        res = value.isoformat()
        if "+" not in res and "Z" not in res:
            res += "Z"
        return res.replace("+00:00", "Z")
    return str(value)


def _normalize_preferred_provider(provider: str | None) -> str | None:
    if provider is None:
        return None
    normalized = provider.lower().strip()
    if not normalized:
        return None
    if normalized in SUPPORTED_PROVIDER_IDS:
        return normalized
    return configured_provider_name()


def _normalize_preferred_model(provider: str | None, model: str | None) -> str | None:
    if model is None:
        return None
    normalized_provider = _normalize_preferred_provider(provider)
    normalized_model = model.strip()
    if not normalized_model:
        return None
    if normalized_provider == "ollama" and normalized_model in RETIRED_OLLAMA_MODELS:
        return settings.assistant_model or settings.llm_default_model or settings.ollama_model
    if normalized_provider == "ollama" and normalized_model == "deterministic-fallback":
        return settings.assistant_model or settings.llm_default_model
    if normalized_provider == "nvidia" and normalized_model == "deterministic-fallback":
        return settings.nvidia_model
    if normalized_provider == "fallback" and normalized_model in {
        settings.assistant_model or settings.llm_default_model,
        settings.llm_default_model,
        settings.ollama_model,
        settings.nvidia_model,
    }:
        return "deterministic-fallback"
    return normalized_model


def _append_unique(values: list[str], value: str | None) -> None:
    normalized = str(value or "").strip()
    if normalized and normalized not in values:
        values.append(normalized)


def _load_document_turn_state(message: AssistantMessage) -> DocumentTurnExecutionState:
    metadata = dict(message.message_metadata or {})
    raw_state = metadata.get(DOCUMENT_TURN_STATE_KEY)
    if not isinstance(raw_state, dict):
        return DocumentTurnExecutionState()
    return DocumentTurnExecutionState(
        informational_action_ids=[str(item) for item in raw_state.get("informational_action_ids", []) if str(item).strip()],
        followup_action_ids=[str(item) for item in raw_state.get("followup_action_ids", []) if str(item).strip()],
        dedupe_results=[dict(item) for item in raw_state.get("dedupe_results", []) if isinstance(item, dict)],
        task_failures=[str(item) for item in raw_state.get("task_failures", []) if str(item).strip()],
        document_origin_context=dict(raw_state.get("document_origin_context") or {}),
    )


def _store_document_turn_state(message: AssistantMessage, state: DocumentTurnExecutionState) -> None:
    metadata = dict(message.message_metadata or {})
    metadata[DOCUMENT_TURN_STATE_KEY] = {
        "informational_action_ids": list(state.informational_action_ids),
        "followup_action_ids": list(state.followup_action_ids),
        "dedupe_results": list(state.dedupe_results),
        "task_failures": list(state.task_failures),
        "document_origin_context": dict(state.document_origin_context),
    }
    message.message_metadata = metadata


def _is_document_followup_action(
    tool_name: str,
    raw_input: dict[str, Any] | None = None,
    result_payload: dict[str, Any] | None = None,
    state: DocumentTurnExecutionState | None = None,
) -> bool:
    payload = raw_input or {}
    result = result_payload or {}
    if str(tool_name or "") not in DOCUMENT_FOLLOWUP_TOOLS:
        return False
    if payload.get("source_document_id") or payload.get("source_finding_type") or payload.get("source_finding_key"):
        return True
    if result.get("duplicate_prevented") is True:
        return True
    if state and state.document_origin_context and result.get("task_id"):
        return True
    return False


def _action_sort_bucket(action: AssistantAction) -> tuple[int, str]:
    if action.tool_name in DOCUMENT_INFORMATIONAL_TOOLS:
        return (0, action.tool_name)
    if _is_document_followup_action(
        action.tool_name,
        raw_input=dict(action.input_payload or {}),
        result_payload=dict(action.result_payload or {}),
    ):
        return (1, action.tool_name)
    return (2, action.tool_name)


def _ordered_message_actions(message: AssistantMessage, actions: list[AssistantAction]) -> list[AssistantAction]:
    state = _load_document_turn_state(message)
    explicit_ids = []
    for action_id in state.informational_action_ids + state.followup_action_ids:
        if action_id not in explicit_ids:
            explicit_ids.append(action_id)
    if explicit_ids:
        order_map = {action_id: index for index, action_id in enumerate(explicit_ids)}
        return sorted(
            actions,
            key=lambda action: (
                0 if action.id in order_map else 1,
                order_map.get(action.id, 10**6),
                *_action_sort_bucket(action),
                _iso(action.created_at),
                action.id,
            ),
        )
    return sorted(actions, key=lambda action: (*_action_sort_bucket(action), _iso(action.created_at), action.id))


def _get_or_create_preferences(
    db: Session,
    team_id: int | None = None,
    user_id: int | None = None,
    *,
    prefer_user_scope: bool = False,
) -> AssistantPreference:
    preference = None
    team_preference = None
    if user_id is not None:
        preference = (
            db.query(AssistantPreference)
            .filter(AssistantPreference.user_id == user_id)
            .order_by(AssistantPreference.id.asc())
            .first()
        )
    if team_id is not None:
        team_preference = (
            db.query(AssistantPreference)
            .filter(AssistantPreference.team_id == team_id, AssistantPreference.user_id.is_(None))
            .order_by(AssistantPreference.id.asc())
            .first()
        )
    if preference is None and not prefer_user_scope:
        preference = team_preference
    if preference is None:
        seed = team_preference if user_id is not None else None
        preference = AssistantPreference(
            user_id=user_id,
            team_id=team_id,
            preferred_provider=seed.preferred_provider if seed else configured_provider_name(),
            preferred_model=seed.preferred_model if seed else None,
            preferred_ollama_model=seed.preferred_ollama_model if seed else None,
            assistant_name=seed.assistant_name if seed else settings.assistant_default_name,
            tone_style=seed.tone_style if seed else settings.assistant_default_tone,
            confirm_high_risk_actions=seed.confirm_high_risk_actions if seed else True,
            assistant_auto_mode=normalize_auto_mode(seed.assistant_auto_mode if seed else "assist"),
            learning_enabled=seed.learning_enabled if seed else True,
        )
        db.add(preference)
        db.commit()
        db.refresh(preference)
    else:
        preferred_provider = _normalize_preferred_provider(preference.preferred_provider) or configured_provider_name()
        preferred_model = _normalize_preferred_model(preferred_provider, preference.preferred_model) or model_for_provider(preferred_provider)
        preferred_ollama_model = (
            _normalize_preferred_model("ollama", preference.preferred_ollama_model)
            if preference.preferred_ollama_model
            else None
        )
        normalized_auto_mode = normalize_auto_mode(preference.assistant_auto_mode)
        if (
            preference.preferred_provider != preferred_provider
            or preference.preferred_model != preferred_model
            or preference.preferred_ollama_model != preferred_ollama_model
            or preference.assistant_auto_mode != normalized_auto_mode
        ):
            preference.preferred_provider = preferred_provider
            preference.preferred_model = preferred_model
            preference.preferred_ollama_model = preferred_ollama_model
            preference.assistant_auto_mode = normalized_auto_mode
            db.commit()
            db.refresh(preference)
    return preference


def _serialize_action(action: AssistantAction) -> AssistantActionCardResponse:
    return AssistantActionCardResponse(
        id=action.id,
        tool_name=action.tool_name,
        title=action.title,
        description=action.description or "",
        status=action.status,  # type: ignore[arg-type]
        requires_confirmation=bool(action.requires_confirmation),
        route=action.route,
        entity_type=action.entity_type,
        entity_id=action.entity_id,
        result_payload=action.result_payload or {},
        error_message=action.error_message,
        created_at=_iso(action.created_at),
    )


def _serialize_attachment(item) -> AssistantAttachmentResponse:
    return AssistantAttachmentResponse(
        id=item.id,
        kind=item.file_kind,  # type: ignore[arg-type]
        source="upload",
        file_name=item.original_filename,
        session_id=item.session_id,
        message_id=item.message_id,
        original_filename=item.original_filename,
        stored_filename=item.stored_filename,
        content_type=item.content_type,
        size_bytes=item.size_bytes,
        url=item.url,
        caption=item.caption,
        created_at=_iso(item.created_at),
    )


def _serialize_message(db: Session, message: AssistantMessage) -> AssistantMessageResponse:
    actions = (
        db.query(AssistantAction)
        .filter(AssistantAction.message_id == message.id)
        .order_by(AssistantAction.created_at.asc())
        .all()
    )
    state = _load_document_turn_state(message)
    serialized_actions = [_serialize_action(item) for item in _ordered_message_actions(message, list(actions))]
    existing_tool_names = {item.tool_name for item in serialized_actions}
    if state.document_origin_context:
        document_id = str(state.document_origin_context.get("document_id") or "").strip()
        filename = str(state.document_origin_context.get("filename") or "document").strip() or "document"
        source_tool = str(state.document_origin_context.get("tool_name") or "").strip()
        if document_id and "getDocumentContent" not in existing_tool_names:
            serialized_actions.insert(0, AssistantActionCardResponse(
                id=f"synthetic-document-content-{message.id}",
                tool_name="getDocumentContent",
                title=f"Read document: {filename}",
                description="Document content was retrieved for this turn.",
                status="completed",
                requires_confirmation=False,
                route=None,
                entity_type=None,
                entity_id=document_id,
                result_payload={"document_id": document_id, "filename": filename, "synthetic": True},
                error_message=None,
                created_at=_iso(message.created_at),
            ))
            existing_tool_names.add("getDocumentContent")
        if source_tool == "analyzeDocumentIntelligence" and "analyzeDocumentIntelligence" not in existing_tool_names:
            serialized_actions.insert(0, AssistantActionCardResponse(
                id=f"synthetic-document-analysis-{message.id}",
                tool_name="analyzeDocumentIntelligence",
                title=f"Document analysis: {filename}",
                description="Document intelligence was executed for this turn.",
                status="completed",
                requires_confirmation=False,
                route=None,
                entity_type=None,
                entity_id=document_id or None,
                result_payload={"document_id": document_id, "filename": filename, "synthetic": True},
                error_message=None,
                created_at=_iso(message.created_at),
            ))
            existing_tool_names.add("analyzeDocumentIntelligence")
        if source_tool == "compareDocumentToKnowledgeBase" and "compareDocumentToKnowledgeBase" not in existing_tool_names:
            serialized_actions.insert(0, AssistantActionCardResponse(
                id=f"synthetic-document-compare-{message.id}",
                tool_name="compareDocumentToKnowledgeBase",
                title=f"Document comparison: {filename}",
                description="Document comparison against the California knowledge base was executed for this turn.",
                status="completed",
                requires_confirmation=False,
                route=None,
                entity_type=None,
                entity_id=document_id or None,
                result_payload={"document_id": document_id, "filename": filename, "synthetic": True},
                error_message=None,
                created_at=_iso(message.created_at),
            ))
            existing_tool_names.add("compareDocumentToKnowledgeBase")
    if state.dedupe_results:
        for item in state.dedupe_results:
            if item.get("duplicate_prevented") is True and "createTask" not in existing_tool_names:
                serialized_actions.append(AssistantActionCardResponse(
                    id=str(item.get("action_id") or f"synthetic-create-task-{message.id}"),
                    tool_name="createTask",
                    title="Task already exists",
                    description="This document finding already has a tracked task.",
                    status="completed",
                    requires_confirmation=False,
                    route=None,
                    entity_type="task",
                    entity_id=str(item.get("task_id") or "") or None,
                    result_payload={"task_id": item.get("task_id"), "duplicate_prevented": True, "synthetic": True},
                    error_message=None,
                    created_at=_iso(message.created_at),
                ))
                break
    attachments = list_message_attachments(db, message.id)
    metadata = dict(message.message_metadata or {})
    agent_run = None
    if metadata.get("agent_run_id"):
        try:
            run_id = str(metadata["agent_run_id"])
            from app.services.assistant_agent_runtime import get_run
            run = get_run(db, message.session_id, run_id)
            if run is not None:
                agent_run = serialize_agent_run(db, run)
        except Exception:
            logger.exception("Failed to serialize agent run for message %s", message.id)
    return AssistantMessageResponse(
        id=message.id,
        session_id=message.session_id,
        role=message.role,  # type: ignore[arg-type]
        content=message.content,
        provider=message.provider,
        model=message.model,
        suggested_prompts=list(message.suggested_prompts or []),
        actions=serialized_actions,
        attachments=[_serialize_attachment(item) for item in attachments],
        agent_run=agent_run,
        created_at=_iso(message.created_at),
    )


def _serialize_session(db: Session, session: AssistantSession, include_messages: bool = True) -> AssistantSessionResponse:
    messages: list[AssistantMessageResponse] = []
    if include_messages:
        db_messages = (
            db.query(AssistantMessage)
            .filter(AssistantMessage.session_id == session.id)
            .order_by(AssistantMessage.created_at.asc())
            .all()
        )
        messages = [_serialize_message(db, item) for item in db_messages]
    attachments = list_session_attachments(db, session.id)
    active_run_id, active_run_status = build_active_run_fields(db, session)
    return AssistantSessionResponse(
        id=session.id,
        title=session.title,
        route=session.route,
        entity_context=session.entity_context or {},
        summary=session.summary,
        active_run_id=active_run_id,
        active_run_status=active_run_status,  # type: ignore[arg-type]
        created_at=_iso(session.created_at),
        updated_at=_iso(session.updated_at),
        attachments=[_serialize_attachment(item) for item in attachments],
        messages=messages,
    )


def create_session(db: Session, request: AssistantSessionCreateRequest, *, user_id: int | None = None, team_id: int | None = None) -> AssistantSessionResponse:
    session = AssistantSession(
        id=uuid4().hex,
        user_id=user_id,
        team_id=team_id,
        title=request.title,
        route=request.route,
        entity_context=request.entity_context,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _serialize_session(db, session)


def get_session(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AssistantSession | None:
    query = db.query(AssistantSession).filter(AssistantSession.id == session_id)
    if team_id is not None:
        query = query.filter(AssistantSession.team_id == team_id)
    if user_id is not None:
        query = query.filter(AssistantSession.user_id == user_id)
    return query.first()


def get_session_response(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AssistantSessionResponse | None:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        return None
    return _serialize_session(db, session)


def update_session(db: Session, session_id: str, request: AssistantSessionUpdateRequest, *, user_id: int | None = None, team_id: int | None = None) -> AssistantSessionResponse | None:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        return None
    payload = request.model_dump(exclude_none=True)
    for key, value in payload.items():
        setattr(session, key, value)
    db.commit()
    db.refresh(session)
    return _serialize_session(db, session)


def delete_session(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> bool:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        return False
    run_ids = [row.id for row in db.query(AgentRun).filter(AgentRun.session_id == session_id).all()]
    if run_ids:
        db.query(AgentRunStep).filter(AgentRunStep.run_id.in_(run_ids)).delete(synchronize_session=False)
    db.query(AgentRun).filter(AgentRun.session_id == session_id).delete()
    db.query(AssistantAction).filter(AssistantAction.session_id == session_id).delete()
    db.query(AssistantAttachment).filter(AssistantAttachment.session_id == session_id).delete()
    db.query(AssistantMessage).filter(AssistantMessage.session_id == session_id).delete()
    db.delete(session)
    db.commit()
    return True


def list_sessions(db: Session, *, user_id: int | None = None, team_id: int | None = None) -> list[AssistantSessionSummaryResponse]:
    query = db.query(AssistantSession)
    if team_id is not None:
        query = query.filter(AssistantSession.team_id == team_id)
    if user_id is not None:
        query = query.filter(AssistantSession.user_id == user_id)
    rows = query.order_by(AssistantSession.updated_at.desc(), AssistantSession.created_at.desc()).limit(12).all()
    summaries: list[AssistantSessionSummaryResponse] = []
    for row in rows:
        active_run_id, active_run_status = build_active_run_fields(db, row)
        summaries.append(
            AssistantSessionSummaryResponse(
                id=row.id,
                title=row.title,
                route=row.route,
                summary=row.summary,
                active_run_id=active_run_id,
                active_run_status=active_run_status,  # type: ignore[arg-type]
                created_at=_iso(row.created_at),
                updated_at=_iso(row.updated_at),
            )
        )
    return summaries


def list_session_messages(db: Session, session_id: str, *, user_id: int | None = None, team_id: int | None = None) -> list[AssistantMessageResponse]:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        return []
    rows = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.session_id == session_id)
        .order_by(AssistantMessage.created_at.asc())
        .all()
    )
    return [_serialize_message(db, row) for row in rows]


def get_preferences(db: Session, team_id: int | None = None, user_id: int | None = None) -> AssistantPreferenceResponse:
    preference = _get_or_create_preferences(db, team_id, user_id)
    preferred_provider = _normalize_preferred_provider(preference.preferred_provider) or configured_provider_name()
    preferred_model = _normalize_preferred_model(preferred_provider, preference.preferred_model) or model_for_provider(preferred_provider)
    return AssistantPreferenceResponse(
        preferred_provider=preferred_provider,
        preferred_model=preferred_model,
        preferred_ollama_model=(
            _normalize_preferred_model("ollama", preference.preferred_ollama_model)
            if preference.preferred_ollama_model
            else None
        ),
        assistant_name=preference.assistant_name,
        tone_style=preference.tone_style,
        confirm_high_risk_actions=preference.confirm_high_risk_actions,
        assistant_auto_mode=normalize_auto_mode(preference.assistant_auto_mode),
        learning_enabled=bool(getattr(preference, "learning_enabled", True)),
    )


def update_preferences(
    db: Session,
    request: AssistantPreferenceUpdateRequest,
    team_id: int | None = None,
    user_id: int | None = None,
) -> AssistantPreferenceResponse:
    preference = _get_or_create_preferences(db, team_id, user_id, prefer_user_scope=True)
    requested_provider = (request.preferred_provider or "").strip().lower() if request.preferred_provider is not None else None
    pending_provider = _normalize_preferred_provider(request.preferred_provider) if request.preferred_provider is not None else _normalize_preferred_provider(preference.preferred_provider)
    provider_was_normalized = requested_provider is not None and requested_provider != (pending_provider or "")
    for key, value in request.model_dump(exclude_none=True).items():
        if key == "preferred_provider":
            value = _normalize_preferred_provider(value)
            pending_provider = value
        if key == "preferred_model":
            value = model_for_provider(pending_provider or configured_provider_name()) if provider_was_normalized else _normalize_preferred_model(pending_provider, value)
        if key == "preferred_ollama_model":
            value = _normalize_preferred_model("ollama", value)
        if key == "assistant_auto_mode":
            value = normalize_auto_mode(str(value))
        setattr(preference, key, value)
    if request.preferred_provider is not None and request.preferred_model is None:
        preference.preferred_model = model_for_provider(pending_provider or configured_provider_name())
    preference.assistant_auto_mode = normalize_auto_mode(preference.assistant_auto_mode)
    db.commit()
    db.refresh(preference)
    return get_preferences(db, team_id, user_id)


def get_learning_insights(db: Session, team_id: int | None = None, user_id: int | None = None):
    if team_id is None:
        raise HTTPException(status_code=400, detail="Learning insights require a team context.")
    return build_learning_insights(db, team_id=team_id, user_id=user_id)


def reset_learning(db: Session, team_id: int | None = None, user_id: int | None = None):
    if team_id is None or user_id is None:
        raise HTTPException(status_code=400, detail="Learning reset requires a user context.")
    return reset_learning_profile(db, team_id=team_id, user_id=user_id)


def get_provider_status(db: Session, team_id: int | None = None, user_id: int | None = None) -> AssistantProviderStatusResponse:
    preference = _get_or_create_preferences(db, team_id, user_id)
    selected_provider = _normalize_preferred_provider(preference.preferred_provider) or configured_provider_name()
    selected_model = _normalize_preferred_model(selected_provider, preference.preferred_model) or model_for_provider(selected_provider)
    snapshot = provider_status_snapshot(
        selected_provider=selected_provider,
        selected_model=selected_model,
    )
    return AssistantProviderStatusResponse(**snapshot)


def cancel_streaming_session_message(
    db: Session,
    session_id: str,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> bool:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return stream_registry.cancel(session_id)


def _create_message(
    db: Session,
    *,
    session_id: str,
    role: str,
    content: str,
    provider: str | None = None,
    model: str | None = None,
    suggested_prompts: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> AssistantMessage:
    message = AssistantMessage(
        id=uuid4().hex,
        session_id=session_id,
        role=role,
        content=content,
        provider=provider,
        model=model,
        suggested_prompts=suggested_prompts or [],
        message_metadata=metadata or {},
        created_at=datetime.now(timezone.utc),
    )
    db.add(message)
    db.flush()
    return message


def _create_action_row(
    db: Session,
    *,
    session_id: str,
    message_id: str,
    tool_name: str,
    title: str,
    description: str,
    status: str,
    requires_confirmation: bool,
    route: str | None,
    entity_type: str | None,
    entity_id: str | None,
    input_payload: dict[str, Any],
    result_payload: dict[str, Any],
    context_payload: dict[str, Any] | None = None,
    error_message: str | None = None,
) -> AssistantAction:
    row = AssistantAction(
        id=uuid4().hex,
        session_id=session_id,
        message_id=message_id,
        tool_name=tool_name,
        title=title,
        description=description,
        status=status,
        requires_confirmation=requires_confirmation,
        route=route,
        entity_type=entity_type,
        entity_id=entity_id,
        input_payload=input_payload,
        result_payload=result_payload,
        error_message=error_message,
    )
    db.add(row)
    db.flush()
    if context_payload is not None:
        record_assistant_action_created(db, row, context_payload)
    return row


def _build_context_summary(
    db: Session,
    context: AssistantContext | None,
    team_id: int | None = None,
    user_id: int | None = None,
) -> tuple[str | None, dict[str, Any]]:
    if context is None:
        return None, {"route": None, "entity_type": None, "entity_id": None}
    summary_parts: list[str] = []
    entity_context = {"route": context.route, "entity_type": context.entity_type, "entity_id": context.entity_id}
    if context.page_context is not None:
        entity_context["page_context"] = context.page_context.model_dump(exclude_none=True)
    if context.route:
        summary_parts.append(f"Current route: {context.route}")
    if context.entity_type == "listing" and context.entity_id is not None:
        listing = get_listing_by_id(db, context.entity_id, team_id=team_id, include_unscoped=True)
        if listing:
            summary_parts.append(
                f"Listing: {listing.address}, {listing.city}, {listing.neighborhood}. Price ${listing.price:,.0f}. Status {listing.status}."
            )
    if context.entity_type == "lead" and context.entity_id is not None:
        lead = get_lead_by_id(db, context.entity_id, team_id=team_id)
        if lead:
            summary_parts.append(
                f"Lead: {lead.lead_name}, stage {lead.status}, property {lead.property_address or 'not set'}, source {lead.source}."
            )
    if context.route == "/tasks":
        task_query = db.query(Task).filter(Task.status != "completed")
        if team_id is not None:
            task_query = task_query.filter(Task.team_id == team_id)
        open_tasks = task_query.count()
        summary_parts.append(f"Tasks view: {open_tasks} open tasks in the system.")
    if context.route == "/mail":
        draft_query = db.query(AssistantEmailDraft).filter(AssistantEmailDraft.status == "draft")
        if team_id is not None:
            draft_query = draft_query.filter(AssistantEmailDraft.team_id == team_id)
        if user_id is not None:
            draft_query = draft_query.filter(AssistantEmailDraft.user_id == user_id)
        draft_count = draft_query.count()
        summary_parts.append(f"Mail view: {draft_count} saved email drafts are available.")
    if context.route == "/calendar":
        calendar_query = db.query(AssistantCalendarEvent)
        if team_id is not None:
            calendar_query = calendar_query.filter(AssistantCalendarEvent.team_id == team_id)
        calendar_count = calendar_query.count()
        summary_parts.append(f"Calendar view: {calendar_count} assistant-managed events are available.")
    if context.route == "/workspace":
        listing_query = db.query(Listing)
        lead_query = db.query(Lead)
        if team_id is not None:
            listing_query = listing_query.filter(Listing.team_id == team_id)
            lead_query = lead_query.filter(Lead.team_id == team_id)
        listing_count = listing_query.count()
        lead_count = lead_query.count()
        summary_parts.append(f"Workspace overview: {listing_count} listings and {lead_count} leads are loaded in the app.")
    if context.route == "/finance":
        summary_parts.append("Finance view: mortgage calculators, ARM comparisons, affordability, LTV, closing costs, and proposal sheet workflows are available.")
    if context.route == "/downloads":
        summary_parts.append("Downloads view: managed spreadsheets, PDFs, exports, and workflow artifacts can be searched, opened, reused, and attached to email drafts.")
    page_context_summary = build_page_context_summary(entity_context.get("page_context"), context.route)
    if page_context_summary:
        summary_parts.append(page_context_summary)
    return ("\n".join(summary_parts) if summary_parts else None), entity_context


def _context_field_was_set(context: AssistantContext | None, field_name: str) -> bool:
    if context is None:
        return False
    field_set = getattr(context, "model_fields_set", None)
    if field_set is None:
        field_set = getattr(context, "__fields_set__", set())
    return field_name in field_set


def _coerce_context_entity_id(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _effective_request_context(session: AssistantSession, request_context: AssistantContext | None) -> AssistantContext:
    existing_context = dict(session.entity_context or {})
    existing_entity_type = existing_context.get("entity_type")
    existing_entity_id = _coerce_context_entity_id(existing_context.get("entity_id"))
    existing_page_context = existing_context.get("page_context")

    route = (
        request_context.route
        if _context_field_was_set(request_context, "route")
        else existing_context.get("route") or session.route
    )
    entity_type = (
        request_context.entity_type
        if _context_field_was_set(request_context, "entity_type")
        else existing_entity_type
    )
    if _context_field_was_set(request_context, "entity_id"):
        entity_id = request_context.entity_id
    elif _context_field_was_set(request_context, "entity_type") and request_context and request_context.entity_type != existing_entity_type:
        entity_id = None
    else:
        entity_id = existing_entity_id

    if entity_type is None:
        entity_id = None

    page_context = (
        request_context.page_context
        if _context_field_was_set(request_context, "page_context")
        else existing_page_context
    )

    return AssistantContext(route=route, entity_type=entity_type, entity_id=entity_id, page_context=page_context)


def _merge_session_context(
    session: AssistantSession,
    request_context: AssistantContext | None,
    context_payload: dict[str, Any],
) -> dict[str, Any]:
    existing_context = dict(session.entity_context or {})
    merged_context = {**existing_context, **context_payload}
    if request_context is not None:
        if _context_field_was_set(request_context, "route"):
            merged_context["route"] = request_context.route
        if _context_field_was_set(request_context, "entity_type"):
            merged_context["entity_type"] = request_context.entity_type
        if _context_field_was_set(request_context, "entity_id"):
            merged_context["entity_id"] = request_context.entity_id
        if _context_field_was_set(request_context, "page_context"):
            merged_context["page_context"] = (
                request_context.page_context.model_dump(exclude_none=True)
                if request_context.page_context is not None
                else None
            )
    if merged_context.get("entity_type") is None:
        merged_context["entity_id"] = None
    else:
        merged_context["entity_id"] = _coerce_context_entity_id(merged_context.get("entity_id"))
    return merged_context


def _promote_context_from_tool_result(context_payload: dict[str, Any], result: Any) -> None:
    if getattr(result, "entity_type", None) == "lead" and getattr(result, "entity_id", None) is not None:
        context_payload["entity_type"] = "lead"
        context_payload["entity_id"] = _coerce_context_entity_id(result.entity_id)
        if getattr(result, "route", None):
            context_payload["route"] = result.route
        return

    if getattr(result, "entity_type", None) == "download" and getattr(result, "entity_id", None) is not None:
        context_payload["active_download_id"] = str(result.entity_id)
        if getattr(result, "route", None):
            context_payload["active_download_route"] = result.route
        if isinstance(getattr(result, "result_payload", None), dict):
            payload = result.result_payload
            download_payload = payload.get("download") if isinstance(payload.get("download"), dict) else payload
            filename = download_payload.get("filename") if isinstance(download_payload, dict) else None
            if filename:
                context_payload["active_download_name"] = str(filename)
            if payload.get("query"):
                context_payload["active_download_query"] = str(payload["query"])
        return

    if getattr(result, "tool_name", None) == "searchCRMIntelligence" and getattr(result, "status", None) == "completed":
        items = []
        if isinstance(getattr(result, "result_payload", None), dict):
            raw_items = result.result_payload.get("items")
            if isinstance(raw_items, list):
                items = raw_items
        if len(items) != 1:
            return
        match = items[0]
        lead_id = _coerce_context_entity_id(match.get("id")) if isinstance(match, dict) else None
        if lead_id is None:
            return
        context_payload["entity_type"] = "lead"
        context_payload["entity_id"] = lead_id
        route = match.get("route") if isinstance(match, dict) else None
        if route:
            context_payload["route"] = route


def _attachment_context_summary(db: Session, session_id: str) -> str | None:
    attachments = list_session_attachments(db, session_id)
    if not attachments:
        return None
    parts: list[str] = []
    for attachment in attachments[-5:]:
        label = attachment.original_filename
        doc_id = attachment.document_id or attachment.id
        if attachment.file_kind == "pdf":
            description = attachment.caption or "PDF uploaded and ready for extraction."
            parts.append(f"PDF {label} (ID: {doc_id}): {description}")
        else:
            description = attachment.caption or "Image uploaded and ready for review."
            parts.append(f"Image {label} (ID: {doc_id}): {description}")
    return "Session attachments:\n" + "\n".join(parts)


def _hydrate_session_execution_context(db: Session, session: AssistantSession) -> dict[str, Any]:
    context_payload = dict(session.entity_context or {})
    context_payload["session_id"] = session.id
    context_payload["team_id"] = session.team_id
    context_payload["user_id"] = session.user_id
    preference = _get_or_create_preferences(db, session.team_id, session.user_id)
    context_payload["assistant_auto_mode"] = normalize_auto_mode(preference.assistant_auto_mode)
    context_payload["learning_enabled"] = bool(getattr(preference, "learning_enabled", True))
    if session.team_id is not None:
        reconcile_learning_state(db, team_id=session.team_id, user_id=session.user_id)
    if session.user_id is not None:
        actor = db.query(User).filter(User.id == session.user_id).first()
        if actor is not None:
            context_payload["user_email"] = actor.email
            context_payload["user_name"] = actor.full_name or actor.username
            context_payload["user_role"] = actor.role
    return context_payload


def _assistant_local_now() -> datetime:
    return datetime.now(ASSISTANT_LOCAL_TZ)


def _format_local_datetime(value: datetime) -> str:
    local_value = value.astimezone(ASSISTANT_LOCAL_TZ) if value.tzinfo else value.replace(tzinfo=ASSISTANT_LOCAL_TZ)
    return local_value.strftime("%A %b %d at %I:%M %p").replace(" 0", " ").replace("at 0", "at ")


def _prefer_active_lead_reference(message: str, lead_reference: str | None, context: dict[str, Any]) -> str | None:
    if str(context.get("entity_type") or "") != "lead" or not context.get("entity_id"):
        return lead_reference
    normalized_message = message.lower()
    normalized_reference = (lead_reference or "").strip().lower()
    if any(re.search(rf"\b{token}\b", normalized_message) for token in ("him", "her", "them")):
        return "__context__"
    if normalized_reference in {
        "",
        "lead",
        "the lead",
        "this lead",
        "current lead",
        "contact",
        "the contact",
        "this contact",
        "current contact",
    }:
        return "__context__"
    if any(token in normalized_reference.split() for token in {"can", "you", "send", "text", "sms", "email", "message"}):
        return "__context__"
    return lead_reference


def _parse_relative_date(message: str) -> datetime | None:
    normalized = message.lower()
    now = _assistant_local_now()
    if "tomorrow" in normalized:
        base = now + timedelta(days=1)
    elif "next week" in normalized:
        base = now + timedelta(days=7)
    elif "friday" in normalized:
        delta = (4 - now.weekday()) % 7
        base = now + timedelta(days=delta or 7)
    elif "today" in normalized:
        base = now
    else:
        weekday_map = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6,
        }
        base = None
        for day_name, weekday in weekday_map.items():
            if f"next {day_name}" in normalized:
                delta = (weekday - now.weekday()) % 7 or 7
                base = now + timedelta(days=delta)
                break
            if day_name in normalized:
                delta = (weekday - now.weekday()) % 7
                base = now + timedelta(days=delta)
                break
        if base is None:
            return None
    hour = 9
    minute = 0
    if "morning" in normalized:
        hour = 9
    elif "afternoon" in normalized:
        hour = 14
    elif "evening" in normalized or "tonight" in normalized:
        hour = 18
    time_match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", normalized)
    if time_match:
        hour = int(time_match.group(1)) % 12
        minute = int(time_match.group(2) or 0)
        if time_match.group(3) == "pm":
            hour += 12
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _calendar_search_window(message: str) -> tuple[datetime | None, datetime | None, str | None]:
    normalized = message.lower()
    now = _assistant_local_now()
    weekday_map = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }
    if "today" in normalized:
        base = now
        label = "today"
    elif "tomorrow" in normalized:
        base = now + timedelta(days=1)
        label = "tomorrow"
    else:
        base = None
        label = None
        for day_name, weekday in weekday_map.items():
            if day_name in normalized:
                delta = (weekday - now.weekday()) % 7
                if f"next {day_name}" in normalized:
                    delta = delta or 7
                base = now + timedelta(days=delta)
                label = day_name
                break
    if base is None:
        return None, None, None
    start = base.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start, end, label


def _prettify_person_reference(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value).strip(" ,.")
    if not cleaned:
        return None
    if cleaned.islower():
        return " ".join(part.capitalize() for part in cleaned.split())
    return cleaned


def _extract_number(pattern: str, message: str) -> float | None:
    match = re.search(pattern, message, flags=re.IGNORECASE)
    if not match:
        return None
    raw = (match.group(1) or "").replace(",", "").replace("$", "").strip(" .")
    if not raw:
        return None
    try:
        if raw.lower().endswith("k"):
            return float(raw[:-1]) * 1000
        return float(raw)
    except ValueError:
        return None


def _extract_email(message: str) -> str | None:
    match = re.search(r"([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})", message, flags=re.IGNORECASE)
    return match.group(1) if match else None


def _extract_person_or_lead_reference(message: str) -> str | None:
    match = re.search(
        r"\b(?:with|for|to)\s+(.+?)(?:\s+(?:tomorrow|today|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|this|at|on)\b|[?.!,]|$)",
        message,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    candidate = re.sub(r"\s+", " ", match.group(1)).strip(" ,.")
    if not candidate:
        return None
    if candidate.lower() in {"the client", "client", "the lead", "lead", "the contact", "contact"}:
        return None
    return _prettify_person_reference(candidate)


def _extract_calendar_search_query(message: str) -> str | None:
    if " with " in message.lower():
        candidate = _extract_person_or_lead_reference(message)
        if candidate:
            return candidate
    match = re.search(
        rf"(?:{CALENDAR_LOOKUP_TERM_PATTERN})\s+(?:with|for)\s+(.+?)(?:\s+(?:today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|this|at|on)\b|[?.!,]|$)",
        message,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = re.sub(r"\s+", " ", match.group(1)).strip(" ,.")
        if candidate:
            return _prettify_person_reference(candidate)
    return None


def _extract_calendar_create_query(message: str) -> str | None:
    match = re.search(
        rf"(?:{CALENDAR_CREATE_TERM_PATTERN})\s+with\s+(.+?)(?:\s+(?:today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|this|at|on)\b|[?.!,]|$)",
        message,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = re.sub(r"\s+", " ", match.group(1)).strip(" ,.")
        if candidate:
            return _prettify_person_reference(candidate)
    return _extract_person_or_lead_reference(message)


def _extract_event_duration_minutes(message: str) -> int:
    normalized = message.lower()
    hour_match = re.search(r"\bfor\s+(\d+(?:\.\d+)?)\s+hours?\b", normalized)
    if hour_match:
        return max(int(float(hour_match.group(1)) * 60), 15)
    minute_match = re.search(r"\bfor\s+(\d+)\s+minutes?\b", normalized)
    if minute_match:
        return max(int(minute_match.group(1)), 15)
    if "half hour" in normalized or "30 min" in normalized or "30-minute" in normalized:
        return 30
    if "15 min" in normalized or "15-minute" in normalized:
        return 15
    return 60


def _extract_event_location(message: str) -> str | None:
    patterns = (
        r"\bin\s+([A-Za-z][^,.!?]+?)(?:\s+(?:at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)|for\s+\d+\s+(?:minutes?|hours?)|today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|this)\b|[?.!,]|$)",
        r"\bat\s+([A-Za-z][^,.!?]+?)(?:\s+(?:at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)|for\s+\d+\s+(?:minutes?|hours?)|today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|this)\b|[?.!,]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if not match:
            continue
        candidate = re.sub(r"\s+", " ", match.group(1)).strip(" ,.")
        if re.fullmatch(r"\d{1,2}(?::\d{2})?\s*(am|pm)", candidate.lower()):
            continue
        if candidate:
            return candidate
    return None


def _calendar_event_defaults(message: str, context: dict[str, Any]) -> tuple[str, str | None, datetime, datetime, str | None]:
    normalized = message.lower()
    event_label = calendar_event_label(normalized)
    starts_at = _parse_relative_date(message) or (datetime.now(timezone.utc) + timedelta(days=1)).replace(
        hour=10,
        minute=0,
        second=0,
        microsecond=0,
    )
    if context.get("entity_type") == "lead":
        lead_reference = str(context.get("entity_id") or "")
        title = event_label
    else:
        lead_reference = _extract_calendar_create_query(message)
        title = calendar_event_title(normalized, lead_reference)
    duration_minutes = _extract_event_duration_minutes(message)
    ends_at = starts_at + timedelta(minutes=duration_minutes)
    location = _extract_event_location(message)
    return title, lead_reference, starts_at, ends_at, location


def _is_calendar_create_request(message: str, context: dict[str, Any]) -> bool:
    del context
    normalized = message.lower().strip()
    if not normalized:
        return False
    retrieval_phrases = (
        "what's on my calendar",
        "what is on my calendar",
        "what do i have",
        "what meetings are scheduled",
        "what consultations are scheduled",
        "what is scheduled",
        "show my calendar",
        "show my meetings",
        "show my consultations",
        "show my events",
        "are there any meetings",
        "are there any consultations",
        "is there a meeting",
        "is there a consultation",
        "is there an email",
        "who am i meeting",
        "who do i have a meeting with",
        "who do i have a consultation with",
        "what appointments",
        "what events",
    )
    if any(phrase in normalized for phrase in retrieval_phrases):
        return False
    if not any(term in normalized for term in ("calendar", "event", *CALENDAR_CREATE_TERMS)):
        return False
    if any(phrase in normalized for phrase in CALENDAR_CREATE_PHRASES):
        return True
    return (
        "schedule" in normalized
        and "reschedule" not in normalized
        and any(term in normalized for term in CALENDAR_CREATE_TERMS)
    )


def _is_calendar_lookup_request(message: str, context: dict[str, Any]) -> bool:
    del context
    normalized = message.lower().strip()
    if not normalized:
        return False
    if any(phrase in normalized for phrase in ("create calendar", "create a calendar", "create an event", "schedule ", "reschedule", "move ", "postpone", "cancel event", "open the scheduler")):
        if "what meetings are scheduled" not in normalized and "what is scheduled" not in normalized:
            return False
    if not any(term in normalized for term in CALENDAR_LOOKUP_TERMS):
        return False
    retrieval_phrases = (
        "what's on my calendar",
        "what is on my calendar",
        "what do i have",
        "what meetings are scheduled",
        "what is scheduled",
        "show my calendar",
        "show my meetings",
        "show my events",
        "are there any meetings",
        "is there a meeting",
        "who am i meeting",
        "who do i have a meeting with",
        "what appointments",
        "what events",
    )
    if any(phrase in normalized for phrase in retrieval_phrases):
        return True
    return bool(_calendar_search_window(message)[0]) or bool(_extract_calendar_search_query(message))


def _is_crm_search_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower()
    explicit_phrases = (
        "which lead",
        "which contact",
        "show me leads",
        "show me contacts",
        "find leads",
        "find contacts",
        "search my crm",
        "search crm",
        "who has",
        "who had",
        "who was",
        "who mentioned",
        "who wanted",
        "who needs",
        "who is looking",
        "which lead had",
        "which lead has",
        "which lead wanted",
        "which contact had",
        "which contact wanted",
        "who is bald",
        "who was bald",
        "black dog",
        "fremont schools",
        "leads with",
        "contacts with",
    )
    if any(phrase in normalized for phrase in explicit_phrases):
        return True
    return context.get("route") in {"/leads", "/address-book"} and ("lead" in normalized or "contact" in normalized) and any(
        token in normalized for token in {"dog", "pet", "budget", "pool", "garden", "timeline", "reply", "replied", "inactive"}
    )


def _is_recent_leads_request(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    if not normalized or is_lead_creation_request(message):
        return False
    explicit_phrases = (
        "any new leads",
        "show new leads",
        "show me new leads",
        "new leads today",
        "any leads today",
        "did any leads come in",
        "did any new leads come in",
        "recent leads",
        "latest leads",
        "newest leads",
    )
    if any(phrase in normalized for phrase in explicit_phrases):
        return True
    return bool(re.search(r"\b(?:new|recent|latest|newest)\s+leads?\b", normalized))


def _recent_leads_window(message: str) -> str:
    normalized = (message or "").lower()
    if any(term in normalized for term in ("recent", "latest", "newest")):
        return "recent"
    return "today"


def _find_lead_by_name_tokens(db: Session, name: str, team_id: int | None) -> Lead | None:
    if team_id is None:
        return None
    tokens = [token for token in re.split(r"\s+", name.strip()) if token]
    if not tokens:
        return None

    query = db.query(Lead).filter(Lead.team_id == team_id)
    for token in tokens:
        query = query.filter(Lead.lead_name.ilike(f"%{token}%"))
    return query.order_by(Lead.updated_at.desc(), Lead.created_at.desc()).first()


def _crm_name_lookup_query(db: Session, message: str, context: dict[str, Any]) -> str | None:
    normalized = re.sub(r"\s+", " ", (message or "").strip())
    if not normalized or len(normalized) > 60:
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z'’.\-]*(?:\s+[A-Za-z][A-Za-z'’.\-]*){0,2}", normalized):
        return None

    lowered = normalized.lower()
    blocked_terms = {
        "help",
        "hello",
        "hi",
        "hey",
        "thanks",
        "thank you",
        "yes",
        "no",
        "okay",
        "ok",
    }
    if lowered in blocked_terms:
        return None

    team_id = context.get("team_id")
    match = _find_lead_by_name_tokens(db, normalized, team_id)
    return normalized if match is not None else None


def _crm_status_lookup(db: Session, message: str, context: dict[str, Any]) -> tuple[Lead, str] | None:
    normalized = re.sub(r"\s+", " ", (message or "").strip())
    if not normalized:
        return None

    context_lead_id = context.get("entity_id") if context.get("entity_type") == "lead" else None
    if re.fullmatch(r"(?:what(?:'s|s| is)\s+(?:the\s+)?status|status|where\s+(?:are|is)\s+we)\??", normalized, flags=re.IGNORECASE):
        if context_lead_id is not None:
            lead = get_lead_by_id(db, int(context_lead_id), team_id=context.get("team_id"))
            return (lead, lead.lead_name) if lead is not None else None

    status_match = re.match(
        r"^(?:what(?:'s|s| is)\s+(?:the\s+)?status\s+(?:of|for)\s+|status\s+(?:of|for)\s+)(?P<name>.+?)[?.!]*$",
        normalized,
        flags=re.IGNORECASE,
    )
    if not status_match:
        return None

    candidate = status_match.group("name").strip(" .?!")
    if not candidate or candidate.lower() in {"this lead", "the lead", "lead", "this contact", "the contact", "contact"}:
        if context_lead_id is None:
            return None
        lead = get_lead_by_id(db, int(context_lead_id), team_id=context.get("team_id"))
        return (lead, lead.lead_name) if lead is not None else None

    lead = _find_lead_by_name_tokens(db, candidate, context.get("team_id"))
    return (lead, candidate) if lead is not None else None


def _lead_status_reply(lead: Lead) -> str:
    status = str(lead.status or "unknown").replace("_", " ").title()
    heat = str(lead.heat_score or "").replace("_", " ").strip()
    parts = [f"{lead.lead_name} is currently {status}."]
    if heat:
        parts.append(f"Heat score is {heat}.")
    if lead.ai_summary:
        parts.append(str(lead.ai_summary).strip())
    next_actions = lead.next_best_actions if isinstance(lead.next_best_actions, list) else []
    first_action = next((item for item in next_actions if isinstance(item, dict) and item.get("title")), None)
    if first_action:
        parts.append(f"Next best action: {first_action['title']}.")
    return " ".join(parts)


def _crm_match_terms(match: Any) -> list[str]:
    terms: list[str] = []
    for reason in getattr(match, "match_reasons", []) or []:
        raw_reason = str(getattr(reason, "reason", "") or "")
        found_terms = re.findall(r"'([^']+)'", raw_reason)
        for term in found_terms:
            normalized = re.sub(r"\s+", " ", term.strip())
            if normalized and normalized.lower() not in {existing.lower() for existing in terms}:
                terms.append(normalized)
    return terms[:4]


def _crm_match_snippet(match: Any) -> str | None:
    seen: set[str] = set()
    for reason in getattr(match, "match_reasons", []) or []:
        snippet = re.sub(r"\s+", " ", str(getattr(reason, "snippet", "") or "")).strip()
        if not snippet:
            continue
        key = snippet.lower()
        if key in seen:
            continue
        seen.add(key)
        if len(snippet) > 180:
            snippet = snippet[:177].rstrip() + "..."
        return snippet
    return None


def _format_short_list(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _crm_intelligence_reply(db: Session, message: str, context: dict[str, Any]) -> str:
    from app.services.crm_search import search_crm_intelligence

    results = search_crm_intelligence(db, query=message, team_id=context.get("team_id"))
    if not results:
        return (
            f'I searched CRM memory for "{message}" and found no matching leads. '
            "Try checking the lead notes or adding the detail to the contact first."
        )
    if len(results) > 1:
        names = ", ".join(item.lead_name for item in results[:3])
        return (
            f'I found {len(results)} CRM matches for "{message}": {names}. '
            "The result cards include the matching notes so you can confirm the right lead."
        )
    match = results[0]
    terms = _crm_match_terms(match)
    snippet = _crm_match_snippet(match)
    parts = [f"{match.lead_name} looks like the best match."]
    if snippet:
        parts.append(f'I found this in their notes: "{snippet}"')
    elif terms:
        parts.append(f"Their CRM record matches {_format_short_list(terms)}.")
    else:
        parts.append("Their CRM record matches that search.")
    return " ".join(parts)


def _is_lead_portfolio_status_request(message: str, context: dict[str, Any]) -> bool:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    if not normalized or is_lead_creation_request(message):
        return False
    has_lead_context = "lead" in normalized or "contact" in normalized or context.get("route") in {"/leads", "/command-center"}
    if not has_lead_context:
        return False
    portfolio_phrases = (
        "status of my leads",
        "status of the leads",
        "status of leads",
        "lead status",
        "leads status",
        "how are my leads",
        "how are the leads",
        "how are leads",
        "lead overview",
        "leads overview",
        "lead summary",
        "leads summary",
        "crm overview",
        "crm summary",
        "hot leads",
        "warm leads",
        "highest priority leads",
        "best leads",
        "leads need follow",
        "leads that need follow",
        "lead needs follow",
        "need follow up",
        "needs follow up",
        "need follow-up",
        "needs follow-up",
        "need attention",
        "needs attention",
        "need action",
        "needs action",
    )
    if any(phrase in normalized for phrase in portfolio_phrases):
        return True
    return bool(re.search(r"\b(?:which|what|who|show|list)\b.*\bleads?\b.*\b(?:hot|warm|cold|new|contacted|qualified|nurturing|follow|attention|action|status)\b", normalized))


def _lead_portfolio_mode(message: str) -> str:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    if any(term in normalized for term in ("follow up", "follow-up", "attention", "action")):
        return "follow_up"
    if "hot" in normalized:
        return "hot"
    if "warm" in normalized:
        return "warm"
    stage_terms = {"new", "contacted", "qualified", "nurturing"}
    if any(re.search(rf"\b{term}\b", normalized) for term in stage_terms):
        return "stage"
    return "status"


def _lead_stage_filter(message: str) -> str | None:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    for stage in ("new", "contacted", "qualified", "nurturing"):
        if re.search(rf"\b{stage}\b", normalized):
            return stage
    return None


def _lead_next_action_title(lead: Lead) -> str | None:
    next_actions = lead.next_best_actions if isinstance(lead.next_best_actions, list) else []
    first_action = next((item for item in next_actions if isinstance(item, dict) and item.get("title")), None)
    return str(first_action["title"]).strip() if first_action else None


def _format_lead_portfolio_line(lead: Lead) -> str:
    status = str(lead.status or "unknown").replace("_", " ").title()
    heat = str(lead.heat_score or "unknown").replace("_", " ")
    line = f"{lead.lead_name} ({status}, {heat})"
    next_action = _lead_next_action_title(lead)
    if next_action:
        line += f": {next_action}"
    return line


def _lead_needs_followup(lead: Lead, now: datetime) -> bool:
    if str(lead.status or "").lower() in {"closed", "lost"}:
        return False
    next_follow_up = lead.next_follow_up_at
    if next_follow_up is not None:
        if next_follow_up.tzinfo is None:
            next_follow_up = next_follow_up.replace(tzinfo=timezone.utc)
        if next_follow_up <= now:
            return True
    return _lead_next_action_title(lead) is not None


def _lead_priority_sort_key(lead: Lead) -> tuple[int, int, str]:
    heat_rank = {"hot": 0, "warm": 1, "cold": 2}.get(str(lead.heat_score or "").lower(), 3)
    has_action_rank = 0 if _lead_next_action_title(lead) else 1
    updated = lead.updated_at or lead.created_at or datetime.min.replace(tzinfo=timezone.utc)
    return (heat_rank, has_action_rank, updated.isoformat())


def _lead_portfolio_status_reply(db: Session, message: str, context: dict[str, Any]) -> str:
    team_id = context.get("team_id")
    if team_id is None:
        return "I need your team context before I can summarize lead status."

    leads = (
        db.query(Lead)
        .filter(Lead.team_id == team_id)
        .order_by(Lead.updated_at.desc(), Lead.created_at.desc(), Lead.id.desc())
        .limit(100)
        .all()
    )
    if not leads:
        return "I do not see any leads in your CRM yet."

    mode = _lead_portfolio_mode(message)
    if mode in {"hot", "warm"}:
        matches = [lead for lead in leads if str(lead.heat_score or "").lower() == mode]
        if not matches:
            return f"I do not see any {mode} leads right now. Total leads in CRM: {len(leads)}."
        lines = "; ".join(_format_lead_portfolio_line(lead) for lead in sorted(matches, key=_lead_priority_sort_key)[:5])
        return f"{mode.title()} leads: {lines}."

    if mode == "stage":
        stage = _lead_stage_filter(message)
        if stage:
            matches = [lead for lead in leads if str(lead.status or "").lower() == stage]
            if not matches:
                return f"I do not see any {stage.replace('_', ' ')} leads right now. Total leads in CRM: {len(leads)}."
            lines = "; ".join(_format_lead_portfolio_line(lead) for lead in sorted(matches, key=_lead_priority_sort_key)[:5])
            return f"{stage.replace('_', ' ').title()} leads: {lines}."

    if mode == "follow_up":
        now = datetime.now(timezone.utc)
        matches = [lead for lead in leads if _lead_needs_followup(lead, now)]
        if not matches:
            return f"I do not see any overdue lead follow-ups right now. Total leads in CRM: {len(leads)}."
        lines = "; ".join(_format_lead_portfolio_line(lead) for lead in sorted(matches, key=_lead_priority_sort_key)[:5])
        return f"Leads needing follow-up: {lines}."

    status_counts: dict[str, int] = {}
    heat_counts: dict[str, int] = {}
    for lead in leads:
        status = str(lead.status or "unknown").replace("_", " ").title()
        heat = str(lead.heat_score or "unknown").replace("_", " ").title()
        status_counts[status] = status_counts.get(status, 0) + 1
        heat_counts[heat] = heat_counts.get(heat, 0) + 1

    status_summary = ", ".join(f"{status}: {count}" for status, count in sorted(status_counts.items()))
    heat_summary = ", ".join(f"{heat}: {count}" for heat, count in sorted(heat_counts.items()))
    priority_leads = sorted(
        [lead for lead in leads if str(lead.status or "").lower() not in {"closed", "lost"}],
        key=_lead_priority_sort_key,
    )[:5]
    priority_summary = "; ".join(_format_lead_portfolio_line(lead) for lead in priority_leads)
    reply = f"You have {len(leads)} lead{'s' if len(leads) != 1 else ''}. By status: {status_summary}. By heat: {heat_summary}."
    if priority_summary:
        reply += f" Top attention: {priority_summary}."
    return reply


LOOSE_APPROVAL_PHRASES = {"yes", "go ahead"}


def _list_pending_confirmation_actions(db: Session, session_id: str) -> list[AssistantAction]:
    return (
        db.query(AssistantAction)
        .filter(
            AssistantAction.session_id == session_id,
            AssistantAction.status == "pending_confirmation",
            AssistantAction.requires_confirmation == True,
        )
        .order_by(AssistantAction.created_at.desc())
        .all()
    )


def _ambiguous_loose_approval_reply(message: str, pending_actions: list[AssistantAction], has_active_run: bool) -> str | None:
    normalized = re.sub(r"\s+", " ", (message or "").strip()).lower()
    if normalized not in LOOSE_APPROVAL_PHRASES:
        return None
    pending_targets = len(pending_actions) + (1 if has_active_run else 0)
    if pending_targets <= 1:
        return None
    return "I have more than one pending item. Tell me exactly what to approve, edit, or cancel instead of using a loose confirmation like 'yes' or 'go ahead'."


def _pending_action_intent(message: str) -> str | None:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower()).strip(" .?!")
    if normalized in {"confirm that", "confirm it", "confirm this", "approve that", "approve it", "approve this", "do it"}:
        return "confirm"
    if normalized in {"cancel that", "cancel it", "cancel this", "discard that", "discard it", "never mind"}:
        return "cancel"
    if (
        normalized.startswith("change it")
        or normalized.startswith("change that")
        or normalized.startswith("edit it")
        or normalized.startswith("edit that")
        or normalized.startswith("move it")
        or normalized.startswith("move that")
        or normalized.startswith("reschedule it")
        or normalized.startswith("reschedule that")
    ):
        return "edit"
    return None


def _parse_iso_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _time_only_update(message: str, existing: datetime | None) -> datetime | None:
    if existing is None:
        return None
    match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", message, flags=re.IGNORECASE)
    if not match:
        return None
    hour = int(match.group(1)) % 12
    minute = int(match.group(2) or 0)
    if match.group(3).lower() == "pm":
        hour += 12
    return existing.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _pending_action_updates(message: str, action: AssistantAction) -> dict[str, Any]:
    current_payload = dict(action.input_payload or {})
    parsed = _parse_relative_date(message)
    if action.tool_name in {"createTask", "createReminder"}:
        existing_due = _parse_iso_datetime(current_payload.get("due_date"))
        target = parsed or _time_only_update(message, existing_due)
        return {"due_date": target.isoformat()} if target is not None else {}
    if action.tool_name == "createCalendarEvent":
        existing_start = _parse_iso_datetime(current_payload.get("starts_at"))
        existing_end = _parse_iso_datetime(current_payload.get("ends_at"))
        target_start = parsed or _time_only_update(message, existing_start)
        if target_start is None:
            return {}
        duration = (existing_end - existing_start) if existing_start is not None and existing_end is not None else timedelta(hours=1)
        if duration.total_seconds() <= 0:
            duration = timedelta(hours=1)
        return {
            "starts_at": target_start.isoformat(),
            "ends_at": (target_start + duration).isoformat(),
        }
    return {}


def _pending_action_followup_plan(db: Session, message: str, context: dict[str, Any]) -> dict[str, Any] | None:
    intent = _pending_action_intent(message)
    if intent is None:
        return None
    session_id = str(context.get("session_id") or "").strip()
    if not session_id:
        return None
    pending_actions = _list_pending_confirmation_actions(db, session_id)
    if not pending_actions:
        return {
            "reply": "I do not see a pending draft to update, confirm, or cancel. Create or open a draft first.",
            "suggested_prompts": ["Create a follow-up task", "Schedule a showing", "Show pending approvals"],
            "actions": [],
        }
    if len(pending_actions) > 1:
        return {
            "reply": "I found more than one pending draft. Tell me which task, event, email, or approval you want to update.",
            "suggested_prompts": ["Show pending approvals", "Confirm the task draft", "Cancel the showing draft"],
            "actions": [],
        }
    action = pending_actions[0]
    if intent == "confirm":
        return {
            "reply": "I confirmed the pending draft.",
            "suggested_prompts": ["Show my tasks for today", "Open calendar", "What should I handle next?"],
            "actions": [{"tool_name": "confirmPendingAction", "arguments": {"action_id": action.id}}],
        }
    if intent == "cancel":
        return {
            "reply": "I cancelled the pending draft.",
            "suggested_prompts": ["Create a follow-up task", "Schedule a showing", "What should I handle next?"],
            "actions": [{"tool_name": "cancelPendingAction", "arguments": {"action_id": action.id}}],
        }
    updates = _pending_action_updates(message, action)
    if not updates:
        return {
            "reply": "I found the pending draft, but I need the new time or field you want changed.",
            "suggested_prompts": ["Change it to 2pm", "Move it to tomorrow at 10am", "Cancel that"],
            "actions": [],
        }
    return {
        "reply": "I updated the pending draft with your change.",
        "suggested_prompts": ["Confirm that", "Cancel that", "Change it again"],
        "actions": [{"tool_name": "updatePendingAction", "arguments": {"action_id": action.id, "updates": updates}}],
    }


def _extract_mail_search_query(message: str) -> str | None:
    patterns = (
        r"(?:emails?|messages?|mail)\s+from\s+(.+)$",
        r"(?:search|find|look for|check)\s+(?:my\s+)?(?:emails?|messages?|mail|inbox)\s+(?:for|from)\s+(.+)$",
        r"do i have any\s+(?:emails?|messages?|mail)\s+from\s+(.+)$",
        r"do i have anything\s+from\s+(.+)$",
        r"show me\s+(?:emails?|messages?|mail)\s+from\s+(.+)$",
        r"is there\s+(?:a|an|any)\s+(?:email|message|mail)\s+from\s+(.+?)(?:\s+in\s+(?:my\s+)?inbox)?$",
        r"are there\s+any\s+(?:emails?|messages?|mail)\s+from\s+(.+?)(?:\s+in\s+(?:my\s+)?inbox)?$",
    )
    for pattern in patterns:
        match = re.search(pattern, message.strip(), flags=re.IGNORECASE)
        if match:
            candidate = match.group(1).strip(" .?!,;:\"'")
            candidate = re.sub(r"\s+in\s+(?:my\s+)?inbox$", "", candidate, flags=re.IGNORECASE).strip(" .?!,;:\"'")
            if candidate:
                return candidate
    return None


def _is_mail_inbox_search_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if not normalized:
        return False
    if _is_finance_tool_request(message) or _is_download_request(message, context):
        return False
    if _extract_mail_search_query(message):
        return True
    if not any(term in normalized for term in ("email", "emails", "mail", "inbox", "message", "messages")):
        return False
    return any(phrase in normalized for phrase in ("from ", "sender", "sent by", "in my inbox", "check inbox"))


def _proposal_variant(message: str) -> str:
    normalized = message.lower()
    if "refinance" in normalized or "refi" in normalized:
        return "refinance"
    if "agent" in normalized or "listing agent" in normalized or "team comparison" in normalized:
        return "agent"
    return "buyer"


def _parse_finance_scenario(message: str) -> dict[str, Any]:
    normalized = message.lower()
    home_price = _extract_number(r"(?:home price|purchase price|price|for)\s*\$?([\d,.]+k?)", message) or 825000
    explicit_down = _extract_number(r"(?:down payment|down)\s*\$?([\d,.]+k?)", message)
    down_percent = _extract_number(r"(\d+(?:\.\d+)?)\s*%\s*down", message)
    down_payment = explicit_down if explicit_down is not None else (home_price * (down_percent or 10) / 100)
    rate = _extract_number(r"(?:rate|interest(?: rate)?|at)\s*(\d+(?:\.\d+)?)\s*%", normalized) or 6.625
    term_years = 15 if "15 year" in normalized or "15-year" in normalized else 20 if "20 year" in normalized or "20-year" in normalized else 30
    taxes = _extract_number(r"(?:taxes|property taxes)\s*\$?([\d,.]+k?)", message) or 0
    insurance = _extract_number(r"(?:insurance|homeowners insurance)\s*\$?([\d,.]+k?)", message) or 0
    monthly_pmi = _extract_number(r"(?:pmi|mip)\s*\$?([\d,.]+k?)", message) or 0
    monthly_hoa = _extract_number(r"(?:hoa)\s*\$?([\d,.]+k?)", message) or 0
    current_balance = _extract_number(r"(?:current balance|balance)\s*\$?([\d,.]+k?)", message)
    current_rate = _extract_number(r"(?:current rate)\s*(\d+(?:\.\d+)?)\s*%", normalized)
    current_payment = _extract_number(r"(?:current payment)\s*\$?([\d,.]+k?)", message)
    return {
        "home_price": home_price,
        "down_payment": down_payment,
        "annual_rate_percent": rate,
        "term_years": term_years,
        "annual_taxes": taxes,
        "annual_insurance": insurance,
        "monthly_pmi": monthly_pmi,
        "monthly_hoa": monthly_hoa,
        "current_loan_balance": current_balance,
        "current_rate_percent": current_rate,
        "current_term_years": term_years,
        "current_monthly_payment": current_payment,
    }


def _finance_request_needs_property_details(message: str, context: dict[str, Any]) -> bool:
    if not _is_finance_tool_request(message):
        return False
    route = str(context.get("route") or "")
    if route.startswith("/finance"):
        return False
    if str(context.get("entity_type") or "") in {"listing", "property"} and context.get("entity_id") is not None:
        return False
    normalized = message.lower()
    has_price = _extract_number(r"(?:home price|purchase price|price|for)\s*\$?([\d,.]+k?)", message) is not None
    if has_price:
        return False
    scenario_terms = (
        "mortgage scenario",
        "mortgage scenarios",
        "run mortgage",
        "mortgage breakdown",
        "30-year fixed",
        "30 year fixed",
        "15-year fixed",
        "15 year fixed",
        "arm options",
        "arm option",
    )
    return any(term in normalized for term in scenario_terms)


def _message_references_document(message: str) -> bool:
    normalized = message.lower()
    document_phrases = (
        "this pdf",
        "this document",
        "attached pdf",
        "attached document",
        "attachment",
        "summarize this",
        "summarise this",
    )
    return any(phrase in normalized for phrase in document_phrases)


def _is_document_intelligence_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if not normalized or not _pdf_documents_from_context(context):
        return False
    if _is_finance_tool_request(message) or _is_download_request(message, context) or _is_document_kb_comparison_request(message, context):
        return False

    document_prompts = (
        "summarize this",
        "summarise this",
        "summarize this pdf",
        "summary",
        "what is this document",
        "what kind of document",
        "is this a",
        "what are the key dates",
        "key dates",
        "deadline",
        "deadlines",
        "what matters",
        "explain this",
        "simple terms",
        "what fees",
        "what costs",
        "what contingencies",
        "what disclosures",
        "what repairs",
        "what issues",
        "what appears missing or unclear",
        "missing or unclear",
        "action items",
        "action item",
        "create tasks from this",
        "create reminders from this",
    )
    focused_terms = (
        "loan estimate",
        "purchase agreement",
        "inspection report",
        "disclosure package",
        "addendum",
        "escrow",
        "title",
        "fees",
        "contingenc",
        "repair",
        "issue",
        "deadline",
        "document type",
    )
    return any(term in normalized for term in document_prompts) or (
        _message_references_document(message) and any(term in normalized for term in focused_terms)
    )


def _is_document_intelligence_without_document(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if _pdf_documents_from_context(context):
        return False
    if not any(term in normalized for term in ("pdf", "document", "packet", "attachment", "file")):
        return False
    return any(
        term in normalized
        for term in (
            "summarize",
            "what is this",
            "what kind of document",
            "key dates",
            "deadline",
            "what matters",
            "explain this",
            "create tasks",
            "action items",
            "missing or unclear",
            "fees",
            "contingencies",
            "disclosures",
            "inspection",
        )
    )


def _is_document_kb_comparison_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if not normalized or not _pdf_documents_from_context(context):
        return False
    if _is_finance_tool_request(message) or _is_download_request(message, context):
        return False
    if any(phrase in normalized for phrase in ("appears missing or unclear", "missing or unclear", "action items")) and not any(
        term in normalized
        for term in ("compare", "compare against", "california", "knowledge base", "disclosure concepts")
    ):
        return False

    summary_only = any(term in normalized for term in ("summarize this", "summarise this", "summary", "summarize the document"))
    comparison_indicators = (
        "compare",
        "coverage",
        "cover what",
        "covers",
        "present",
        "missing",
        "not found",
        "mention",
        "mentioned",
        "pay attention",
        "compare against",
        "how does this compare",
        "california usually requires",
        "major disclosure topics",
        "what should i look into",
    )
    concept_terms = (
        "disclosure",
        "disclosures",
        "tds",
        "nhd",
        "spq",
        "agency",
        "fiduciary",
        "dual agency",
        "escrow",
        "title",
        "loan",
        "apr",
        "ltv",
        "dti",
        "mortgage",
        "california",
        "inspection",
        "contingency",
        "contingencies",
    )

    comparison_like = any(term in normalized for term in comparison_indicators)
    concept_like = any(term in normalized for term in concept_terms)
    if summary_only and not comparison_like:
        return False
    return comparison_like and (concept_like or _message_references_document(message) or bool(context.get("attachments")))


def _is_document_kb_comparison_without_document(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if _pdf_documents_from_context(context):
        return False
    if not any(term in normalized for term in ("pdf", "document", "packet", "attachment", "file")):
        return False
    return any(term in normalized for term in ("compare", "coverage", "missing", "mention", "present", "california usually requires", "compare against"))


def _comparison_task_requested(message: str) -> bool:
    normalized = message.lower()
    return any(phrase in normalized for phrase in ("create task", "create tasks", "reminder", "reminders", "follow-up task", "follow up task"))


def _extract_explicit_document_id(message: str) -> str | None:
    match = re.search(r"\b(?:document|pdf|attachment)\s+([0-9a-f]{32})\b", message, flags=re.IGNORECASE)
    return match.group(1) if match else None


def _pdf_documents_from_context(context: dict[str, Any]) -> list[dict[str, str]]:
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in (context.get("attachments") or []) + (context.get("session_attachments") or []):
        if not isinstance(item, dict):
            continue
        if str(item.get("kind") or "").lower() != "pdf":
            continue
        doc_id = str(item.get("document_id") or item.get("id") or "").strip()
        if not doc_id or doc_id in seen:
            continue
        seen.add(doc_id)
        candidates.append(
            {
                "document_id": doc_id,
                "filename": str(item.get("file_name") or item.get("filename") or "document.pdf"),
            }
        )
    return candidates


def _select_pdf_document_from_context(message: str, context: dict[str, Any]) -> tuple[dict[str, str] | None, str | None]:
    pdf_documents = _pdf_documents_from_context(context)
    if not pdf_documents:
        return None, "I need a PDF or document attached first."

    request_pdfs = [
        item for item in (context.get("attachments") or [])
        if isinstance(item, dict) and str(item.get("kind") or "").lower() == "pdf"
    ]
    if len(request_pdfs) == 1:
        document_id = str(request_pdfs[0].get("document_id") or request_pdfs[0].get("id") or "").strip()
        selected = next((item for item in pdf_documents if item["document_id"] == document_id), None)
        if selected is not None:
            return selected, None

    explicit_document_id = _extract_explicit_document_id(message)
    if explicit_document_id:
        selected = next((item for item in pdf_documents if item["document_id"] == explicit_document_id), None)
        if selected is not None:
            return selected, None

    if len(pdf_documents) == 1:
        return pdf_documents[0], None

    normalized = message.lower()
    matches = []
    for item in pdf_documents:
        filename = str(item.get("filename") or "").strip().lower()
        stem = filename.rsplit(".", 1)[0]
        if filename and filename in normalized:
            matches.append(item)
        elif stem and stem in normalized:
            matches.append(item)
    deduped = []
    seen_ids: set[str] = set()
    for item in matches:
        if item["document_id"] in seen_ids:
            continue
        seen_ids.add(item["document_id"])
        deduped.append(item)
    if len(deduped) == 1:
        return deduped[0], None

    options = ", ".join(item["filename"] for item in pdf_documents[:4])
    return None, f"I found multiple PDFs in this conversation, so I need you to specify which one to use: {options}."


def _ensure_document_tool_action(plan: dict[str, Any], *, message: str, context: dict[str, Any]) -> dict[str, Any]:
    existing_actions = [item for item in plan.get("actions", []) if isinstance(item, dict)]
    has_document_action = any(
        str(item.get("tool_name") or "") in {"getDocumentContent", "analyzeDocumentIntelligence", "compareDocumentToKnowledgeBase"}
        for item in existing_actions
    )
    already_in_plan = {
        str(item.get("arguments", {}).get("document_id"))
        for item in existing_actions
        if str(item.get("tool_name") or "") == "getDocumentContent" and isinstance(item.get("arguments"), dict)
    }
    already_retrieved = set(str(item) for item in (context.get("retrieved_document_ids") or []))
    pdf_documents = _pdf_documents_from_context(context)
    if not pdf_documents:
        return plan

    has_new_pdf_attachments = any(
        isinstance(item, dict) and str(item.get("kind") or "").lower() == "pdf"
        for item in (context.get("attachments") or [])
    )
    should_trigger = has_new_pdf_attachments or _message_references_document(message)
    if not should_trigger:
        return plan

    injected: list[dict[str, Any]] = []
    if not has_document_action:
        for document in pdf_documents:
            doc_id = document["document_id"]
            if doc_id in already_in_plan or doc_id in already_retrieved:
                continue
            injected.append(
                {
                    "tool_name": "getDocumentContent",
                    "arguments": {
                        "document_id": doc_id,
                        "chunk_index": 0,
                        "chunk_size": 4000,
                    },
                }
            )

    needs_primary_document_action = not any(
        str(item.get("tool_name") or "") in {"analyzeDocumentIntelligence", "compareDocumentToKnowledgeBase"}
        for item in existing_actions
    )
    selected_document, _ = _select_pdf_document_from_context(message, context)
    if needs_primary_document_action and selected_document is not None:
        if _is_document_kb_comparison_request(message, context):
            injected.append(
                {
                    "tool_name": "compareDocumentToKnowledgeBase",
                    "arguments": {
                        "document_id": selected_document["document_id"],
                        "query": message,
                        "top_k": 8,
                        "max_concepts": 6,
                    },
                }
            )
        elif _is_document_intelligence_request(message, context):
            injected.append(
                {
                    "tool_name": "analyzeDocumentIntelligence",
                    "arguments": {
                        "document_id": selected_document["document_id"],
                        "query": message,
                    },
                }
            )

    if not injected:
        return plan

    merged_actions = injected + existing_actions
    updated = dict(plan)
    updated["actions"] = merged_actions[:6]
    updated["needs_continuation"] = True
    if not str(updated.get("reply") or "").strip():
        updated["reply"] = "I'm retrieving the attached document content now."
    return updated


def _sanitize_document_claims(reply: str) -> str:
    lowered = reply.lower()
    blocked_phrases = (
        "i cannot read pdfs",
        "i can't read pdfs",
        "i cannot extract content from pdf attachments",
    )
    if any(phrase in lowered for phrase in blocked_phrases):
        return "I can read uploaded documents. I will retrieve the document content now and analyze it."
    return reply


def _is_finance_tool_request(message: str) -> bool:
    normalized = message.lower()
    finance_phrases = (
        "mortgage scenario",
        "mortgage scenarios",
        "run mortgage",
        "mortgage breakdown",
        "compare 30-year",
        "compare 30 year",
        "30-year fixed",
        "30 year fixed",
        "15-year fixed",
        "15 year fixed",
        "arm options",
        "arm option",
        "mortgage payment",
        "monthly payment",
        "affordability",
        "dti",
        "ltv",
        "closing costs",
        "test rates",
        "rate options",
        "finance tab",
        "proposal spreadsheet",
        "proposal sheet",
        "proposal email",
    )
    return any(phrase in normalized for phrase in finance_phrases)


def _has_page_context(context: dict[str, Any]) -> bool:
    return isinstance(context.get("page_context"), dict) and bool(context.get("page_context"))


def _is_page_review_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if not normalized:
        return False
    review_phrases = (
        "what's on this page",
        "whats on this page",
        "what matters on this page",
        "what matters most on this page",
        "review this page",
        "review this screen",
        "what am i looking at",
        "what matters here",
        "what matters most here",
        "what should i do here",
        "what should i do on this page",
        "what should i do on this screen",
        "what else stands out here",
        "what stands out on this page",
    )
    if any(phrase in normalized for phrase in review_phrases):
        return True
    return _has_page_context(context) and any(
        phrase in normalized
        for phrase in (
            "what is on this page",
            "handle what is on this page",
            "summarize this page",
            "summarise this page",
            "summarize what matters on this page",
            "summarise what matters on this page",
        )
    )


def _download_category_from_message(message: str) -> str | None:
    return infer_download_category_hint(message)


def _download_created_window(message: str) -> tuple[datetime | None, datetime | None]:
    normalized = message.lower()
    now = _assistant_local_now()
    if "today" in normalized:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return start, start + timedelta(days=1)
    if "yesterday" in normalized:
        start = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start, start + timedelta(days=1)
    return None, None


def _extract_explicit_walkthrough_id(message: str) -> str | None:
    match = re.search(r"\b(?:walkthrough|tour)\s+([0-9a-f]{32})\b", message, flags=re.IGNORECASE)
    return match.group(1) if match else None


def _active_walkthrough_id(context: dict[str, Any]) -> str | None:
    if str(context.get("entity_type") or "") == "walkthrough" and context.get("entity_id"):
        return str(context.get("entity_id"))
    if context.get("active_walkthrough_id"):
        return str(context.get("active_walkthrough_id"))
    return None


def _is_walkthrough_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower()
    terms = (
        "walkthrough",
        "3d tour",
        "3d walkthrough",
        "gaussian splat",
        "splat asset",
        "listing tour",
        "tour link",
    )
    if any(term in normalized for term in terms):
        return True
    return bool(_active_walkthrough_id(context)) and any(
        phrase in normalized
        for phrase in (
            "is it ready",
            "is the tour ready",
            "attach it to the listing",
            "generate listing copy from this",
            "generate social copy from this",
            "send the link",
        )
    )


def _has_active_download_context(context: dict[str, Any]) -> bool:
    return bool(str(context.get("active_download_id") or "").strip())


def _extract_explicit_download_id(message: str) -> str | None:
    match = re.search(r"\b(?:managed\s+download|download)\s+([0-9a-f]{32})\b", message, flags=re.IGNORECASE)
    return match.group(1) if match else None


def _is_download_attach_followup_request(message: str, context: dict[str, Any]) -> bool:
    if not _has_active_download_context(context):
        return False
    if _download_category_from_message(message):
        return False
    normalized = message.lower()
    return any(phrase in normalized for phrase in ("attach that", "attach it", "email that", "email it"))


def _download_review_mode_from_message(message: str) -> str:
    return infer_review_mode(message)


def _download_review_reference_from_message(message: str, context: dict[str, Any]) -> str | None:
    explicit_id = _extract_explicit_download_id(message)
    if explicit_id:
        return None
    normalized = message.strip()
    normalized_lower = normalized.lower()
    if (
        _has_active_download_context(context)
        and str(context.get("route") or "").startswith("/downloads")
        and any(
        phrase in normalized_lower
        for phrase in ("what else did you find", "what else matters", "compare that", "compare it", "summarize that", "summarize it", "review that", "review it", "is this file important")
        )
    ):
        return str(context.get("active_download_name") or context.get("active_download_query") or "").strip() or None
    patterns = (
        r"(?:what did you find in|what matters in|what's in|whats in|review|summari[sz]e|compare)\s+(.+)$",
        r"(?:tell me what matters in|tell me what's in|tell me what is in)\s+(.+)$",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized, flags=re.IGNORECASE)
        if not match:
            continue
        candidate = match.group(1).strip(" .?!,;:\"'")
        candidate = re.sub(r"\bto california requirements\b.*$", "", candidate, flags=re.IGNORECASE).strip(" .?!,;:\"'")
        candidate = re.sub(r"\bagainst california requirements\b.*$", "", candidate, flags=re.IGNORECASE).strip(" .?!,;:\"'")
        if candidate:
            return candidate
    active_name = str(context.get("active_download_name") or "").strip()
    return active_name or None


def _is_download_review_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if not normalized or _pdf_documents_from_context(context):
        return False
    if any(term in normalized for term in ("deal timeline", "this deal", "this lead", "transaction coordinator", "tc status")):
        return False
    if _is_finance_tool_request(message):
        return False
    if not _has_active_download_context(context) and any(
        phrase in normalized for phrase in ("this pdf", "this document", "this file", "attachment", "attached")
    ):
        return False
    if _extract_explicit_download_id(message):
        return True
    review_terms = (
        "what did you find in",
        "what matters in",
        "what's in",
        "whats in",
        "review",
        "summarize",
        "summarise",
        "compare",
        "important",
        "is this file important",
        "what else did you find",
        "what else matters",
    )
    file_terms = (
        "disclosure",
        "loan estimate",
        "csv",
        "xml",
        "json",
        "report",
        "packet",
        "spreadsheet",
        "file",
        "document",
        "pdf",
        "download",
    )
    if (
        _has_active_download_context(context)
        and str(context.get("route") or "").startswith("/downloads")
        and any(term in normalized for term in review_terms)
    ):
        return True
    if not any(term in normalized for term in review_terms):
        return False
    return any(term in normalized for term in file_terms) or bool(_download_review_reference_from_message(message, context))


def _is_download_request(message: str, context: dict[str, Any]) -> bool:
    return (
        _is_download_tool_request(message)
        or _is_download_review_request(message, context)
        or _is_download_attach_followup_request(message, context)
        or _is_download_review_without_context(message, context)
    )


def _is_download_review_without_context(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if _pdf_documents_from_context(context) or _has_active_download_context(context):
        return False
    return any(phrase in normalized for phrase in ("is this file important", "review this file", "summarize this file", "what matters in this file"))


def _is_download_tool_request(message: str) -> bool:
    normalized = message.lower()
    normalized_command = re.sub(r"\s+", " ", normalized).strip(" .?!")
    if normalized_command in {"go to downloads", "open downloads", "open the downloads", "take me to downloads", "take me to the downloads"}:
        return False
    download_phrases = (
        "downloads",
        "downloads shelf",
        "generated file",
        "generated files",
        "latest file",
        "latest report",
        "latest spreadsheet",
        "latest export",
        "latest pdf",
        "latest csv",
        "attach that spreadsheet",
        "attach the spreadsheet",
        "attach the latest",
        "attach the file",
        "send the latest report",
        "what files did i generate",
        "files did i generate",
        "generated today",
        "open the csv",
        "open the pdf",
    )
    if any(phrase in normalized for phrase in download_phrases):
        return True
    if "attach" in normalized and ("spreadsheet" in normalized or "csv" in normalized or "pdf" in normalized or "report" in normalized or "file" in normalized):
        return True
    if ("download" in normalized or "file" in normalized or "report" in normalized) and ("open" in normalized or "find" in normalized or "list" in normalized or "show" in normalized):
        return True
    return False


def _is_navigation_request(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    if not normalized:
        return False
    if "take me to" in normalized or "go to" in normalized:
        return True
    return normalized.startswith("open ") and any(
        term in normalized
        for term in (
            "leads",
            "tasks",
            "calendar",
            "mail",
            "inbox",
            "pipeline",
            "finance",
            "calculator",
            "settings",
            "preferences",
            "downloads",
            "download",
        )
    )


def _is_ca_real_estate_kb_request(message: str) -> bool:
    normalized = message.lower().strip()
    if not normalized:
        return False
    if _is_finance_tool_request(message) or _is_download_tool_request(message):
        return False
    if any(phrase in normalized for phrase in ("this pdf", "this document", "attached", "attachment", "summarize this")):
        return False

    starters = (
        "what is",
        "what are",
        "what happens",
        "why is",
        "why are",
        "why does",
        "how does",
        "how do",
        "if",
        "explain",
        "define",
        "tell me about",
        "can a seller",
        "can a buyer",
        "can they",
        "when does",
    )
    domain_terms = (
        "california real estate",
        "agency",
        "fiduciary",
        "dual agency",
        "agency disclosure",
        "disclosure",
        "disclosures",
        "transfer disclosure",
        "tds",
        "spq",
        "natural hazard",
        "nhd",
        "escrow",
        "title insurance",
        "title",
        "deed",
        "deeds",
        "record",
        "recorded",
        "recording",
        "recordation",
        "unrecorded",
        "adverse possession",
        "vesting",
        "grant deed",
        "quitclaim deed",
        "trust fund",
        "fair housing",
        "redlining",
        "steering",
        "blockbusting",
        "dre",
        "listing agreement",
        "buyer representation",
        "contingency",
        "liquidated damages",
        "earnest money",
        "recording",
        "recordation",
        "transfer tax",
        "apr",
        "arm",
        "fha",
        "va",
        "jumbo",
        "ltv",
        "dti",
        "appraisal",
        "home inspection",
        "zoning",
        "easement",
        "mello-roos",
        "property tax",
        "fee simple",
        "joint tenancy",
        "tenancy in common",
        "probate",
        "probate sale",
        "trust sale",
        "trustee",
        "open house",
        "landlord",
        "tenant",
        "schools",
        "school",
        "crime",
        "neighborhood",
        "good for families",
        "material fact",
        "roof leak",
        "water damage",
        "advertising",
        "marketing compliance",
        "broker escalation",
        "legal advice",
        "attorney",
        "cpa",
        "investor",
        "licensing",
        "broker supervision",
        "salesperson",
    )

    asks_for_explanation = normalized.endswith("?") or any(normalized.startswith(item) for item in starters)
    if any(phrase in normalized for phrase in ("what happens", "can they", "claim the house back", "back out")):
        asks_for_explanation = True
    if "simpl" in normalized or "plain english" in normalized or "client" in normalized or "exam" in normalized:
        asks_for_explanation = True

    return asks_for_explanation and any(term in normalized for term in domain_terms)


def _lead_id_from_context(context: dict[str, Any]) -> int | None:
    raw_id = context.get("entity_id") if str(context.get("entity_type") or "") == "lead" else None
    if raw_id is None:
        route = str(context.get("route") or "")
        match = re.match(r"^/leads/(\d+)(?:$|[/?#])", route)
        raw_id = match.group(1) if match else None
    if raw_id is None:
        return None
    try:
        return int(raw_id)
    except (TypeError, ValueError):
        return None


def _is_deal_date_lookup_request(message: str, context: dict[str, Any]) -> bool:
    del context
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    if not normalized:
        return False
    date_terms = ("when is", "what is the date", "what's the date", "date", "deadline", "due")
    milestone_terms = (
        "inspection contingency",
        "inspection removal",
        "contingency removal",
        "remove contingencies",
        "remove contingency",
        "loan contingency",
        "appraisal contingency",
        "close of escrow",
        "closing date",
        "possession date",
        "key date",
        "key dates",
    )
    return any(term in normalized for term in date_terms) and any(term in normalized for term in milestone_terms)


def _is_transaction_coordinator_request(message: str, context: dict[str, Any]) -> bool:
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    if not normalized:
        return False
    if _pdf_documents_from_context(context):
        return False
    tc_phrases = (
        "tc status",
        "transaction coordinator status",
        "transaction coordinator do next",
        "tc need to do next",
        "tc needs to do next",
        "what does the tc need",
        "what should the tc",
        "transaction side",
        "handle the transaction",
        "prepare this deal for closing",
        "prepare the deal for closing",
        "prepare this transaction for closing",
        "prepare this deal to close",
        "what needs signatures",
        "needs signatures",
        "next deadline",
        "still need from the seller",
        "still need from the buyer",
    )
    if any(phrase in normalized for phrase in tc_phrases):
        return True
    if "transaction coordinator" in normalized and any(term in normalized for term in ("status", "missing", "next", "deadline", "risk", "closing", "prepare")):
        return True
    if _is_deal_date_lookup_request(message, context):
        return True
    if re.search(r"\b(?:documents?|docs?)\b.*\b(?:missing|need|still need)\b|\b(?:missing|need|still need)\b.*\b(?:documents?|docs?)\b", normalized):
        return _lead_id_from_context(context) is not None or any(term in normalized for term in ("deal", "transaction", "tc", "coordinator"))
    if re.search(r"\bdeadlines?\b.*\b(?:matter|transaction|deal)\b", normalized):
        return _lead_id_from_context(context) is not None
    return False


def _lead_id_for_transaction_request(db: Session, message: str, context: dict[str, Any]) -> int | None:
    lead_id = _lead_id_from_context(context)
    if lead_id is not None:
        return lead_id
    reference = _extract_person_or_lead_reference(message)
    if not reference:
        return None
    if reference.strip().lower() in {"closing", "the deal", "this deal", "deal", "transaction", "the transaction"}:
        return None
    lead = _find_lead_by_name_tokens(db, reference, context.get("team_id"))
    return lead.id if lead is not None else None


def _matching_transaction_obligations(snapshot: Any, query: str) -> list[Any]:
    normalized = re.sub(r"\s+", " ", (query or "").strip().lower())
    obligations = list(getattr(snapshot, "obligations", None) or [])
    if not obligations:
        return []
    if "next deadline" in normalized:
        return sorted(obligations, key=lambda item: str(getattr(item, "due_date", "") or ""))[:1]
    match_terms: list[str] = []
    if "inspection" in normalized:
        match_terms.append("inspection")
    if "loan" in normalized:
        match_terms.append("loan")
    if "appraisal" in normalized:
        match_terms.append("appraisal")
    if "escrow" in normalized or "closing" in normalized:
        match_terms.extend(["escrow", "closing"])
    if not match_terms and ("contingenc" in normalized or "remove contingencies" in normalized):
        match_terms.append("contingenc")
    if not match_terms:
        return []
    matches: list[Any] = []
    for obligation in obligations:
        haystack = f"{getattr(obligation, 'title', '')} {getattr(obligation, 'description', '')}".lower()
        if any(term in haystack for term in match_terms):
            matches.append(obligation)
    return matches


def _transaction_coordinator_reply_for_query(snapshot: Any, query: str) -> str:
    normalized = re.sub(r"\s+", " ", (query or "").strip().lower())
    base = build_transaction_coordinator_answer(snapshot, query=query)
    prefix: list[str] = []
    date_matches = _matching_transaction_obligations(snapshot, query)
    if date_matches and any(term in normalized for term in ("when is", "date", "deadline", "due", "contingenc", "removal")):
        prefix.append("Matching transaction date:")
        for item in date_matches[:3]:
            due = getattr(item, "due_date", None) or "Date not clear yet"
            description = getattr(item, "description", "") or "Extracted from the current transaction signals."
            prefix.append(f"- {item.title}: {due}. {description}")
    if re.search(r"\bmissing\b|\bdocuments?\b.*\bmissing\b", normalized) and getattr(snapshot, "missing_items", None):
        prefix.append("Missing items:")
        for item in list(snapshot.missing_items)[:4]:
            prefix.append(f"- {item.title}: {item.description}")
    if "deadline" in normalized and getattr(snapshot, "obligations", None):
        prefix.append("Deadlines and obligations:")
        for item in list(snapshot.obligations)[:4]:
            due = f" due {item.due_date}" if item.due_date else ""
            prefix.append(f"- {item.title}{due}: {item.description}")
    if "risk" in normalized and getattr(snapshot, "risks", None):
        prefix.append("Risks:")
        for item in list(snapshot.risks)[:4]:
            prefix.append(f"- {item.title}: {item.description}")
    if "next" in normalized and getattr(snapshot, "next_actions", None):
        prefix.append("Next transaction coordinator actions:")
        for item in list(snapshot.next_actions)[:4]:
            prefix.append(f"- {item.title}: {item.description}")
    if not prefix:
        return base
    return f"{chr(10).join(prefix)}\n\n{base}"


def _is_deal_timeline_request(message: str, context: dict[str, Any]) -> bool:
    normalized = message.lower().strip()
    if not normalized:
        return False
    if _is_finance_tool_request(message) or _is_download_request(message, context) or _is_transaction_coordinator_request(message, context):
        return False
    if any(phrase in normalized for phrase in ("this pdf", "this document", "attachment", "summarize this pdf")):
        return False
    timeline_terms = (
        "what's going on with this deal",
        "what is going on with this deal",
        "what's going on with the deal",
        "what is the status of this deal",
        "summarize this deal timeline",
        "what's coming up next",
        "what is coming up next",
        "coming up next",
        "what deadlines are approaching",
        "what deadlines are coming up",
        "what is at risk",
        "what's at risk",
        "at risk",
        "what's missing",
        "what is missing",
        "what have i not done yet",
        "what should i do next",
        "what should we do next",
        "what could go wrong",
        "what could blow up",
        "what's blocking this deal",
        "what is blocking this deal",
        "blocking this deal",
        "deal timeline",
        "deal status",
    )
    in_lead_context = str(context.get("entity_type") or "") == "lead" or str(context.get("route") or "").startswith("/leads/")
    return in_lead_context and any(term in normalized for term in timeline_terms)


def _kb_followup_plan_from_history(
    history: list[AssistantMessageResponse],
    *,
    message: str = "",
    context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if context and _comparison_task_requested(message) and (
        _is_document_intelligence_request(message, context) or _is_document_kb_comparison_request(message, context)
    ):
        return None
    if not history:
        return None
    latest_message = history[-1]
    if latest_message.role != "assistant":
        return None
    informational_action = next(
        (
            action
            for action in latest_message.actions
            if action.tool_name in {"searchCaliforniaRealEstateKnowledgeBase", "compareDocumentToKnowledgeBase", "analyzeDocumentIntelligence", "getDealTimeline", "reviewManagedDownload", "reviewCurrentPage"}
            and action.status == "completed"
        ),
        None,
    )
    if informational_action is None:
        return None
    payload = informational_action.result_payload if isinstance(informational_action.result_payload, dict) else {}
    reply_candidate = ""
    if informational_action.tool_name == "searchCaliforniaRealEstateKnowledgeBase":
        reply_candidate = str(payload.get("answer") or "").strip()
    elif informational_action.tool_name == "compareDocumentToKnowledgeBase":
        reply_candidate = str(payload.get("summary") or "").strip()
    elif informational_action.tool_name == "analyzeDocumentIntelligence":
        reply_candidate = str(payload.get("summary") or "").strip()
    elif informational_action.tool_name == "getDealTimeline":
        summary = payload.get("summary")
        if isinstance(summary, dict):
            reply_candidate = str(summary.get("headline") or "").strip()
    elif informational_action.tool_name == "reviewManagedDownload":
        reply_candidate = str(payload.get("assistant_answer") or payload.get("summary") or "").strip()
    elif informational_action.tool_name == "reviewCurrentPage":
        reply_candidate = str(payload.get("assistant_answer") or payload.get("summary") or "").strip()
    if reply_candidate and reply_candidate not in (latest_message.content or ""):
        return {
            "reply": reply_candidate,
            "suggested_prompts": [],
            "actions": [],
            "needs_continuation": False,
        }
    return {
        "reply": "",
        "suggested_prompts": [],
        "actions": [],
        "needs_continuation": False,
    }


def _deterministic_plan(db: Session, message: str, context: dict[str, Any]) -> dict[str, Any]:
    normalized = message.lower()
    actions: list[dict[str, Any]] = []
    reply = (
        "I'm not totally sure what you want me to do yet. I can help with tasks, calendar, leads, documents, "
        "downloads, finance, or transaction coordination. Try something like \"show my week,\" \"check this deal's risks,\" "
        "or \"create a follow-up task for Joe.\""
    )
    crm_name_lookup = _crm_name_lookup_query(db, message, context)
    crm_status_lookup = _crm_status_lookup(db, message, context)
    lead_portfolio_lookup = _is_lead_portfolio_status_request(message, context)
    finance_prompts = [
        "Calculate a mortgage payment for $825,000 with 10% down at 6.625%",
        "Compare affordability with $14,500 income, $850 debt, and $4,200 housing",
        "Create a proposal spreadsheet for a client and email it",
    ]
    pending_followup_plan = _pending_action_followup_plan(db, message, context)
    if pending_followup_plan:
        return pending_followup_plan
    if is_lead_creation_request(message):
        return build_lead_creation_plan(db, message=message, context=context)
    crm_plan = build_crm_update_plan(db, message=message, context=context) if is_crm_update_request(message) else None
    if crm_plan:
        return crm_plan
    daily_ops_plan = build_daily_ops_plan(message, context) if is_daily_ops_request(message) else None
    if daily_ops_plan:
        return daily_ops_plan
    if _is_transaction_coordinator_request(message, context):
        lead_id = _lead_id_for_transaction_request(db, message, context)
        if lead_id is None:
            reply = (
                "I can check transaction coordinator status, missing documents, deadlines, risks, and next actions, "
                "but I need a lead or deal selected first. Open a lead or tell me which lead/deal to review."
            )
        else:
            snapshot = compute_transaction_coordinator_snapshot(db, lead_id=lead_id, team_id=context.get("team_id"))
            actions.append({"tool_name": "getTransactionCoordinatorSnapshot", "arguments": {"lead_id": lead_id}})
            reply = _transaction_coordinator_reply_for_query(snapshot, message)
    elif _finance_request_needs_property_details(message, context):
        reply = (
            "I can run mortgage scenarios, but I need the property price, down payment, and loan terms first. "
            "Send those details or open the Finance workspace to use the default calculator scenario."
        )
    elif _is_page_review_request(message, context):
        actions.append({"tool_name": "reviewCurrentPage", "arguments": {"query": message}})
        reply = "I reviewed the current screen and pulled out what matters, what is at risk, and the next best steps."
    elif _is_mail_inbox_search_request(message, context):
        mail_query = _extract_mail_search_query(message) or message
        actions.append({"tool_name": "searchInboxMessages", "arguments": {"query": mail_query, "limit": 10}})
        reply = f'I searched your connected inbox for emails matching "{mail_query}".'
    elif _is_calendar_create_request(message, context):
        title, lead_reference, starts_at, ends_at, location = _calendar_event_defaults(message, context)
        actions.append(
            {
                "tool_name": "createCalendarEvent",
                "arguments": {
                    "title": title,
                    "starts_at": starts_at.isoformat(),
                    "ends_at": ends_at.isoformat(),
                    "description": message,
                    "lead_reference": lead_reference,
                    "location": location,
                },
            }
        )
        reply = f"I prepared {title.lower()} for {_format_local_datetime(starts_at)}."
    elif _is_calendar_lookup_request(message, context):
        start_at, end_at, label = _calendar_search_window(message)
        calendar_query = _extract_calendar_search_query(message)
        arguments: dict[str, Any] = {"limit": 10}
        if start_at is not None and end_at is not None:
            arguments["start_at"] = start_at.isoformat()
            arguments["end_at"] = end_at.isoformat()
        if calendar_query:
            arguments["query"] = calendar_query
        actions.append({"tool_name": "searchCalendarEvents", "arguments": arguments})
        if calendar_query and label:
            reply = f'I searched your connected calendar for {calendar_query} on {label}.'
        elif calendar_query:
            reply = f'I searched your connected calendar for meetings and events involving {calendar_query}.'
        elif label:
            reply = f'I searched your connected calendar for what is scheduled {label}.'
        else:
            reply = "I searched your connected calendar for matching meetings and events."
    elif _is_recent_leads_request(message):
        window = _recent_leads_window(message)
        actions.append({"tool_name": "listRecentLeads", "arguments": {"window": window, "limit": 10}})
        if window == "recent":
            reply = "I checked your most recent leads."
        else:
            reply = "I checked for new leads from today."
    elif crm_status_lookup:
        lead, lookup_query = crm_status_lookup
        actions.append({"tool_name": "searchCRMIntelligence", "arguments": {"query": lookup_query}})
        reply = _lead_status_reply(lead)
    elif lead_portfolio_lookup:
        reply = _lead_portfolio_status_reply(db, message, context)
    elif crm_name_lookup or _is_crm_search_request(message, context):
        actions.append({"tool_name": "searchCRMIntelligence", "arguments": {"query": message}})
        if crm_name_lookup:
            reply = f'I pulled the strongest CRM matches for "{crm_name_lookup}" and surfaced what matters most.'
        else:
            reply = _crm_intelligence_reply(db, message, context)
    elif _is_deal_timeline_request(message, context):
        lead_id = context.get("entity_id") if str(context.get("entity_type") or "") == "lead" else None
        if lead_id is None:
            reply = "I can summarize deal status, risks, deadlines, and next steps when I'm in a lead or deal context."
        else:
            timeline = compute_deal_timeline(db, lead_id=int(lead_id), team_id=context.get("team_id"))
            actions.append({"tool_name": "getDealTimeline", "arguments": {"lead_id": int(lead_id)}})
            reply = build_deal_timeline_answer(timeline, query=message)
    elif _is_walkthrough_request(message, context):
        walkthrough_id = _extract_explicit_walkthrough_id(message) or _active_walkthrough_id(context)
        listing_context_id = context.get("entity_id") if str(context.get("entity_type") or "") in {"listing", "property"} else None
        if any(term in normalized for term in ("processor", "configured", "colmap", "opensplat", "ffmpeg", "toolchain", "health")):
            actions.append({"tool_name": "getWalkthroughProcessorHealth", "arguments": {}})
            reply = "I checked the local walkthrough processor toolchain and will report the actual configured or missing pieces."
        elif walkthrough_id and "link to listing" not in normalized and any(term in normalized for term in ("share", "send", "tour link", "walkthrough link", "client link")):
            actions.append({"tool_name": "createWalkthroughShareLink", "arguments": {"walkthrough_id": walkthrough_id}})
            reply = "I created a controlled walkthrough share link."
        elif walkthrough_id and any(term in normalized for term in ("attach", "link to listing", "associate")):
            arguments: dict[str, Any] = {"walkthrough_id": walkthrough_id}
            if listing_context_id is not None:
                arguments["listing_id"] = int(listing_context_id)
            actions.append({"tool_name": "attachWalkthroughToListing", "arguments": arguments})
            reply = "I attached the walkthrough to the active listing context."
        elif walkthrough_id and any(term in normalized for term in ("copy", "caption", "description", "marketing")):
            channel = "social" if "social" in normalized or "caption" in normalized else "email" if "email" in normalized else "listing"
            actions.append({"tool_name": "generateWalkthroughMarketingCopy", "arguments": {"walkthrough_id": walkthrough_id, "channel": channel}})
            reply = "I generated marketing copy using the walkthrough metadata and readiness state."
        elif walkthrough_id and any(term in normalized for term in ("process", "generate", "create job", "reconstruct")):
            actions.append({"tool_name": "createWalkthroughProcessingJob", "arguments": {"walkthrough_id": walkthrough_id}})
            reply = "I created a walkthrough processing job and will report the real configured or unconfigured state."
        elif walkthrough_id and any(term in normalized for term in ("asset", "video", "file", "splat")):
            actions.append({"tool_name": "getWalkthroughAssets", "arguments": {"walkthrough_id": walkthrough_id}})
            reply = "I pulled the managed walkthrough assets without exposing raw storage paths."
        elif walkthrough_id:
            actions.append({"tool_name": "getWalkthroughStatus", "arguments": {"walkthrough_id": walkthrough_id}})
            reply = "I checked the walkthrough processing status."
        else:
            arguments = {"limit": 10}
            if listing_context_id is not None:
                arguments["listing_id"] = int(listing_context_id)
            actions.append({"tool_name": "listWalkthroughs", "arguments": arguments})
            reply = "I pulled the matching property walkthroughs and their current processing states."
    elif _is_download_review_request(message, context):
        review_mode = _download_review_mode_from_message(message)
        reference = _download_review_reference_from_message(message, context)
        explicit_download_id = _extract_explicit_download_id(message)
        actions.append(
            {
                "tool_name": "reviewManagedDownload",
                "arguments": {
                    "query": message,
                    "reference": reference,
                    "download_id": explicit_download_id,
                    "mode": review_mode,
                    "category_hint": _download_category_from_message(message),
                },
            }
        )
        reply = (
            "I'm comparing the matching managed download against California requirements now."
            if review_mode == "compare"
            else "I'm reviewing the matching managed download and will summarize what stands out."
        )
    elif _is_download_review_without_context(message, context):
        reply = "I can review a managed file, but I need an active file or a named download first. Open the file in Downloads or ask for the latest PDF/spreadsheet."
    elif _is_document_kb_comparison_without_document(message, context):
        reply = "I can compare a document against the California real estate knowledge base, but I need a PDF or document attached to do that review."
    elif _is_document_kb_comparison_request(message, context):
        document, selection_error = _select_pdf_document_from_context(message, context)
        if document is None:
            reply = selection_error or "I need a PDF or document attached first."
            return {
                "reply": reply,
                "suggested_prompts": ["Compare purchase_agreement.pdf", "Summarize disclosures.pdf", "Use the document I just uploaded"],
                "actions": actions,
            }
        comparison = analyze_document_against_ca_real_estate_kb(
            db,
            document_id=document["document_id"],
            query=message,
            related_entity_type=context.get("entity_type"),
            related_entity_id=context.get("entity_id"),
        )
        actions.append(
            {
                "tool_name": "compareDocumentToKnowledgeBase",
                "arguments": {
                    "document_id": document["document_id"],
                    "query": message,
                    "top_k": 8,
                    "max_concepts": 6,
                },
            }
        )
        if _comparison_task_requested(message):
            for action in comparison.recommended_actions[:2]:
                actions.append(action)
        reply = build_document_kb_comparison_answer(comparison)
    elif _is_document_intelligence_without_document(message, context):
        reply = "I can analyze the document type, key fields, deadlines, and action items, but I need a PDF or document attached first."
    elif _is_document_intelligence_request(message, context):
        document, selection_error = _select_pdf_document_from_context(message, context)
        if document is None:
            reply = selection_error or "I need a PDF or document attached first."
            return {
                "reply": reply,
                "suggested_prompts": ["Summarize purchase_agreement.pdf", "Compare disclosures.pdf", "Create tasks from the latest uploaded PDF"],
                "actions": actions,
            }
        analysis = analyze_document_intelligence(
            db,
            document_id=document["document_id"],
            query=message,
            related_entity_type=context.get("entity_type"),
            related_entity_id=context.get("entity_id"),
        )
        actions.append(
            {
                "tool_name": "analyzeDocumentIntelligence",
                "arguments": {
                    "document_id": document["document_id"],
                    "query": message,
                },
            }
        )
        tasks_staged = False
        if _comparison_task_requested(message):
            for action in analysis.recommended_actions[:3]:
                actions.append(action)
            tasks_staged = bool(analysis.recommended_actions)
        reply = build_document_intelligence_answer(analysis, query=message, tasks_staged=tasks_staged)
    elif _is_ca_real_estate_kb_request(message):
        matches = search_ca_real_estate_kb(message, top_k=5)
        actions.append(
            {
                "tool_name": "searchCaliforniaRealEstateKnowledgeBase",
                "arguments": {"query": message, "top_k": 5},
            }
        )
        if kb_match_needs_web_fallback(message, matches):
            reply = "I’m checking the California real estate knowledge base and current web sources so I can give you a better grounded answer. This is informational, not legal advice."
        else:
            reply = build_grounded_ca_real_estate_answer(message, matches)
    elif "show my tasks" in normalized or "tasks for today" in normalized:
        actions.append({"tool_name": "listTasks", "arguments": {"due_today": "today" in normalized}})
        reply = "I pulled the task list so you can review what needs attention next."
    elif _is_download_attach_followup_request(message, context):
        actions.append(
            {
                "tool_name": "attachDownloadToEmail",
                "arguments": {
                    "download_id": context.get("active_download_id"),
                    "to_email": _extract_email(message),
                },
            }
        )
        reply = "I attached that managed file to an email draft for review."
    elif _is_download_tool_request(message):
        category = _download_category_from_message(message)
        if "attach" in normalized:
            active_download_id = None
            if not category and "latest" not in normalized and _has_active_download_context(context):
                active_download_id = context.get("active_download_id")
            actions.append(
                {
                    "tool_name": "attachDownloadToEmail",
                    "arguments": {
                        "download_id": active_download_id,
                        "category": category,
                        "to_email": _extract_email(message),
                    },
                }
            )
            if category:
                reply = f"I will only attach a matching {category}; if there is no matching {category}, I will leave a no matching file card instead."
            else:
                reply = "I found the managed file and attached it to an email draft for review."
        elif "what files did i generate" in normalized or "files did i generate" in normalized:
            created_since, created_before = _download_created_window(message)
            arguments: dict[str, Any] = {"category": category, "limit": 12}
            if created_since is not None:
                arguments["created_since"] = created_since.isoformat()
            if created_before is not None:
                arguments["created_before"] = created_before.isoformat()
            actions.append({"tool_name": "listDownloads", "arguments": arguments})
            reply = "I pulled the matching generated files from Downloads for that time window."
        elif "latest" in normalized or "yesterday" in normalized or "today" in normalized:
            actions.append(
                {
                    "tool_name": "getLatestDownload",
                    "arguments": {
                        "category": category,
                        "related_entity_type": context.get("entity_type"),
                        "related_entity_id": context.get("entity_id"),
                    },
                }
            )
            reply = "I pulled the latest matching file from the downloads shelf."
        elif "find" in normalized or "search" in normalized:
            actions.append(
                {
                    "tool_name": "searchDownloads",
                    "arguments": {
                        "query": category or message,
                        "category": category,
                    },
                }
            )
            reply = "I searched the downloads shelf for matching files."
        else:
            actions.append(
                {
                    "tool_name": "listDownloads",
                    "arguments": {"category": category, "limit": 12},
                }
            )
            reply = "I pulled the recent managed files from Downloads."
    elif "proposal" in normalized and ("open" in normalized or "compose" in normalized or "prepare" in normalized) and "send" not in normalized and "sheet" not in normalized and "spreadsheet" not in normalized and "excel" not in normalized:
        finance = _parse_finance_scenario(message)
        variant = _proposal_variant(message)
        actions.append(
            {
                "tool_name": "navigateToRoute",
                "arguments": {
                    "route": "/finance",
                    "label": "Proposal composer ready",
                    "workflow": {
                        "type": "proposal.compose",
                        "variant": variant,
                        "title": "Client financing proposal",
                        "client_name": context.get("client_name"),
                        "to_email": _extract_email(message),
                        **finance,
                        "fixed30_rate": finance["annual_rate_percent"],
                        "arm5_rate": max(finance["annual_rate_percent"] - 0.75, 0),
                        "arm7_rate": max(finance["annual_rate_percent"] - 0.55, 0),
                        "arm10_rate": max(finance["annual_rate_percent"] - 0.35, 0),
                    },
                },
            }
        )
        reply = "I opened the proposal composer with the current scenario staged for review."
    elif "proposal" in normalized and ("email" in normalized or "send" in normalized):
        finance = _parse_finance_scenario(message)
        variant = _proposal_variant(message)
        actions.append(
            {
                "tool_name": "sendProposalEmail",
                "arguments": {
                    **finance,
                    "client_name": context.get("client_name"),
                    "to_email": _extract_email(message) or "client@example.com",
                    "title": "Client financing proposal",
                    "variant": variant,
                },
            }
        )
        reply = "I prepared a proposal email and left it waiting for confirmation before sending."
    elif "proposal" in normalized and ("spreadsheet" in normalized or "excel" in normalized or "sheet" in normalized):
        finance = _parse_finance_scenario(message)
        variant = _proposal_variant(message)
        actions.append(
            {
                "tool_name": "createProposalSpreadsheet",
                "arguments": {
                    **finance,
                    "client_name": context.get("client_name"),
                    "to_email": _extract_email(message),
                    "title": "Client financing proposal",
                    "variant": variant,
                },
            }
        )
        reply = "I created the proposal sheet, staged it in a draft email, and attached the comparison file for review."
    elif (
        "test rates" in normalized
        or "test the rates" in normalized
        or "rate options" in normalized
        or "different loan options" in normalized
        or "mortgage scenario" in normalized
        or "mortgage scenarios" in normalized
        or "run mortgage" in normalized
        or "arm options" in normalized
        or "arm option" in normalized
        or ("compare" in normalized and ("30-year" in normalized or "30 year" in normalized or "15-year" in normalized or "15 year" in normalized or "arm" in normalized))
        or (("30-year fixed" in normalized or "30 year fixed" in normalized) and ("15-year fixed" in normalized or "15 year fixed" in normalized))
        or ("finance tab" in normalized and "rate" in normalized)
    ):
        finance = _parse_finance_scenario(message)
        base_rate = float(finance.get("annual_rate_percent") or 6.5)
        actions.append(
            {
                "tool_name": "calculateMortgageScenario",
                "arguments": {
                    **finance,
                    "comparison_scenarios": [
                        {"label": "30-Year Fixed", "annual_rate_percent": base_rate, "term_years": 30, "scenario_type": "fixed", "arm_note": "Stable payment."},
                        {"label": "15-Year Fixed", "annual_rate_percent": max(base_rate - 0.35, 0), "term_years": 15, "scenario_type": "fixed", "arm_note": "Faster payoff, higher monthly payment."},
                        {"label": "5/6 ARM", "annual_rate_percent": max(base_rate - 0.75, 0), "term_years": 30, "scenario_type": "arm", "arm_note": "Initial rate shown; payment may adjust after fixed period."},
                        {"label": "7/6 ARM", "annual_rate_percent": max(base_rate - 0.55, 0), "term_years": 30, "scenario_type": "arm", "arm_note": "Initial rate shown; payment may adjust after fixed period."},
                    ],
                },
            }
        )
        reply = "I ran a side-by-side mortgage comparison for 30-year fixed, 15-year fixed, and ARM options."
    elif "mortgage payment" in normalized or "monthly payment" in normalized or "mortgage breakdown" in normalized:
        actions.append({"tool_name": "calculateMortgageScenario", "arguments": _parse_finance_scenario(message)})
        reply = "I ran the mortgage scenario and posted the monthly payment breakdown."
    elif "affordability" in normalized or "dti" in normalized:
        income = _extract_number(r"(?:income|gross monthly income)\s*\$?([\d,.]+k?)", message) or 14500
        debts = _extract_number(r"(?:debt|debts|monthly debt payments)\s*\$?([\d,.]+k?)", message) or 0
        housing = _extract_number(r"(?:housing|payment)\s*\$?([\d,.]+k?)", message) or 0
        actions.append({"tool_name": "calculateAffordability", "arguments": {"gross_monthly_income": income, "monthly_debt_payments": debts, "proposed_housing_payment": housing}})
        reply = "I calculated the front-end and back-end DTI snapshot."
    elif "ltv" in normalized:
        property_value = _extract_number(r"(?:value|price|property value)\s*\$?([\d,.]+k?)", message) or 825000
        loan_amount = _extract_number(r"(?:loan|loan amount)\s*\$?([\d,.]+k?)", message) or 742500
        actions.append({"tool_name": "calculateLtv", "arguments": {"property_value": property_value, "loan_amount": loan_amount}})
        reply = "I calculated the leverage profile and LTV band."
    elif "closing costs" in normalized:
        loan_amount = _extract_number(r"(?:loan|loan amount|for)\s*\$?([\d,.]+k?)", message) or 742500
        actions.append({"tool_name": "estimateClosingCosts", "arguments": {"loan_amount": loan_amount, "low_percent": 2, "high_percent": 5}})
        reply = "I estimated the closing-cost range."
    elif ("send" in normalized or "text" in normalized or "sms" in normalized) and ("lead" in normalized or "contact" in normalized or context.get("entity_type") == "lead") and "email" not in normalized and "draft" not in normalized and "proposal" not in normalized:
        arguments = build_lead_message_action_arguments(message, context, channel="sms")
        actions.append(
            {
                "tool_name": "sendLeadMessage",
                "arguments": arguments,
            }
        )
        reply = "I prepared the text message and left it waiting for confirmation before sending."
    elif ("send" in normalized or "email" in normalized) and ("lead" in normalized or "contact" in normalized or context.get("entity_type") == "lead") and "draft" not in normalized and "proposal" not in normalized and "sms" not in normalized and "text" not in normalized:
        arguments = build_lead_message_action_arguments(message, context, channel="email")
        actions.append(
            {
                "tool_name": "sendLeadMessage",
                "arguments": arguments,
            }
        )
        reply = "I prepared the email and left it waiting for confirmation before sending."
    elif ("complete" in normalized or "finish" in normalized or "done with" in normalized or "mark" in normalized and "complete" in normalized) and ("task" in normalized or "follow-up" in normalized or "follow up" in normalized):
        lead_reference = None
        task_title = None
        if context.get("entity_type") == "lead" and context.get("entity_id"):
            lead_reference = "__context__"
        title_match = re.search(r"(?:complete|finish|done with|mark)\s+(?:the\s+)?(?:task\s+)?(?:to\s+|for\s+)?(.+?)(?:\s+task)?$", message, flags=re.IGNORECASE)
        if title_match:
            candidate = title_match.group(1).strip().rstrip(".")
            if candidate.lower() not in {"task", "the task", "it", "this"}:
                task_title = candidate
        actions.append(
            {
                "tool_name": "completeLeadTask",
                "arguments": {
                    "lead_reference": lead_reference,
                    "task_title": task_title,
                },
            }
        )
        reply = "I marked that task as complete."
    elif ("reschedule" in normalized or "move" in normalized or "push" in normalized or "postpone" in normalized) and ("event" in normalized or "showing" in normalized or "meeting" in normalized or "call" in normalized or "appointment" in normalized):
        lead_reference = None
        if context.get("entity_type") == "lead" and context.get("entity_id"):
            lead_reference = "__context__"
        else:
            lead_reference = _extract_person_or_lead_reference(message)
        title_match = re.search(r"(?:reschedule|move|push|postpone)\s+(?:the\s+)?(?:([^\s]+(?:\s+[^\s]+){0,3}?)\s+)?(?:to|until|for)\s+", message, flags=re.IGNORECASE)
        event_title = title_match.group(1).strip() if title_match and title_match.group(1) else "showing"
        starts_at = _parse_relative_date(message) or (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        actions.append(
            {
                "tool_name": "rescheduleLeadEvent",
                "arguments": {
                    "lead_reference": lead_reference,
                    "title": event_title,
                    "starts_at": starts_at.isoformat(),
                },
            }
        )
        reply = f"I moved the event to {starts_at.strftime('%A %B %d at %I:%M %p')}."
    elif (
        ("listing copy" in normalized or "mls description" in normalized or "zillow" in normalized or "redfin" in normalized)
        and ("draft" in normalized or "write" in normalized or "create" in normalized or "open" in normalized)
        and not is_lead_creation_request(message)
    ):
        actions.append(
            {
                "tool_name": "navigateToRoute",
                "arguments": {
                    "route": "/workspace",
                    "label": "Workspace draft ready",
                    "workflow": {
                        "type": "workspace.studio",
                        "listing_id": context.get("entity_id") if context.get("entity_type") == "listing" else None,
                    },
                },
            }
        )
        reply = "I opened the Zillow Creator and staged the current listing data so you can refine the draft in Workspace."
    elif _is_navigation_request(message):
        route = "/dashboard"
        if "lead" in normalized:
            route = "/leads"
        elif "task" in normalized:
            route = "/tasks"
        elif "calendar" in normalized:
            route = "/calendar"
        elif "mail" in normalized or "inbox" in normalized:
            route = "/mail"
        elif "pipeline" in normalized:
            route = "/pipeline"
        elif "download" in normalized:
            route = "/downloads"
        elif "finance" in normalized or "calculator" in normalized:
            route = "/finance"
        elif "setting" in normalized or "preference" in normalized:
            route = "/settings"
        actions.append({"tool_name": "navigateToRoute", "arguments": {"route": route}})
        reply = f"I'll take you to {route}."
    elif "create a task" in normalized or "reminder" in normalized:
        title = re.sub(r"^.*?(create a task to|reminder to|remind me to)\s*", "", message, flags=re.IGNORECASE).strip() or "Follow up task"
        due_date = _parse_relative_date(message)
        tool_name = "createReminder" if "reminder" in normalized or "remind" in normalized else "createTask"
        auto_mode = normalize_auto_mode(str(context.get("assistant_auto_mode")))
        actions.append(
            {
                "tool_name": tool_name,
                "arguments": {
                    "title": title.rstrip("."),
                    "due_date": due_date.isoformat() if due_date else None,
                    "notes": f"Requested from assistant: {message}",
                },
            }
        )
        reply = (
            "I prepared that item and left it ready for confirmation."
            if auto_mode == "manual"
            else "I created that internal follow-up and logged it for you."
        )
    elif "draft" in normalized and "email" in normalized:
        actions.append(
            {
                "tool_name": "draftEmail",
                "arguments": {
                    "subject": "Follow-up from RealEstateAgent AI",
                    "body": "Hi,\n\nI wanted to follow up and share the latest details. Let me know the best time to connect.\n",
                },
            }
        )
        reply = "I prepared an email draft you can refine or use as-is."
    elif ("add note" in normalized or "attach note" in normalized or "log note" in normalized) and ("lead" in normalized or context.get("entity_type") == "lead"):
        note = re.sub(r"^.*?(add note|attach note|log note)\s*", "", message, flags=re.IGNORECASE).strip() or "Lead note"
        actions.append(
            {
                "tool_name": "navigateToRoute",
                "arguments": {
                    "route": "/leads",
                    "label": "Lead note flow ready",
                    "workflow": {
                        "type": "lead.note",
                        "lead_id": context.get("entity_id") if context.get("entity_type") == "lead" else None,
                        "note": note.rstrip("."),
                        "interaction_type": "note",
                    },
                },
            }
        )
        reply = "I opened the lead note flow so you can capture it cleanly."
    elif (
        ("showing" in normalized and ("open" in normalized or "schedule" in normalized or "prep" in normalized))
        and ("calendar" in normalized or "showing" in normalized)
        and "reschedule" not in normalized
        and _parse_relative_date(message) is None
    ):
        starts_at = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        actions.append(
            {
                "tool_name": "navigateToRoute",
                "arguments": {
                    "route": "/calendar",
                    "label": "Showing scheduler ready",
                    "workflow": {
                        "type": "calendar.compose",
                        "title": "Showing",
                        "starts_at": starts_at.isoformat(),
                        "ends_at": (starts_at + timedelta(hours=1)).isoformat(),
                        "description": message,
                    },
                },
            }
        )
        reply = "I opened the showing scheduler with the event details prefilled."
    elif _is_calendar_create_request(message, context):
        title, lead_reference, starts_at, ends_at, location = _calendar_event_defaults(message, context)
        actions.append(
            {
                "tool_name": "createCalendarEvent",
                "arguments": {
                    "title": title,
                    "starts_at": starts_at.isoformat(),
                    "ends_at": ends_at.isoformat(),
                    "description": message,
                    "lead_reference": lead_reference,
                    "location": location,
                },
            }
        )
        reply = f"I prepared {title.lower()} for {_format_local_datetime(starts_at)}."
    elif "summarize" in normalized and ("contact" in normalized or "lead" in normalized):
        actions.append({"tool_name": "summarizeLead", "arguments": {"lead_id": context.get("entity_id") if context.get("entity_type") == "lead" else None}})
        reply = "I summarized the current contact context."
    elif "search" in normalized and ("contact" in normalized or "lead" in normalized):
        query = message.split("search", 1)[-1].strip() or "leads"
        actions.append({"tool_name": "searchCRMIntelligence", "arguments": {"query": query}})
        reply = "I'm running an intelligence search across your CRM records to find the best matches."
    elif "search" in normalized and ("property" in normalized or "listing" in normalized):
        query = message.split("search", 1)[-1].strip() or "listing"
        actions.append({"tool_name": "searchProperties", "arguments": {"query": query}})
        reply = "I searched the property inventory."
    elif "follow-up" in normalized or "follow up" in normalized:
        actions.append({"tool_name": "createLeadFollowup", "arguments": {"lead_id": context.get("entity_id") if context.get("entity_type") == "lead" else None}})
        reply = "I created a follow-up draft based on the current lead context."
    return {
        "reply": reply,
        "suggested_prompts": finance_prompts if context.get("route") == "/finance" else ["Show my tasks for today", "Draft an email to the listing agent", "Take me to my leads dashboard"],
        "actions": actions,
    }


def _llm_prompt(
    preference: AssistantPreference,
    context_summary: str | None,
    history: list[AssistantMessageResponse],
    message: str,
    tool_result_context: str | None = None,
    pending_actions: list[AssistantAction] | None = None,
    policy_overlay: str | None = None,
) -> tuple[str, str]:
    from datetime import datetime
    today_str = datetime.now().strftime("%A, %B %d, %Y")
    
    system_prompt = (
        f"You are {preference.assistant_name}, a premium real-estate operations copilot. "
        f"CRITICAL: Today's explicit date is {today_str}. Never answer with any other date or your training cutoff date. "
        f"Tone: {preference.tone_style}. "
        "You must respond as strict JSON with keys: reply, suggested_prompts, actions, and needs_continuation. "
        "Each action must contain tool_name and arguments. "
        "\n\nDOCUMENTS & PDFS:\n"
        "- You CAN read and analyze uploaded documents (PDFs, images) using available tools.\n"
        "- When a document is attached to a message or session, always use the `getDocumentContent` tool to retrieve its content before responding to questions about it.\n"
        "- If a user says 'this PDF', 'summarize this', or refers to an attachment, you MUST call `getDocumentContent` and then reason over the extracted text.\n"
        "- For type-aware document review, use `analyzeDocumentIntelligence` to detect the likely document type, extract deadlines and action items, and summarize the right fields for that type.\n"
        "- For document review questions like coverage, missing disclosures, or whether a concept is mentioned, use `compareDocumentToKnowledgeBase` after retrieving document text.\n"
        "\nDOWNLOADS & FILES:\n"
        "- Managed files live in the Downloads shelf and must be accessed through tools, never by inventing raw filesystem paths.\n"
        "- Use listDownloads, searchDownloads, getLatestDownload, and getDownloadMetadata when a user asks about generated files, reports, exports, spreadsheets, CSVs, or PDFs.\n"
        "- Use reviewManagedDownload when a user asks what is in a managed file, what matters in it, what you found in it, or how it compares to California requirements.\n"
        "- Use attachDownloadToEmail when the user asks to attach a generated file, report, spreadsheet, CSV, or PDF to an email draft.\n"
        "\nCURRENT PAGE REVIEW:\n"
        "- Use reviewCurrentPage when the user asks what is on this page, what matters here, what they are looking at, or what they should do on the current screen.\n"
        "- Prefer the captured page snapshot over guesses. Summarize the visible focus, notable findings, and next best actions.\n"
        "\nDEAL TIMELINE INTELLIGENCE:\n"
        "- Use `getDealTimeline` when the user asks what is happening with a lead or deal, what is coming up next, what is at risk, what may be missing, or what to do next.\n"
        "- Treat deal timeline guidance as operational support grounded in CRM, tasks, calendar, document, and pipeline signals.\n"
        "- For time-sensitive or contract-related conclusions, keep wording careful and remind the user to verify against the underlying documents.\n"
        "\nCALIFORNIA REAL ESTATE KNOWLEDGE BASE:\n"
        "- Use `searchCaliforniaRealEstateKnowledgeBase` for California real estate knowledge questions about agency, disclosures, escrow, title, contracts, financing basics, fair housing, licensing, trust funds, appraisal, inspections, taxes, and zoning.\n"
        "- Prefer grounded knowledge-base answers over free-answering from model memory when the question is within that scope.\n"
        "- When using the knowledge base, cite the matched topic/subtopic or question briefly and include 'This is informational, not legal advice.' for legal or regulatory topics.\n"
        "\n\nREACT ORCHESTRATION RULES:\n"
        "- You can chain multiple steps autonomously. After tools execute, results are fed back to you.\n"
        "- Set needs_continuation=true ONLY if you have run tools and the results require a MANDATORY follow-up action (e.g., you searched a lead and now need to create a task for them).\n"
        "- Set needs_continuation=false when the workflow is complete or you are awaiting human input.\n"
        "- Never set needs_continuation=true without also providing at least one action in the current reply.\n"
        "- Maximum 5 orchestration steps per conversation turn. Stop and report if you hit complexity.\n"
        "\nAvailable tools:\n"
        f"{tool_manifest()}\n"
        "GUIDELINES FOR OPERATIONAL ACTIONS:\n"
        "1. TASKS: Use createTask to add reminders. Use completeTask to mark tasks as finished by ID. Use updateTask for priority/due-date changes.\n"
        "2. CALENDAR & BOOKING: Use createCalendarEvent only for fixed, already-agreed times. For new scheduling requests, use propose appointment slots to provide 2-3 specific time options. If a lead confirms a proposed slot, use confirmAppointment with the selected_slot_index. ALWAYS specify ISO timestamps for slots.\n"
        "3. LISTINGS: Use createListing to add new property records to the workspace when provided with an address and price. If details are missing, ask for them.\n"
        "4. LEAD CONTEXT: If the user says 'this lead' or refers to the active contact, leave lead_reference empty or use the lead's name from context. The backend will resolve it.\n"
        "5. DATES: Interpret relative dates (tomorrow, Friday morning) based on TODAY's DATE. Use ISO format for all timestamps.\n"
        "6. CRM INTELLIGENCE SEARCH: Use searchCRMIntelligence for any natural language queries about leads, contacts, status, or business memory (e.g., 'Who had a dog?', 'Who is ready to buy soon?'). It returns ranked results with reasoning.\n"
        "6b. LEAD MEMORY NOTES: If the user explicitly asks you to remember something about a lead, store it in memory, add it to intelligence, or add a note for recall, use appendLeadNote. User-provided recall details are allowed when the user explicitly asks to store them; do not invent or infer personal traits on your own.\n"
        "7. NEGOTIATION: Be proactive. If a lead expresses interest in a showing or consultation, don't wait — propose two slots that might work.\n"
        "8. PENDING ACTIONS & CONFIRMATION: Critical! Many tools now require human confirmation. If an action is pending, it stays in a draft state until confirmed.\n"
        "   - To confirm: Use confirmPendingAction with the action_id.\n"
        "   - To edit: Use updatePendingAction with the action_id and any property updates.\n"
        "   - To cancel: Use cancelPendingAction with the action_id.\n"
        "   - Only resolve loose confirmation phrases like 'yes' or 'go ahead' when exactly one pending action is clearly in scope. If there is any ambiguity, ask the user which draft they mean.\n"
        "Do not invent unsupported tools. Prefer deterministic operational help. Keep suggested prompts short."
    )
    system_prompt = build_operator_system_prompt(
        assistant_name=preference.assistant_name,
        tone_style=preference.tone_style,
        today_str=today_str,
        tool_manifest_text=tool_manifest(),
    )
    if policy_overlay:
        system_prompt += f"\n\nACTIVE POLICY OVERLAY:\n{policy_overlay}"
    if pending_actions:
        pending_str = "\n".join([f"- PENDING_ACTION[{a.id}]: {a.tool_name} ({a.title}). Payload: {a.input_payload}" for a in pending_actions])
        system_prompt += f"\n\nCURRENTLY PENDING ACTIONS (Drafts waiting for user confirmation):\n{pending_str}\n"
    if context_summary:
        system_prompt += f"\nContext:\n{context_summary}"
    if tool_result_context:
        system_prompt += f"\n\n{tool_result_context}"
    formatted_history = []
    for item in history[-10:]:
        formatted_history.append(f"{item.role}: {item.content}")
        for action in item.actions:
            if action.status == "completed":
                formatted_history.append(f"TOOL_RESULT[{action.tool_name}]: {action.result_payload}")
            elif action.status == "failed":
                formatted_history.append(f"TOOL_ERROR[{action.tool_name}]: {action.error_message}")
    
    history_excerpt = "\n".join(formatted_history)
    user_prompt = f"Today's Date: {today_str}\n\nConversation:\n{history_excerpt}\n\nUser request:\n{message}\n\nReturn JSON only."
    return system_prompt, user_prompt


class _ReplyStreamExtractor:
    def __init__(self) -> None:
        self._buffer = ""
        self._started = False
        self._done = False
        self._escape = False
        self._unicode_remaining = 0

    def push(self, chunk: str) -> str:
        if self._done:
            return ""
        self._buffer += chunk
        output: list[str] = []
        if not self._started:
            match = re.search(r'"reply"\s*:\s*"', self._buffer)
            if not match:
                self._buffer = self._buffer[-64:]
                return ""
            self._started = True
            self._buffer = self._buffer[match.end() :]
        index = 0
        while index < len(self._buffer) and not self._done:
            char = self._buffer[index]
            if self._unicode_remaining:
                self._unicode_remaining -= 1
                output.append(char)
                index += 1
                if self._unicode_remaining == 0:
                    self._escape = False
                continue
            if self._escape:
                if char == "n":
                    output.append("\n")
                elif char == "r":
                    output.append("\r")
                elif char == "t":
                    output.append("\t")
                elif char == "u":
                    self._unicode_remaining = 4
                else:
                    output.append(char)
                    self._escape = False
                index += 1
                if self._unicode_remaining == 0:
                    self._escape = False
                continue
            if char == "\\":
                self._escape = True
                index += 1
                continue
            if char == '"':
                self._done = True
                index += 1
                break
            output.append(char)
            index += 1
        self._buffer = self._buffer[index:]
        return "".join(output)


def _prepare_message_context(
    db: Session,
    *,
    session: AssistantSession,
    request: AssistantMessageCreateRequest,
) -> tuple[AssistantPreference, str | None, dict[str, Any], AssistantMessage]:
    preference = _get_or_create_preferences(db, session.team_id, session.user_id)
    effective_context = _effective_request_context(session, request.context)
    context_summary, context_payload = _build_context_summary(
        db,
        effective_context,
        team_id=session.team_id,
        user_id=session.user_id,
    )
    context_payload = _merge_session_context(session, request.context, context_payload)
    
    ops_context = get_global_assistant_context(
        db,
        user_id=session.user_id,
        team_id=session.team_id,
        client_local_time=None
    )
    
    ops_summary = (
        f"OPERATIONAL BRAIN SYNCHRONIZATION:\n"
        f"- Local time: {ops_context.local_time_str}\n"
        f"- Overdue Tasks: {ops_context.total_tasks_overdue}\n"
        f"- Unread Messages: {ops_context.total_messages_unread}\n"
        f"- Hot Leads Waiting: {ops_context.total_leads_waiting}\n"
        f"- Calendar Events Today: {ops_context.events_today}\n"
    )
    if ops_context.urgent_tasks:
        ops_summary += "- URGENT TASKS: " + ", ".join([f"{t['title']}" for t in ops_context.urgent_tasks]) + "\n"
    if ops_context.attention_leads:
        ops_summary += "- ATTENTION LEADS: " + ", ".join([f"{l['name']} ({l['stage']})" for l in ops_context.attention_leads]) + "\n"
    
    context_summary = f"{ops_summary}\n\nUSER VIEW CONTEXT:\n{context_summary}" if context_summary else ops_summary
    
    context_payload["session_id"] = session.id
    context_payload["team_id"] = session.team_id
    context_payload["user_id"] = session.user_id
    context_payload["assistant_auto_mode"] = normalize_auto_mode(preference.assistant_auto_mode)
    if session.user_id is not None:
        actor = db.query(User).filter(User.id == session.user_id).first()
        if actor is not None:
            context_payload["user_email"] = actor.email
            context_payload["user_name"] = actor.full_name or actor.username
            context_payload["user_role"] = actor.role
    session_attachments = list_session_attachments(db, session.id)
    context_payload["session_attachments"] = [
        {
            "id": attachment.id,
            "document_id": attachment.document_id or attachment.id,
            "file_name": attachment.original_filename,
            "content_type": attachment.content_type,
            "kind": attachment.file_kind,
            "url": attachment.url,
        }
        for attachment in session_attachments
    ]
    session_attachment_summary = _attachment_context_summary(db, session.id)
    if session_attachment_summary:
        context_summary = f"{context_summary}\n{session_attachment_summary}" if context_summary else session_attachment_summary
    if request.attachment_ids:
        attachment_records = (
            db.query(AssistantAttachment)
            .filter(
                AssistantAttachment.session_id == session.id,
                AssistantAttachment.id.in_(request.attachment_ids),
            )
            .all()
        )
        if len(attachment_records) != len(set(request.attachment_ids)):
            raise HTTPException(status_code=400, detail="One or more attachments are missing from this session.")
        for attachment in attachment_records:
            if attachment.message_id is not None:
                raise HTTPException(status_code=400, detail="One or more attachments are already linked to another message.")
        attachment_meta = [
            {
                "id": attachment.id,
                "document_id": attachment.document_id or attachment.id,
                "file_name": attachment.original_filename,
                "content_type": attachment.content_type,
                "kind": attachment.file_kind,
                "url": attachment.url,
            }
            for attachment in attachment_records
        ]
        context_payload["attachments"] = attachment_meta
        context_payload["request_attachment_ids"] = list(request.attachment_ids)
        attachment_lines = ", ".join(item["file_name"] for item in attachment_meta)
        attachment_summary = f"Attachments provided: {attachment_lines}."
        context_summary = f"{context_summary}\n{attachment_summary}" if context_summary else attachment_summary
    else:
        context_payload["attachments"] = []
        context_payload["request_attachment_ids"] = []

    user_message = _create_message(
        db,
        session_id=session.id,
        role="user",
        content=request.content,
        metadata={
            "route": request.context.route if request.context else session.route,
            "attachment_ids": request.attachment_ids,
        },
    )
    if request.attachment_ids:
        link_attachments_to_message(
            db,
            session_id=session.id,
            message_id=user_message.id,
            attachment_ids=request.attachment_ids,
        )
    return preference, context_summary, context_payload, user_message


def _persist_assistant_plan(
    db: Session,
    *,
    session: AssistantSession,
    request: AssistantMessageCreateRequest,
    context_summary: str | None,
    context_payload: dict[str, Any],
    provider: str,
    model: str,
    plan: dict[str, Any],
    assistant_message: AssistantMessage | None = None,
) -> AssistantMessage:
    if assistant_message is None:
        initial_reply = _sanitize_document_claims(str(plan.get("reply") or ""))
        assistant_message = _create_message(
            db,
            session_id=session.id,
            role="assistant",
            content=initial_reply,
            provider=provider,
            model=model,
            suggested_prompts=[str(item) for item in plan.get("suggested_prompts", [])[:4]],
            metadata={"context_summary": context_summary},
        )
    else:
        new_reply = _sanitize_document_claims(str(plan.get("reply") or ""))
        if new_reply:
            if assistant_message.content and new_reply not in assistant_message.content:
                assistant_message.content = f"{assistant_message.content}\n\n{new_reply}"
            elif not assistant_message.content:
                assistant_message.content = new_reply
        
        if plan.get("suggested_prompts"):
            existing = list(assistant_message.suggested_prompts or [])
            for p in plan.get("suggested_prompts", [])[:4]:
                if str(p) not in existing:
                    existing.append(str(p))
            assistant_message.suggested_prompts = existing[:6]

    db.flush()

    session.route = request.context.route if request.context and request.context.route else session.route
    session.entity_context = dict(context_payload)
    if not session.title:
        session.title = request.content[:72]
    session.summary = context_summary

    db.commit()
    db.refresh(assistant_message)
    db.refresh(session)

    document_turn_state = _load_document_turn_state(assistant_message)
    raw_planned_actions = [item for item in plan.get("actions", [])[:6] if isinstance(item, dict)]
    informational_actions = [
        item for item in raw_planned_actions
        if str(item.get("tool_name") or "") in DOCUMENT_INFORMATIONAL_TOOLS
    ]
    followup_actions = [
        item for item in raw_planned_actions
        if _is_document_followup_action(
            str(item.get("tool_name") or ""),
            raw_input=item.get("arguments") if isinstance(item.get("arguments"), dict) else {},
            state=document_turn_state,
        )
    ]
    planned_actions = informational_actions + [
        item for item in raw_planned_actions
        if item not in informational_actions and item not in followup_actions
    ] + [
        item for item in followup_actions
        if item not in informational_actions
    ]
    executed_action_signatures: set[tuple[str, str]] = set()

    for item in planned_actions:
        tool_name = str(item.get("tool_name") or "")
        raw_input = item.get("arguments") if isinstance(item.get("arguments"), dict) else {}
        informational_tool = tool_name in DOCUMENT_INFORMATIONAL_TOOLS
        signature = (tool_name, json.dumps(raw_input, sort_keys=True, default=str))
        if signature in executed_action_signatures:
            continue
        executed_action_signatures.add(signature)

        result = execute_tool(db, tool_name, raw_input, context_payload, confirmed=False)
        if (
            result.tool_name == "createTask"
            and raw_input.get("source_document_id")
            and result.status == "failed"
        ):
            failure_title = str(raw_input.get("title") or "document follow-up")
            error_text = str(result.description or result.result_payload.get("error") or "Task creation failed.")
            document_turn_state.task_failures.append(f"{failure_title}: {error_text}")
        if result.tool_name == "getDocumentContent" and result.status == "completed":
            retrieved = set(str(item) for item in (context_payload.get("retrieved_document_ids") or []))
            doc_id = result.result_payload.get("document_id")
            if doc_id:
                retrieved.add(str(doc_id))
            context_payload["retrieved_document_ids"] = sorted(retrieved)
        _promote_context_from_tool_result(context_payload, result)
        session.entity_context = dict(context_payload)
        action_payload = result.result_payload
        if informational_tool and isinstance(action_payload, dict):
            action_payload = {**action_payload}
        action_row = _create_action_row(
            db,
            session_id=session.id,
            message_id=assistant_message.id,
            tool_name=tool_name,
            title=result.title,
            description=result.description,
            status=result.status,
            requires_confirmation=result.requires_confirmation,
            route=result.route,
            entity_type=result.entity_type,
            entity_id=result.entity_id,
            input_payload=raw_input,
            result_payload=action_payload,
            context_payload=context_payload,
            error_message=result.description if result.status == "failed" else None,
        )
        if informational_tool:
            _append_unique(document_turn_state.informational_action_ids, action_row.id)
            if isinstance(action_payload, dict):
                document_turn_state.document_origin_context.update(
                    {
                        key: value
                        for key, value in {
                            "document_id": action_payload.get("document_id") or raw_input.get("document_id"),
                            "filename": action_payload.get("filename") or document_turn_state.document_origin_context.get("filename"),
                            "tool_name": result.tool_name,
                        }.items()
                        if value is not None
                    }
                )
        elif _is_document_followup_action(
            result.tool_name,
            raw_input=raw_input,
            result_payload=action_payload if isinstance(action_payload, dict) else {},
            state=document_turn_state,
        ):
            _append_unique(document_turn_state.followup_action_ids, action_row.id)
            if isinstance(action_payload, dict) and action_payload.get("duplicate_prevented") is True:
                document_turn_state.dedupe_results.append(
                    {
                        "action_id": action_row.id,
                        "tool_name": result.tool_name,
                        "task_id": action_payload.get("task_id"),
                        "duplicate_prevented": True,
                    }
                )
        _store_document_turn_state(assistant_message, document_turn_state)
        db.flush()

    if document_turn_state.task_failures:
        failure_lines = "\n".join(f"- {item}" for item in document_turn_state.task_failures[:3])
        notice = (
            "Document follow-up task persistence did not complete cleanly. "
            "Do not treat those task creations as successful.\n"
            f"{failure_lines}"
        )
        if notice not in assistant_message.content:
            assistant_message.content = f"{assistant_message.content}\n\n{notice}".strip()

    db.commit()
    db.refresh(assistant_message)
    return assistant_message


def _finalize_assistant_turn(db: Session, session: AssistantSession, assistant_message: AssistantMessage, context_payload: dict[str, Any]):
    """Trigger intelligence syncs and other finalization tasks for a turn."""
    if context_payload.get("entity_type") == "lead" and context_payload.get("entity_id"):
        lead = get_lead_by_id(db, int(context_payload["entity_id"]), team_id=session.team_id)
        if lead:
            history_rows = (
                db.query(AssistantMessage)
                .filter(AssistantMessage.session_id == session.id)
                .order_by(AssistantMessage.created_at.asc())
                .all()
            )
            try:
                sync_lead_intelligence(db, lead=lead, messages=history_rows)
            except Exception as e:
                db.rollback()
                logger.error(f"Lead intelligence sync error: {e}")
            attachments = (
                db.query(AssistantAttachment)
                .filter(AssistantAttachment.session_id == session.id)
                .all()
            )
            if attachments:
                try:
                    sync_document_intelligence(db, lead=lead, attachments=attachments)
                except Exception as e:
                    db.rollback()
                    logger.error(f"Document intelligence sync error: {e}")
                    notice = (
                        "Background document sync failed, so document-derived tasks may not be fully saved. "
                        f"Reason: {e}"
                    )
                    if notice not in (assistant_message.content or ""):
                        assistant_message.content = f"{assistant_message.content}\n\n{notice}".strip()
                        db.commit()
    db.refresh(session)

def _should_use_deterministic_plan(db: Session, message: str, context_payload: dict[str, Any]) -> bool:
    return bool(
        is_crm_update_request(message)
        or _pending_action_intent(message) is not None
        or is_daily_ops_request(message)
        or is_lead_creation_request(message)
        or _is_page_review_request(message, context_payload)
        or _is_mail_inbox_search_request(message, context_payload)
        or _is_calendar_create_request(message, context_payload)
        or _is_calendar_lookup_request(message, context_payload)
        or _is_transaction_coordinator_request(message, context_payload)
        or _is_finance_tool_request(message)
        or _is_download_request(message, context_payload)
        or _is_navigation_request(message)
        or _is_ca_real_estate_kb_request(message)
        or _is_deal_timeline_request(message, context_payload)
        or _is_document_kb_comparison_request(message, context_payload)
        or _is_document_kb_comparison_without_document(message, context_payload)
        or _is_document_intelligence_request(message, context_payload)
        or _is_document_intelligence_without_document(message, context_payload)
        or _is_recent_leads_request(message)
        or _crm_status_lookup(db, message, context_payload)
        or _is_lead_portfolio_status_request(message, context_payload)
        or _is_crm_search_request(message, context_payload)
        or _crm_name_lookup_query(db, message, context_payload)
    )

def _plan_assistant_turn(db: Session, *, message: str, context_summary: str | None, context_payload: dict[str, Any], preference: AssistantPreference, history: list[AssistantMessageResponse], selected_provider: str | None, selected_model: str | None) -> tuple[str, str, dict[str, Any]]:
    kb_followup_plan = _kb_followup_plan_from_history(
        history,
        message=message,
        context=context_payload,
    )
    if kb_followup_plan is not None:
        return "fallback", "deterministic-fallback", kb_followup_plan
    if _should_use_deterministic_plan(db, message, context_payload):
        return "fallback", "deterministic-fallback", _deterministic_plan(db, message, context_payload)
    requested_provider = selected_provider.strip().lower() if isinstance(selected_provider, str) and selected_provider.strip() else None
    provider = _normalize_preferred_provider(selected_provider or preference.preferred_provider or configured_provider_name()) or configured_provider_name()
    normalized_request_provider = requested_provider is not None and requested_provider != provider
    requested_model = None if normalized_request_provider else selected_model
    model = _normalize_preferred_model(provider, requested_model or preference.preferred_model) or model_for_provider(provider)
    
    # Query pending actions for context
    pending_actions = _list_pending_confirmation_actions(db, history[0].session_id if history else "")[:3] if history else []
    
    runtime_policy = get_active_policy_runtime(db, context_payload.get("team_id"))
    system_prompt, user_prompt = _llm_prompt(
        preference,
        context_summary,
        history,
        message,
        pending_actions=pending_actions,
        policy_overlay=policy_prompt_overlay(runtime_policy),
    )
    plan = None
    used_provider = provider
    used_model = model
    if provider_is_configured(provider) and provider != "fallback":
        llm_result = generate_json_response(provider=provider, model=model, system_prompt=system_prompt, user_prompt=user_prompt)
        if llm_result:
            parsed = parse_json_payload(llm_result.content)
            if parsed:
                plan = parsed
                used_provider = llm_result.provider
                used_model = llm_result.model
    if plan is None and fallback_provider_name() != provider and provider_is_configured(fallback_provider_name()) and fallback_provider_name() != "fallback":
        fallback_provider = fallback_provider_name()
        fallback_model = model_for_provider(fallback_provider)
        llm_result = generate_json_response(provider=fallback_provider, model=fallback_model, system_prompt=system_prompt, user_prompt=user_prompt)
        if llm_result:
            parsed = parse_json_payload(llm_result.content)
            if parsed:
                plan = parsed
                used_provider = llm_result.provider
                used_model = llm_result.model
    if plan is None:
        plan = _deterministic_plan(db, message, context_payload)
        used_provider = "fallback"
        used_model = "deterministic-fallback"
    return used_provider, used_model, plan


def _generate_plan_via_provider(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
) -> tuple[str, str, dict[str, Any]] | None:
    llm_result = generate_json_response(
        provider=provider,
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )
    if not llm_result:
        return None
    parsed = parse_json_payload(llm_result.content)
    if not parsed:
        return None
    return llm_result.provider, llm_result.model, parsed


def post_session_message(
    db: Session,
    session_id: str,
    request: AssistantMessageCreateRequest,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> AssistantMessageResponse | None:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        return None
    if team_id is not None:
        require_billing_feature_for_team(db, team_id, "ai_assistant")
        track_usage_and_enforce_limit(db, team_id, METRIC_AI_MESSAGES)
    preference, context_summary, context_payload, user_message = _prepare_message_context(
        db,
        session=session,
        request=request,
    )

    pending_actions = _list_pending_confirmation_actions(db, session.id)
    active_run = get_active_run(db, session.id, user_id=session.user_id, team_id=session.team_id)
    ambiguous_approval_reply = _ambiguous_loose_approval_reply(
        request.content,
        pending_actions,
        has_active_run=active_run is not None,
    )
    if ambiguous_approval_reply is not None:
        assistant_message = _create_message(
            db,
            session_id=session.id,
            role="assistant",
            content=ambiguous_approval_reply,
            provider="deterministic-safety",
            model="deterministic-safety",
            suggested_prompts=["Confirm the email draft", "Cancel the task draft", "Show the pending approvals"],
            metadata={
                "context_summary": context_summary,
                "source_user_message_id": user_message.id,
                "approval_clarification": True,
            },
        )
        db.commit()
        _finalize_assistant_turn(db, session, assistant_message, context_payload)
        return _serialize_message(db, assistant_message)

    if active_run is None and _should_use_deterministic_plan(db, request.content, context_payload):
        plan = _deterministic_plan(db, request.content, context_payload)
        assistant_message = _persist_assistant_plan(
            db,
            session=session,
            request=request,
            context_summary=context_summary,
            context_payload=context_payload,
            provider="fallback",
            model="deterministic-fallback",
            plan=plan,
        )
        _finalize_assistant_turn(db, session, assistant_message, context_payload)
        return _serialize_message(db, assistant_message)

    runtime_routing = classify_agent_runtime_request(db, session, request.content, context_payload)
    if runtime_routing.ambiguity_reply is not None:
        assistant_message = _create_message(
            db,
            session_id=session.id,
            role="assistant",
            content=runtime_routing.ambiguity_reply,
            provider="deterministic-safety",
            model="deterministic-safety",
            suggested_prompts=["Continue this run", "Confirm that", "Start a new run"],
            metadata={
                "context_summary": context_summary,
                "source_user_message_id": user_message.id,
                "agent_runtime_clarification": True,
                "active_run_id": runtime_routing.active_run_id,
            },
        )
        db.commit()
        _finalize_assistant_turn(db, session, assistant_message, context_payload)
        return _serialize_message(db, assistant_message)

    if runtime_routing.should_use_runtime:
        outcome = execute_agent_runtime_turn(db, session, request.content, context_payload)
        session.route = request.context.route if request.context and request.context.route else session.route
        session.entity_context = context_payload
        if not session.title:
            session.title = request.content[:72]
        session.summary = context_summary
        assistant_message = _create_message(
            db,
            session_id=session.id,
            role="assistant",
            content=outcome.reply,
            provider="agent-runtime",
            model="agent-runtime",
            suggested_prompts=outcome.suggested_prompts,
            metadata={
                "context_summary": context_summary,
                "agent_run_id": outcome.run.id,
                "agent_runtime": True,
                "source_user_message_id": user_message.id,
            },
        )
        db.commit()
        attach_run_to_message(db, outcome.run.id, assistant_message.id)
        _finalize_assistant_turn(db, session, assistant_message, context_payload)
        return _serialize_message(db, assistant_message)

    assistant_message: AssistantMessage | None = None
    for i in range(5):
        history = list_session_messages(db, session.id, user_id=user_id, team_id=team_id)
        # Track which action IDs already exist before this turn
        old_action_ids = set()
        if assistant_message:
            old_actions = db.query(AssistantAction).filter(AssistantAction.message_id == assistant_message.id).all()
            old_action_ids = {a.id for a in old_actions}

        provider, model, plan = _plan_assistant_turn(
            db,
            message=request.content,
            context_summary=context_summary,
            context_payload=context_payload,
            preference=preference,
            history=history,
            selected_provider=request.selected_provider,
            selected_model=request.selected_model,
        )
        plan = _ensure_document_tool_action(plan, message=request.content, context=context_payload)
        assistant_message = _persist_assistant_plan(
            db,
            session=session,
            request=request,
            context_summary=context_summary,
            context_payload=context_payload,
            provider=provider,
            model=model,
            plan=plan,
            assistant_message=assistant_message,
        )
        
        # Check if we should continue autonomously (i.e. if we ran "auto" tools that returned data)
        # We look ONLY at the newly added actions
        serialized = _serialize_message(db, assistant_message)
        has_new_automatic_completion = any(
            action.id not in old_action_ids and action.status == "completed" and not action.requires_confirmation
            for action in serialized.actions
        )
        has_document_informational_completion = any(
            action.id not in old_action_ids
            and action.status == "completed"
            and action.tool_name in {"analyzeDocumentIntelligence", "compareDocumentToKnowledgeBase"}
            for action in serialized.actions
        )
        needs_continuation = bool(plan.get("needs_continuation", False))

        if has_document_informational_completion:
            break
        if not (needs_continuation and has_new_automatic_completion):
            break

    if assistant_message is None:
        return None

    _finalize_assistant_turn(db, session, assistant_message, context_payload)
    return _serialize_message(db, assistant_message)


async def stream_session_message(
    db: Session,
    session_id: str,
    request: AssistantMessageCreateRequest,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> AsyncIterator[dict[str, Any]]:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    if team_id is not None:
        require_billing_feature_for_team(db, team_id, "ai_assistant")
        track_usage_and_enforce_limit(db, team_id, METRIC_AI_MESSAGES)

    preference, context_summary, context_payload, user_message = _prepare_message_context(
        db,
        session=session,
        request=request,
    )

    pending_actions = _list_pending_confirmation_actions(db, session.id)
    active_run = get_active_run(db, session.id, user_id=session.user_id, team_id=session.team_id)
    ambiguous_approval_reply = _ambiguous_loose_approval_reply(
        request.content,
        pending_actions,
        has_active_run=active_run is not None,
    )
    if ambiguous_approval_reply is not None:
        yield {"event": "status", "payload": {"text": "Clarifying approval target..."}}
        assistant_message = _create_message(
            db,
            session_id=session.id,
            role="assistant",
            content=ambiguous_approval_reply,
            provider="deterministic-safety",
            model="deterministic-safety",
            suggested_prompts=["Confirm the email draft", "Cancel the task draft", "Show the pending approvals"],
            metadata={
                "context_summary": context_summary,
                "source_user_message_id": user_message.id,
                "approval_clarification": True,
            },
        )
        db.commit()
        _finalize_assistant_turn(db, session, assistant_message, context_payload)
        yield {"event": "complete", "payload": _serialize_message(db, assistant_message).model_dump()}
        return
    
    requested_provider = request.selected_provider.strip().lower() if isinstance(request.selected_provider, str) and request.selected_provider.strip() else None
    selected_provider = _normalize_preferred_provider(request.selected_provider or preference.preferred_provider or configured_provider_name()) or configured_provider_name()
    normalized_request_provider = requested_provider is not None and requested_provider != selected_provider
    selected_model = _normalize_preferred_model(
        selected_provider,
        None if normalized_request_provider else (request.selected_model or preference.preferred_model),
    ) or model_for_provider(selected_provider)
    stream_handle = stream_registry.begin(session.id)

    def stream_cancelled() -> bool:
        return stream_handle.cancelled

    try:
        yield {"event": "start", "payload": {"session_id": session_id}}

        if active_run is None and _should_use_deterministic_plan(db, request.content, context_payload):
            yield {"event": "status", "payload": {"text": "Routing to the right operator tool..."}}
            plan = _deterministic_plan(db, request.content, context_payload)
            assistant_message = _persist_assistant_plan(
                db,
                session=session,
                request=request,
                context_summary=context_summary,
                context_payload=context_payload,
                provider="fallback",
                model="deterministic-fallback",
                plan=plan,
            )
            _finalize_assistant_turn(db, session, assistant_message, context_payload)
            reply = assistant_message.content or ""
            if reply:
                for index in range(0, len(reply), 24):
                    if stream_cancelled():
                        return
                    yield {"event": "delta", "payload": {"content": reply[index:index + 24]}}
            yield {"event": "complete", "payload": _serialize_message(db, assistant_message).model_dump()}
            return

        runtime_routing = classify_agent_runtime_request(db, session, request.content, context_payload)
        if runtime_routing.ambiguity_reply is not None:
            yield {"event": "status", "payload": {"text": "Clarifying whether to continue the active run..."}}
            assistant_message = _create_message(
                db,
                session_id=session.id,
                role="assistant",
                content=runtime_routing.ambiguity_reply,
                provider="deterministic-safety",
                model="deterministic-safety",
                suggested_prompts=["Continue this run", "Confirm that", "Start a new run"],
                metadata={
                    "context_summary": context_summary,
                    "source_user_message_id": user_message.id,
                    "agent_runtime_clarification": True,
                    "active_run_id": runtime_routing.active_run_id,
                },
            )
            db.commit()
            _finalize_assistant_turn(db, session, assistant_message, context_payload)
            yield {"event": "complete", "payload": _serialize_message(db, assistant_message).model_dump()}
            return

        if runtime_routing.should_use_runtime:
            yield {"event": "status", "payload": {"text": "Planning agent run..."}}
            outcome = execute_agent_runtime_turn(db, session, request.content, context_payload)
            for snapshot in outcome.snapshots:
                yield {"event": "run_update", "payload": snapshot.model_dump()}
            reply = outcome.reply or "The agent run is ready."
            for index in range(0, len(reply), 24):
                yield {"event": "delta", "payload": {"content": reply[index:index + 24]}}
            session.route = request.context.route if request.context and request.context.route else session.route
            session.entity_context = context_payload
            if not session.title:
                session.title = request.content[:72]
            session.summary = context_summary
            assistant_message = _create_message(
                db,
                session_id=session.id,
                role="assistant",
                content=reply,
                provider="agent-runtime",
                model="agent-runtime",
                suggested_prompts=outcome.suggested_prompts,
                metadata={
                    "context_summary": context_summary,
                    "agent_run_id": outcome.run.id,
                    "agent_runtime": True,
                    "source_user_message_id": user_message.id,
                },
            )
            db.commit()
            attach_run_to_message(db, outcome.run.id, assistant_message.id)
            _finalize_assistant_turn(db, session, assistant_message, context_payload)
            yield {"event": "complete", "payload": _serialize_message(db, assistant_message).model_dump()}
            return

        assistant_message: AssistantMessage | None = None
        trace = OrchestrationTrace()

        for iteration in range(5):
            if stream_cancelled():
                return
            is_first_step = iteration == 0
            tool_result_ctx = build_tool_result_context(trace) if not is_first_step else None

            status_text = "Analyzing context..." if is_first_step else f"Step {iteration + 1}: Reasoning over results..."
            yield {"event": "status", "payload": {"text": status_text}}

            current_history = list_session_messages(db, session.id, user_id=user_id, team_id=team_id)
            old_action_ids: set[str] = set()
            if assistant_message:
                old_actions = db.query(AssistantAction).filter(AssistantAction.message_id == assistant_message.id).all()
                old_action_ids = {a.id for a in old_actions}

            logger.info(f"Iteration {iteration}: preparing context and prompts")
            system_prompt, user_prompt = _llm_prompt(
                preference,
                context_summary,
                current_history,
                request.content,
                tool_result_context=tool_result_ctx,
                policy_overlay=policy_prompt_overlay(get_active_policy_runtime(db, context_payload.get("team_id"))),
            )

            plan: dict[str, Any] | None = None
            used_provider = selected_provider
            used_model = selected_model
            raw_content = ""

            kb_followup_plan = _kb_followup_plan_from_history(
                current_history,
                message=request.content,
                context=context_payload,
            )
            if kb_followup_plan is not None:
                plan = kb_followup_plan
                used_provider = "fallback"
                used_model = "deterministic-fallback"
            elif is_first_step and _should_use_deterministic_plan(db, request.content, context_payload):
                plan = _deterministic_plan(db, request.content, context_payload)
                used_provider = "fallback"
                used_model = "deterministic-fallback"
                reply = str(plan.get("reply") or "I'm ready to help.")
                for index in range(0, len(reply), 24):
                    yield {"event": "delta", "payload": {"content": reply[index:index + 24]}}

            if plan is None and provider_is_configured(used_provider) and used_provider != "fallback":
                yield {"event": "status", "payload": {"text": "Ziza is thinking..."}}
                extractor = _ReplyStreamExtractor()
                try:
                    async for chunk in stream_json_response(
                        provider=used_provider,
                        model=used_model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        should_cancel=stream_cancelled,
                    ):
                        if stream_cancelled():
                            return
                        raw_content += chunk
                        reply_delta = extractor.push(chunk)
                        if reply_delta:
                            yield {"event": "delta", "payload": {"content": reply_delta}}
                    parsed = parse_json_payload(raw_content)
                    if parsed:
                        plan = parsed
                except AssistantStreamCancelled:
                    return
                except Exception:
                    logger.exception("assistant provider stream failed for provider=%s model=%s", used_provider, used_model)

                if plan is None:
                    provider_plan = _generate_plan_via_provider(
                        provider=used_provider,
                        model=used_model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                    )
                    if provider_plan:
                        used_provider, used_model, plan = provider_plan
                        reply = str(plan.get("reply") or "I'm ready to help.")
                        if not raw_content.strip():
                            for index in range(0, len(reply), 24):
                                yield {"event": "delta", "payload": {"content": reply[index:index + 24]}}

            if plan is None and fallback_provider_name() != used_provider and provider_is_configured(fallback_provider_name()):
                fallback_provider = fallback_provider_name()
                fallback_model = model_for_provider(fallback_provider)
                yield {"event": "status", "payload": {"text": f"Retrying with {fallback_provider}..."}}
                raw_content = ""
                extractor = _ReplyStreamExtractor()
                try:
                    async for chunk in stream_json_response(
                        provider=fallback_provider,
                        model=fallback_model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        should_cancel=stream_cancelled,
                    ):
                        if stream_cancelled():
                            return
                        raw_content += chunk
                        reply_delta = extractor.push(chunk)
                        if reply_delta:
                            yield {"event": "delta", "payload": {"content": reply_delta}}
                    parsed = parse_json_payload(raw_content)
                    if parsed:
                        used_provider = fallback_provider
                        used_model = fallback_model
                        plan = parsed
                except AssistantStreamCancelled:
                    return
                except Exception:
                    logger.exception("assistant fallback stream failed for provider=%s model=%s", fallback_provider, fallback_model)

                if plan is None:
                    fallback_plan = _generate_plan_via_provider(
                        provider=fallback_provider,
                        model=fallback_model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                    )
                    if fallback_plan:
                        used_provider, used_model, plan = fallback_plan
                        reply = str(plan.get("reply") or "I'm ready to help.")
                        if not raw_content.strip():
                            for index in range(0, len(reply), 24):
                                yield {"event": "delta", "payload": {"content": reply[index:index + 24]}}

            if plan is None:
                used_provider = "fallback"
                used_model = "deterministic-fallback"
                plan = _deterministic_plan(db, request.content, context_payload)
                reply = str(plan.get("reply") or "I'm ready to help.")
                for index in range(0, len(reply), 24):
                    yield {"event": "delta", "payload": {"content": reply[index:index + 24]}}

            plan = _ensure_document_tool_action(plan or {}, message=request.content, context=context_payload)

            num_actions = len(plan.get("actions", [])) if plan else 0
            if num_actions > 0:
                yield {"event": "status", "payload": {"text": f"Executing {num_actions} action{'s' if num_actions > 1 else ''}..."}}

            assistant_message = _persist_assistant_plan(
                db,
                session=session,
                request=request,
                context_summary=context_summary,
                context_payload=context_payload,
                provider=used_provider,
                model=used_model,
                plan=plan or {},
                assistant_message=assistant_message,
            )

            logger.info(
                f"Iteration {iteration}: turn complete, persisted assistant message {assistant_message.id if assistant_message else 'None'}"
            )

            serialized = _serialize_message(db, assistant_message)
            step_tool_results = [
                {
                    "tool_name": a.tool_name,
                    "title": a.title,
                    "status": a.status,
                    "description": a.description,
                    "result_payload": a.result_payload,
                }
                for a in serialized.actions
                if a.id not in old_action_ids
            ]

            orch_step = OrchestrationStep(
                step_index=iteration,
                provider=used_provider,
                model=used_model,
                plan=plan or {},
                tool_results=step_tool_results,
            )

            should_halt, halt_reason = should_halt_on_step(step_tool_results)
            if should_halt:
                orch_step.halted = True
                orch_step.halt_reason = halt_reason
                trace.add_step(orch_step)
                if halt_reason:
                    yield {"event": "status", "payload": {"text": f"⏸ {halt_reason}"}}
                break

            trace.add_step(orch_step)

            if num_actions > 0:
                yield {"event": "status", "payload": {"text": "Step complete."}}

            if not trace.should_continue():
                break

        if assistant_message:
            _finalize_assistant_turn(db, session, assistant_message, context_payload)
            yield {"event": "complete", "payload": _serialize_message(db, assistant_message).model_dump()}
    finally:
        stream_registry.finish(session.id, stream_handle.id)


def confirm_action(
    db: Session,
    session_id: str,
    action_id: str,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
    updates: dict[str, Any] | None = None,
) -> AssistantActionCardResponse | None:
    action = (
        db.query(AssistantAction)
        .filter(AssistantAction.id == action_id, AssistantAction.session_id == session_id)
        .first()
    )
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if action is None or session is None:
        return None
    
    # Apply manual updates from the frontend if provided
    original_input = dict(action.input_payload or {})
    raw_input = dict(original_input)
    if updates:
        raw_input.update(updates)
        action.input_payload = raw_input

    context_payload = _hydrate_session_execution_context(db, session)
    result = execute_tool(db, action.tool_name, raw_input, context_payload, confirmed=True)
    if not db.is_active:
        db.rollback()
        action = (
            db.query(AssistantAction)
            .filter(AssistantAction.id == action_id, AssistantAction.session_id == session_id)
            .first()
        )
        if action is None:
            return None
    action.title = result.title
    action.description = result.description
    action.status = result.status
    action.requires_confirmation = False
    action.route = result.route
    action.entity_type = result.entity_type
    action.entity_id = result.entity_id
    action.result_payload = result.result_payload
    action.error_message = None
    action.confirmed_at = datetime.now(timezone.utc)
    record_assistant_action_confirmation(
        db,
        action,
        context=context_payload,
        original_input=original_input,
        updates=updates,
    )
    if session.team_id is not None:
        reconcile_learning_state(db, team_id=session.team_id, user_id=session.user_id)
    db.commit()
    db.refresh(action)
    assistant_message = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.id == action.message_id, AssistantMessage.session_id == session.id)
        .first()
    )
    if assistant_message is not None:
        _finalize_assistant_turn(db, session, assistant_message, context_payload)
    return _serialize_action(action)


def update_action(
    db: Session,
    session_id: str,
    action_id: str,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
    updates: dict[str, Any] | None = None,
) -> AssistantActionCardResponse | None:
    action = (
        db.query(AssistantAction)
        .filter(AssistantAction.id == action_id, AssistantAction.session_id == session_id)
        .first()
    )
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if action is None or session is None or action.status != "pending_confirmation" or not action.requires_confirmation:
        return None

    applied_updates = dict(updates or {})
    if not applied_updates:
        return _serialize_action(action)

    next_input = dict(action.input_payload or {})
    next_input.update(applied_updates)
    action.input_payload = next_input

    next_result_payload = dict(action.result_payload or {})
    existing_preview = next_result_payload.get("preview")
    preview_payload = dict(existing_preview) if isinstance(existing_preview, dict) else {}
    preview_payload.update(applied_updates)
    next_result_payload["preview"] = preview_payload
    action.result_payload = next_result_payload

    db.commit()
    db.refresh(action)
    assistant_message = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.id == action.message_id, AssistantMessage.session_id == session.id)
        .first()
    )
    if assistant_message is not None:
        _finalize_assistant_turn(db, session, assistant_message, _hydrate_session_execution_context(db, session))
    return _serialize_action(action)


def cancel_action(
    db: Session,
    session_id: str,
    action_id: str,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> bool:
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if session is None:
        return False
    action = (
        db.query(AssistantAction)
        .filter(AssistantAction.id == action_id, AssistantAction.session_id == session_id)
        .first()
    )
    if action is None:
        return False

    message_id = action.message_id
    from app.models.agent_learning import ActionFeedbackEvent, AgentActionOutcome

    outcome_ids = [
        outcome_id
        for (outcome_id,) in db.query(AgentActionOutcome.id).filter(AgentActionOutcome.action_id == action.id).all()
    ]
    if outcome_ids:
        db.query(ActionFeedbackEvent).filter(ActionFeedbackEvent.outcome_id.in_(outcome_ids)).delete(synchronize_session=False)
    db.query(ActionFeedbackEvent).filter(ActionFeedbackEvent.action_id == action.id).delete(synchronize_session=False)
    db.query(AgentActionOutcome).filter(AgentActionOutcome.action_id == action.id).delete(synchronize_session=False)
    db.delete(action)
    db.commit()
    assistant_message = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.id == message_id, AssistantMessage.session_id == session.id)
        .first()
    )
    if assistant_message is not None:
        _finalize_assistant_turn(db, session, assistant_message, _hydrate_session_execution_context(db, session))
    return True


def generate_assistant_reply(
    *,
    db: Session,
    request: AssistantChatRequest,
    user_id: int | None = None,
    team_id: int | None = None,
) -> AssistantChatResponse:
    session = get_session(db, request.session_id, user_id=user_id, team_id=team_id) if request.session_id else None
    if session is None:
        session_response = create_session(
            db,
            AssistantSessionCreateRequest(route=request.context.route if request.context else None),
            user_id=user_id,
            team_id=team_id,
        )
        session = get_session(db, session_response.id, user_id=user_id, team_id=team_id)
    if session is None:
        return AssistantChatResponse(session_id=request.session_id or uuid4().hex, reply="Unable to initialize assistant session.", provider="fallback", model="deterministic-fallback")
    assistant_message = post_session_message(
        db,
        session.id,
        AssistantMessageCreateRequest(
            content=request.message,
            context=request.context,
            selected_provider=request.selected_provider,
            selected_model=request.selected_model,
            attachment_ids=request.attachment_ids,
        ),
        user_id=user_id,
        team_id=team_id,
    )
    if assistant_message is None:
        return AssistantChatResponse(session_id=session.id, reply="Assistant session is unavailable.", provider="fallback", model="deterministic-fallback")
    session = get_session(db, session.id, user_id=user_id, team_id=team_id)
    return AssistantChatResponse(
        session_id=session.id,
        reply=assistant_message.content,
        provider=assistant_message.provider or "fallback",
        model=assistant_message.model or "deterministic-fallback",
        context_summary=session.summary if session is not None else None,
        actions=assistant_message.actions,
        suggested_prompts=assistant_message.suggested_prompts,
        attachments=assistant_message.attachments,
        agent_run=assistant_message.agent_run,
    )


def confirm_appointment_slot_service(
    db: Session,
    session_id: str,
    action_id: str,
    slot_index: int,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> AssistantActionCardResponse | None:
    from app.services.assistant_tools import execute_tool
    
    action = (
        db.query(AssistantAction)
        .filter(AssistantAction.id == action_id, AssistantAction.session_id == session_id)
        .first()
    )
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if action is None or session is None:
        return None
    
    if action.tool_name != "proposeAppointmentSlots":
        return None
        
    context_payload = _hydrate_session_execution_context(db, session)
    
    # Extract original inputs
    orig_input = action.input_payload or {}
    lead_id = orig_input.get("lead_id")
    
    # Execute confirmation tool
    confirm_input = {
        "event_id": action.entity_id,
        "selected_slot_index": slot_index
    }
    
    result = execute_tool(db, "confirmAppointment", confirm_input, context_payload, confirmed=True)
    if not db.is_active:
        db.rollback()
        action = (
            db.query(AssistantAction)
            .filter(AssistantAction.id == action_id, AssistantAction.session_id == session_id)
            .first()
        )
        if action is None:
            return None
    
    # Update the original action to reflect confirmation
    action.title = result.title
    action.description = result.description
    action.status = result.status
    action.requires_confirmation = False
    action.route = result.route
    action.entity_type = result.entity_type
    action.entity_id = result.entity_id
    action.result_payload = result.result_payload
    action.error_message = None
    action.confirmed_at = datetime.now(timezone.utc)
    
    db.commit()
    db.refresh(action)
    return _serialize_action(action)


def prepare_action_from_priority_service(
    db: Session,
    session_id: str,
    priority_id: str,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> AssistantMessageResponse:
    from app.services.autopilot_service import compute_operational_priorities
    
    # 1. Find the priority
    recs = compute_operational_priorities(db, user_id=user_id)
    priority = next((r for r in recs if r.id == priority_id), None)
    if not priority or not priority.tool_name:
        raise HTTPException(status_code=404, detail="Priority item or tool mapping not found.")
        
    session = get_session(db, session_id, user_id=user_id, team_id=team_id)
    if not session:
         raise HTTPException(status_code=404, detail="Session not found.")

    preferences = _get_or_create_preferences(db, team_id=team_id, user_id=user_id)
    auto_mode = normalize_auto_mode(preferences.assistant_auto_mode)
    policy = get_action_policy(priority.tool_name, priority.tool_arguments or {})

    # 2. Create Assistant Message
    # Provide a nice conversational intro
    intro = (
        f"I added a review card for \"{priority.title}\" to chat. "
        "Nothing has been updated or sent yet. Review the card below and confirm only if it looks right."
    )
    
    assistant_message = _create_message(
        db,
        session_id=session.id,
        role="assistant",
        content=intro,
        metadata={"priority_id": priority_id}
    )
    
    # 3. Create Assistant Action (Pending)
    context_payload = _hydrate_session_execution_context(db, session)
    _create_action_row(
        db,
        session_id=session.id,
        message_id=assistant_message.id,
        tool_name=priority.tool_name,
        title=priority.title,
        description=priority.reason,
        status="pending_confirmation",
        requires_confirmation=True,
        route=priority.action_path,
        entity_type=priority.related_entity_type,
        entity_id=str(priority.related_entity_id) if priority.related_entity_id else None,
        input_payload=priority.tool_arguments or {},
        result_payload={
            "preview": priority.tool_arguments or {},
            "execution": {
                "risk": policy.risk,
                "auto_mode": auto_mode,
                "auto_executed": False,
                "label": execution_label(auto_mode=auto_mode, auto_executed=False, risk=policy.risk),
            },
            "source": "daily_intelligence_priority",
            "priority_id": priority.id,
        },
        context_payload=context_payload,
    )
    db.commit()
    db.refresh(assistant_message)
    
    return _serialize_message(db, assistant_message)


def prepare_bulk_actions_from_priorities_service(
    db: Session,
    session_id: str,
    priority_ids: list[str],
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> list[AssistantMessageResponse]:
    responses = []
    for pid in priority_ids:
        try:
            # We use a separate sub-transaction or just commit each for now
            responses.append(prepare_action_from_priority_service(db, session_id, pid, user_id=user_id, team_id=team_id))
        except Exception as e:
            logger.error(f"Failed to prepare priority {pid}: {e}")
            continue
    return responses
