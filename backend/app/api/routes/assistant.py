from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.assistant_message import AssistantMessage
from app.schemas.assistant import (
    AssistantActionCardResponse,
    AssistantAttachmentResponse,
    AssistantAttachmentUploadResponse,
    AssistantChatRequest,
    AssistantChatResponse,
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
from app.services.assistant import (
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
    update_session,
    update_preferences,
)
from app.services.assistant_attachments import create_attachment, list_session_attachments


router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/chat", response_model=AssistantChatResponse)
def assistant_chat(request: AssistantChatRequest, db: Session = Depends(get_db)):
    return generate_assistant_reply(db=db, request=request)


@router.post("/sessions", response_model=AssistantSessionResponse)
def create_assistant_session(request: AssistantSessionCreateRequest, db: Session = Depends(get_db)):
    return create_session(db, request)


@router.get("/sessions", response_model=list[AssistantSessionSummaryResponse])
def get_assistant_sessions(db: Session = Depends(get_db)):
    return list_sessions(db)


@router.get("/sessions/{session_id}", response_model=AssistantSessionResponse)
def get_assistant_session(session_id: str, db: Session = Depends(get_db)):
    session = get_session_response(db, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return session


@router.put("/sessions/{session_id}", response_model=AssistantSessionResponse)
def update_assistant_session(session_id: str, request: AssistantSessionUpdateRequest, db: Session = Depends(get_db)):
    session = update_session(db, session_id, request)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return session


@router.delete("/sessions/{session_id}")
def delete_assistant_session(session_id: str, db: Session = Depends(get_db)):
    deleted = delete_session(db, session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return {"ok": True}


@router.get("/sessions/{session_id}/messages", response_model=list[AssistantMessageResponse])
def get_assistant_session_messages(session_id: str, db: Session = Depends(get_db)):
    session = get_session_response(db, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return list_session_messages(db, session_id)


@router.post("/sessions/{session_id}/attachments", response_model=AssistantAttachmentUploadResponse)
async def upload_assistant_attachment(
    session_id: str,
    request: Request,
    file: UploadFile = File(...),
    message_id: str | None = Form(default=None),
    caption: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    session = get_session_response(db, session_id)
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
    attachment = await create_attachment(
        db,
        session_id=session_id,
        upload=file,
        public_base_url=str(request.base_url).rstrip("/"),
        message_id=message_id,
        caption=caption,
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
def get_assistant_session_attachments(session_id: str, db: Session = Depends(get_db)):
    session = get_session_response(db, session_id)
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


@router.post("/sessions/{session_id}/messages", response_model=AssistantMessageResponse)
def post_assistant_session_message(session_id: str, request: AssistantMessageCreateRequest, db: Session = Depends(get_db)):
    message = post_session_message(db, session_id, request)
    if message is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")
    return message


@router.post("/sessions/{session_id}/messages/stream")
async def stream_assistant_session_message(session_id: str, request: AssistantMessageCreateRequest, db: Session = Depends(get_db)):
    message = post_session_message(db, session_id, request)
    if message is None:
        raise HTTPException(status_code=404, detail="Assistant session not found")

    async def event_stream():
        yield f"event: start\ndata: {json.dumps({'session_id': session_id})}\n\n"
        content = message.content or ""
        chunk_size = 24
        for index in range(0, len(content), chunk_size):
            yield f"event: delta\ndata: {json.dumps({'content': content[index:index + chunk_size]})}\n\n"
            await asyncio.sleep(0.02)
        yield f"event: complete\ndata: {json.dumps(message.model_dump())}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/sessions/{session_id}/actions/{action_id}/confirm", response_model=AssistantActionCardResponse)
def confirm_assistant_action(session_id: str, action_id: str, db: Session = Depends(get_db)):
    action = confirm_action(db, session_id, action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="Assistant action not found")
    return action


@router.get("/providers/status", response_model=AssistantProviderStatusResponse)
def get_assistant_provider_status(db: Session = Depends(get_db)):
    return get_provider_status(db)


@router.get("/preferences", response_model=AssistantPreferenceResponse)
def get_assistant_preferences(db: Session = Depends(get_db)):
    return get_preferences(db)


@router.put("/preferences", response_model=AssistantPreferenceResponse)
def update_assistant_preferences(request: AssistantPreferenceUpdateRequest, db: Session = Depends(get_db)):
    return update_preferences(db, request)
