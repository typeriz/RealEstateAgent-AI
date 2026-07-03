from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.database import get_db
from app.models.assistant_message import AssistantMessage
from app.schemas.assistant import (
    AssistantLearningInsightsResponse,
    AgentRunDecisionRequest,
    AgentRunResponse,
    AssistantActionCardResponse,
    AssistantActionConfirmRequest,
    AssistantActionUpdateRequest,
    AssistantAttachmentResponse,
    AssistantAttachmentUploadResponse,
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantMessageCreateRequest,
    AssistantMessageResponse,
    AssistantSessionSummaryResponse,
    AssistantSessionCreateRequest,
    AssistantSessionUpdateRequest,
    AssistantSessionResponse,
    AssistantPreferenceResponse,
    AssistantPreferenceUpdateRequest,
    AssistantProviderModelsResponse,
    AssistantProviderStatusResponse,
    BulkPriorityPrepareRequest,
    ConfirmAppointmentSlotRequest,
)
from app.services.assistant import (
    cancel_streaming_session_message,
    cancel_action,
    get_learning_insights,
    confirm_action,
    create_session,
    delete_session,
    generate_assistant_reply,
    get_preferences,
    get_provider_status,
    get_session_response,
    list_sessions,
    list_session_messages,
    post_session_message,
    prepare_action_from_priority_service,
    prepare_bulk_actions_from_priorities_service,
    stream_session_message,
    update_action,
    update_session,
    update_preferences,
    reset_learning,
)
from app.services.assistant_agent_runtime import decide_agent_run, get_active_run_response, get_run_response
from app.services.assistant_attachments import create_attachment, get_session_attachment, list_session_attachments, resolve_attachment_file_path
from app.services.intelligence_brief import generate_daily_intelligence_brief
from app.schemas.assistant_intelligence import DailyIntelligenceBrief
from app.services.billing import require_billing_feature
from app.services.assistant_llm import list_models_for_provider


router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/chat", response_model=AssistantChatResponse)
def assistant_chat(request: AssistantChatRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return generate_assistant_reply(db=db, request=request, user_id=current_user.id, team_id=current_user.team_id)


@router.post("/sessions", response_model=AssistantSessionResponse)
def create_assistant_session(request: AssistantSessionCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return create_session(db, request, user_id=current_user.id, team_id=current_user.team_id)


@router.get("/daily-brief", response_model=DailyIntelligenceBrief)
def get_daily_intelligence_brief(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return generate_daily_intelligence_brief(db, user_id=current_user.id, team_id=current_user.team_id)


@router.get("/sessions", response_model=list[AssistantSessionSummaryResponse])
def get_assistant_sessions(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return list_sessions(db, user_id=current_user.id, team_id=current_user.team_id)


@router.get("/sessions/{session_id}", response_model=AssistantSessionResponse)
def get_assistant_session(session_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    session = get_session_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return session


@router.put("/sessions/{session_id}", response_model=AssistantSessionResponse)
def update_assistant_session(session_id: str, request: AssistantSessionUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    session = update_session(db, session_id, request, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return session


@router.delete("/sessions/{session_id}")
def delete_assistant_session(session_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    deleted = delete_session(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return {"ok": True}


@router.get("/sessions/{session_id}/messages", response_model=list[AssistantMessageResponse])
def get_assistant_session_messages(session_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    session = get_session_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return list_session_messages(db, session_id, user_id=current_user.id, team_id=current_user.team_id)


@router.post("/sessions/{session_id}/attachments", response_model=AssistantAttachmentUploadResponse)
async def upload_assistant_attachment(
    session_id: str,
    request: Request,
    file: UploadFile = File(...),
    message_id: str | None = Form(default=None),
    caption: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    session = get_session_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    if message_id is not None:
        message = (
            db.query(AssistantMessage)
            .filter(AssistantMessage.id == message_id, AssistantMessage.session_id == session_id)
            .first()
        )
        if message is None:
            raise HTTPException(status_code=404, detail="Assistant message not found for this session")
    try:
        attachment = await create_attachment(
            db,
            session_id=session_id,
            upload=file,
            public_base_url=str(request.base_url).rstrip("/"),
            message_id=message_id,
            caption=caption,
        )
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail={
                "code": "assistant_attachment_upload_failed",
                "message": "We couldn't upload this file for analysis. Please retry.",
            },
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail={
                "code": "assistant_attachment_upload_failed",
                "message": "We couldn't upload this file for analysis. Please retry.",
            },
        )
    return AssistantAttachmentUploadResponse(
        attachment={
            "id": attachment.id,
            "kind": attachment.file_kind,
            "source": "upload",
            "file_name": attachment.original_filename,
            "session_id": attachment.session_id,
            "message_id": attachment.message_id,
            "original_filename": attachment.original_filename,
            "stored_filename": attachment.stored_filename,
            "content_type": attachment.content_type,
            "size_bytes": attachment.size_bytes,
            "url": attachment.url,
            "caption": attachment.caption,
            "created_at": attachment.created_at.isoformat() if attachment.created_at else "",
        }
    )


@router.get("/sessions/{session_id}/attachments", response_model=list[AssistantAttachmentResponse])
def get_assistant_session_attachments(session_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    session = get_session_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return [
        AssistantAttachmentResponse(
            id=attachment.id,
            kind=attachment.file_kind,  # type: ignore[arg-type]
            source="upload",
            file_name=attachment.original_filename,
            session_id=attachment.session_id,
            message_id=attachment.message_id,
            original_filename=attachment.original_filename,
            stored_filename=attachment.stored_filename,
            content_type=attachment.content_type,
            size_bytes=attachment.size_bytes,
            url=attachment.url,
            caption=attachment.caption,
            created_at=attachment.created_at.isoformat() if attachment.created_at else "",
        )
        for attachment in list_session_attachments(db, session_id)
    ]


@router.get("/sessions/{session_id}/attachments/{attachment_id}/file")
def get_assistant_attachment_file(
    session_id: str,
    attachment_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    session = get_session_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    attachment = get_session_attachment(db, session_id=session_id, attachment_id=attachment_id)
    if attachment is None:
        raise HTTPException(status_code=404, detail="Assistant attachment not found")
    return FileResponse(
        resolve_attachment_file_path(attachment),
        media_type=attachment.content_type or "application/octet-stream",
        filename=attachment.original_filename or attachment.stored_filename,
        headers={"Cache-Control": "private, no-store"},
        content_disposition_type="inline",
    )


@router.post("/sessions/{session_id}/messages", response_model=AssistantMessageResponse)
def post_assistant_session_message(
    session_id: str,
    request: AssistantMessageCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    message = post_session_message(db, session_id, request, user_id=current_user.id, team_id=current_user.team_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return message


@router.post("/sessions/{session_id}/messages/stream")
async def stream_assistant_session_message(
    session_id: str,
    request: AssistantMessageCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")

    async def event_stream():
        try:
            async for event in stream_session_message(
                db,
                session_id,
                request,
                user_id=current_user.id,
                team_id=current_user.team_id,
            ):
                yield f"event: {event['event']}\ndata: {json.dumps(event['payload'])}\n\n"
        except Exception:
            latest_assistant = None
            try:
                history = list_session_messages(
                    db,
                    session_id,
                    user_id=current_user.id,
                    team_id=current_user.team_id,
                )
                for message in reversed(history):
                    if message.role == "assistant":
                        latest_assistant = message.model_dump()
                        break
            except Exception:
                latest_assistant = None

            if latest_assistant is None:
                latest_assistant = {
                    "id": f"stream-recovery-{session_id}",
                    "session_id": session_id,
                    "role": "assistant",
                    "content": "I hit a temporary stream error before I could finish the response. Please try again.",
                    "provider": "fallback",
                    "model": "deterministic-fallback",
                    "suggested_prompts": [
                        "Try that again",
                        "Show my tasks for today",
                        "Take me to my leads dashboard",
                    ],
                    "actions": [],
                    "attachments": [],
                    "agent_run": None,
                    "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                }

            yield f"event: status\ndata: {json.dumps({'text': 'Recovered from a temporary stream error.'})}\n\n"
            yield f"event: complete\ndata: {json.dumps(latest_assistant)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/sessions/{session_id}/messages/cancel")
def cancel_assistant_session_message_stream(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    cancelled = cancel_streaming_session_message(
        db,
        session_id,
        user_id=current_user.id,
        team_id=current_user.team_id,
    )
    return {"ok": True, "cancelled": cancelled}


@router.post("/sessions/{session_id}/actions/{action_id}/confirm", response_model=AssistantActionCardResponse)
def confirm_assistant_action(
    session_id: str,
    action_id: str,
    request: AssistantActionConfirmRequest = Body(default_factory=AssistantActionConfirmRequest),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    action = confirm_action(db, session_id, action_id, user_id=current_user.id, team_id=current_user.team_id, updates=request.updates)
    if action is None:
        raise HTTPException(status_code=404, detail="Assistant action not found")
    return action


@router.put("/sessions/{session_id}/actions/{action_id}", response_model=AssistantActionCardResponse)
def update_assistant_action(
    session_id: str,
    action_id: str,
    request: AssistantActionUpdateRequest = Body(default_factory=AssistantActionUpdateRequest),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    action = update_action(
        db,
        session_id,
        action_id,
        user_id=current_user.id,
        team_id=current_user.team_id,
        updates=request.updates,
    )
    if action is None:
        raise HTTPException(status_code=404, detail="Assistant action not found")
    return action


@router.delete("/sessions/{session_id}/actions/{action_id}")
def cancel_assistant_action(
    session_id: str,
    action_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    deleted = cancel_action(db, session_id, action_id, user_id=current_user.id, team_id=current_user.team_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Assistant action not found")
    return {"ok": True}


@router.post("/sessions/{session_id}/actions/{action_id}/confirm-slot", response_model=AssistantActionCardResponse)
def confirm_appointment_slot(
    session_id: str,
    action_id: str,
    request: ConfirmAppointmentSlotRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    from app.services.assistant import confirm_appointment_slot_service
    action = confirm_appointment_slot_service(
        db, 
        session_id, 
        action_id, 
        slot_index=request.slot_index,
        user_id=current_user.id, 
        team_id=current_user.team_id
    )
    if action is None:
        raise HTTPException(status_code=404, detail="Assistant action not found")
    return action


@router.get("/sessions/{session_id}/runs/active", response_model=AgentRunResponse | None)
def get_active_agent_run(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    return get_active_run_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)


@router.get("/sessions/{session_id}/runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(
    session_id: str,
    run_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    run = get_run_response(db, session_id, run_id, user_id=current_user.id, team_id=current_user.team_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found")
    return run


@router.post("/sessions/{session_id}/runs/{run_id}/decision", response_model=AgentRunResponse)
def decide_agent_run_route(
    session_id: str,
    run_id: str,
    request: AgentRunDecisionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    session = get_session_response(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    from app.services.assistant import get_session
    session_row = get_session(db, session_id, user_id=current_user.id, team_id=current_user.team_id)
    if session_row is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    outcome = decide_agent_run(db, session_row, run_id, request)
    return outcome.run



@router.post("/sessions/{session_id}/bulk-prepare-priorities", response_model=list[AssistantMessageResponse])
def prepare_bulk_priority_actions(
    session_id: str,
    request: BulkPriorityPrepareRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    return prepare_bulk_actions_from_priorities_service(
        db, session_id, request.priority_ids, user_id=current_user.id, team_id=current_user.team_id
    )


@router.post("/sessions/{session_id}/priorities/{priority_id}/prepare", response_model=AssistantMessageResponse)
def prepare_priority_action(
    session_id: str,
    priority_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    return prepare_action_from_priority_service(
        db, session_id, priority_id, user_id=current_user.id, team_id=current_user.team_id
    )





@router.get("/providers/status", response_model=AssistantProviderStatusResponse)
def get_assistant_provider_status(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return get_provider_status(db, current_user.team_id, current_user.id)


@router.get("/providers/models", response_model=AssistantProviderModelsResponse)
def get_assistant_provider_models(
    provider: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    selected_provider = (provider or "ollama").strip().lower() or "ollama"
    try:
        return AssistantProviderModelsResponse(provider=selected_provider, models=list_models_for_provider(selected_provider))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Unsupported assistant provider.") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Unable to load models for {selected_provider}.") from exc


@router.get("/preferences", response_model=AssistantPreferenceResponse)
def get_assistant_preferences(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return get_preferences(db, current_user.team_id, current_user.id)


@router.put("/preferences", response_model=AssistantPreferenceResponse)
def update_assistant_preferences(
    request: AssistantPreferenceUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "ai_assistant")
    return update_preferences(db, request, current_user.team_id, current_user.id)


@router.get("/learning/insights", response_model=AssistantLearningInsightsResponse)
def get_assistant_learning_insights(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return get_learning_insights(db, current_user.team_id, current_user.id)


@router.post("/learning/reset", response_model=AssistantLearningInsightsResponse)
def reset_assistant_learning(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "ai_assistant")
    return reset_learning(db, current_user.team_id, current_user.id)
