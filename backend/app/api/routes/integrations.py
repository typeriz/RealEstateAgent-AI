from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import Session

from app.core.auth import require_current_user
from app.core.config import settings
from app.core.database import get_db
from app.schemas.integrations import (
    CalendarEventCreateRequest,
    CalendarEventCreateResponse,
    CalendarEventDeleteResponse,
    CalendarEventsResponse,
    MailAttachmentSaveResponse,
    MailAuthorizeResponse,
    MailDraftDeleteResponse,
    MailDraftListResponse,
    MailReplyDraftRequest,
    MailReplyDraftResponse,
    MailDraftRequest,
    MailDraftResponse,
    MailSignatureResponse,
    MailSignatureUpdateRequest,
    MailIntegrationSummaryResponse,
    MailMessagesResponse,
    MailProviderResponse,
    ProposalCreateRequest,
    ProposalCreateResponse,
    MailSendResponse,
    SmsIntegrationSummaryResponse,
    SmsInboundSyncRequest,
    SmsProviderResponse,
    SmsSendRequest,
    SmsSendResponse,
)
from app.services.finance_workspace import create_proposal_sheet, link_proposal_sheet_to_draft
from app.services.downloads import attach_download_to_draft
from app.services.downloads import create_managed_download
from app.services.mail_integrations import (
    build_authorize_url,
    create_calendar_event,
    delete_calendar_event,
    delete_email_draft,
    exchange_code_for_token,
    fetch_calendar_events,
    fetch_messages,
    generate_mail_reply_draft,
    get_active_connection,
    get_email_draft,
    get_proposal_sheet,
    list_provider_statuses,
    list_email_drafts,
    save_email_draft,
    save_mail_attachment_to_downloads,
    serialize_email_draft,
    send_email_draft,
    upsert_connection,
    verify_state,
)
from app.services.mail_signature import render_mail_signature_preview, upsert_mail_signature_settings, upload_mail_signature_logo, get_mail_signature_settings
from app.services.finance_workspace import _proposal_pdf_bytes, _proposal_payload_from_html
from app.services.billing import require_billing_feature
from app.services.sms_integrations import send_sms_message, sms_provider_status, sync_sms_status, sync_sms_timeline
from app.services.webhook_security import validate_shared_webhook_secret, validate_twilio_signature

router = APIRouter(prefix="/integrations", tags=["integrations"])

ProviderName = Literal["gmail", "outlook"]
MailFolderName = Literal["inbox", "sent"]


def _mail_redirect_target(provider: ProviderName, status: str, reason: str | None = None) -> str:
    target = f"{settings.frontend_base_url}/mail?provider={provider}&status={status}"
    if reason:
        target = f"{target}&reason={reason}"
    return target


@router.get("/mail", response_model=MailIntegrationSummaryResponse)
def get_mail_integrations(db: Session = Depends(get_db), current_user=Depends(require_current_user)) -> MailIntegrationSummaryResponse:
    providers = [MailProviderResponse(**item) for item in list_provider_statuses(db, user_id=current_user.id)]
    callback_ready = any(item.configured for item in providers)
    return MailIntegrationSummaryResponse(
        providers=providers,
        callback_ready=callback_ready,
        message="Set provider OAuth environment variables to enable Gmail and Outlook single sign-on.",
    )


@router.get("/mail/{provider}/authorize", response_model=MailAuthorizeResponse)
def authorize_mail_provider(provider: ProviderName, current_user=Depends(require_current_user)) -> MailAuthorizeResponse:
    authorize_url = build_authorize_url(provider, current_user.id)
    return MailAuthorizeResponse(provider=provider, authorize_url=authorize_url)


@router.get("/mail/{provider}/callback")
def mail_provider_callback(
    provider: ProviderName,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if error:
        return RedirectResponse(url=_mail_redirect_target(provider, "error", error), status_code=302)
    if not code or not state:
        return RedirectResponse(url=_mail_redirect_target(provider, "error", "missing_parameters"), status_code=302)

    state_payload = verify_state(state)
    if state_payload.get("provider") != provider:
        return RedirectResponse(url=_mail_redirect_target(provider, "error", "provider_mismatch"), status_code=302)

    user_id_str = state_payload.get("user_id")
    user_id = int(user_id_str) if user_id_str else None

    token_payload = exchange_code_for_token(provider, code)
    upsert_connection(db, provider, token_payload, user_id=user_id)
    target = state_payload.get("target") or f"{settings.frontend_base_url}/mail"
    separator = "&" if "?" in target else "?"
    return RedirectResponse(url=f"{target}{separator}provider={provider}&status=connected", status_code=302)


@router.get("/mail/messages", response_model=MailMessagesResponse)
def get_mail_messages(
    provider: ProviderName | None = Query(default=None),
    folder: MailFolderName = Query(default="inbox"),
    limit: int = Query(default=12, ge=1, le=25),
    q: str | None = Query(default=None, min_length=1),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    payload = fetch_messages(db, provider=provider, limit=limit, user_id=current_user.id, folder=folder, search_query=q)
    messages = [
        {
            "id": item.get("id"),
            "thread_id": item.get("thread_id"),
            "from_": item.get("from"),
            "subject": item.get("subject"),
            "preview": item.get("preview"),
            "body": item.get("body"),
            "html_body": item.get("html_body"),
            "received_at": item.get("received_at"),
            "web_link": item.get("web_link"),
            "attachments": item.get("attachments", []),
        }
        for item in payload["messages"]
    ]
    return MailMessagesResponse(provider=payload.get("provider"), account_email=payload.get("account_email"), messages=messages)


@router.post("/mail/messages/{message_id}/attachments/{attachment_id}/save", response_model=MailAttachmentSaveResponse)
def save_mail_message_attachment(
    message_id: str,
    attachment_id: str,
    provider: ProviderName | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    payload = save_mail_attachment_to_downloads(
        db,
        message_id=message_id,
        attachment_id=attachment_id,
        provider=provider,
        user_id=current_user.id,
        team_id=current_user.team_id,
    )
    return MailAttachmentSaveResponse(**payload)


@router.post("/mail/messages/{message_id}/reply-draft", response_model=MailReplyDraftResponse)
def create_mail_reply_draft(
    message_id: str,
    request: MailReplyDraftRequest,
    provider: ProviderName | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "smart_drafts")
    payload = generate_mail_reply_draft(
        db,
        message_id=message_id,
        thread_id=request.thread_id,
        instruction=request.instruction,
        existing_draft_body=request.existing_draft_body,
        include_app_context=request.include_app_context,
        provider=provider,
        user_id=current_user.id,
        team_id=current_user.team_id,
    )
    return MailReplyDraftResponse(**payload)


@router.get("/mail/drafts", response_model=MailDraftListResponse)
def get_mail_drafts(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    return MailDraftListResponse(drafts=[MailDraftResponse(**item) for item in list_email_drafts(db, limit=limit, user_id=current_user.id)])


@router.get("/mail/drafts/{draft_id}", response_model=MailDraftResponse)
def get_mail_draft(draft_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    draft = get_email_draft(db, draft_id, user_id=current_user.id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    return MailDraftResponse(**serialize_email_draft(draft))


@router.post("/mail/drafts", response_model=MailDraftResponse)
def upsert_mail_draft(request: MailDraftRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    payload = save_email_draft(
        db,
        draft_id=request.draft_id,
        user_id=current_user.id,
        team_id=current_user.team_id,
        to_email=request.to_email,
        subject=request.subject,
        body=request.body,
        tone=request.tone,
        related_entity_type=request.related_entity_type,
        related_entity_id=request.related_entity_id,
    )
    return MailDraftResponse(**payload)


@router.delete("/mail/drafts/{draft_id}", response_model=MailDraftDeleteResponse)
def remove_mail_draft(draft_id: str, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    payload = delete_email_draft(db, draft_id, user_id=current_user.id)
    return MailDraftDeleteResponse(**payload)


@router.post("/mail/drafts/{draft_id}/attachments", response_model=MailDraftResponse)
async def upload_mail_draft_attachment(
    draft_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    draft = get_email_draft(db, draft_id, user_id=current_user.id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    file_name = (file.filename or "attachment").strip() or "attachment"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Attachment file is empty")

    download = create_managed_download(
        db,
        filename=file_name,
        original_filename=file.filename,
        content=content,
        mime_type=file.content_type or "application/octet-stream",
        source_label="mail_upload",
        created_by="manual_upload",
        category=None,
        team_id=current_user.team_id,
        user_id=current_user.id,
        assistant_accessible=True,
    )
    linked_draft, _ = attach_download_to_draft(
        db,
        draft_id=draft_id,
        download_id=download.id,
        team_id=current_user.team_id,
        user_id=current_user.id,
    )
    return MailDraftResponse(**serialize_email_draft(linked_draft))


@router.post("/mail/drafts/{draft_id}/send", response_model=MailSendResponse)
def send_mail_draft(draft_id: str, provider: ProviderName | None = Query(default=None), db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    payload = send_email_draft(db, draft_id, provider=provider, user_id=current_user.id)
    return MailSendResponse(draft=MailDraftResponse(**payload["draft"]), provider=payload["provider"], account_email=payload.get("account_email"), external_id=payload.get("external_id"), web_link=payload.get("web_link"))


@router.get("/mail/signature", response_model=MailSignatureResponse)
def get_mail_signature(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    connection = get_active_connection(db, user_id=current_user.id)
    return MailSignatureResponse(
        **render_mail_signature_preview(
            db,
            get_mail_signature_settings(db, user_id=current_user.id),
            team_id=current_user.team_id,
            user_id=current_user.id,
            sender_email=(connection.account_email if connection else None) or current_user.email,
        )
    )


@router.put("/mail/signature", response_model=MailSignatureResponse)
def update_mail_signature(
    request: MailSignatureUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    settings_row = upsert_mail_signature_settings(
        db,
        user_id=current_user.id,
        team_id=current_user.team_id,
        sign_off=request.sign_off,
        name=request.name,
        title=request.title,
        mls_id=request.mls_id,
        phone=request.phone,
        brokerage_label=request.brokerage_label,
        clear_logo=request.clear_logo,
    )
    connection = get_active_connection(db, user_id=current_user.id)
    return MailSignatureResponse(
        **render_mail_signature_preview(
            db,
            settings_row,
            team_id=current_user.team_id,
            user_id=current_user.id,
            sender_email=(connection.account_email if connection else None) or current_user.email,
        )
    )


@router.post("/mail/signature/logo", response_model=MailSignatureResponse)
async def upload_mail_signature(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    content = await file.read()
    settings_row = upload_mail_signature_logo(
        db,
        user_id=current_user.id,
        team_id=current_user.team_id,
        filename=(file.filename or "signature-logo").strip() or "signature-logo",
        content=content,
        mime_type=file.content_type or "application/octet-stream",
    )
    connection = get_active_connection(db, user_id=current_user.id)
    return MailSignatureResponse(
        **render_mail_signature_preview(
            db,
            settings_row,
            team_id=current_user.team_id,
            user_id=current_user.id,
            sender_email=(connection.account_email if connection else None) or current_user.email,
        )
    )


@router.post("/mail/proposals", response_model=ProposalCreateResponse)
def create_mail_proposal(request: ProposalCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    proposal = create_proposal_sheet(
        db,
        title=request.title,
        client_name=request.client_name,
        recipient_email=request.to_email,
        variant=request.variant,  # type: ignore[arg-type]
        home_price=request.home_price,
        down_payment=request.down_payment,
        annual_rate_percent=request.annual_rate_percent,
        term_years=request.term_years,
        annual_taxes=request.annual_taxes,
        annual_insurance=request.annual_insurance,
        monthly_pmi=request.monthly_pmi,
        monthly_hoa=request.monthly_hoa,
        fixed30_rate=request.fixed30_rate,
        arm5_rate=request.arm5_rate,
        arm7_rate=request.arm7_rate,
        arm10_rate=request.arm10_rate,
        current_loan_balance=request.current_loan_balance,
        current_rate_percent=request.current_rate_percent,
        current_term_years=request.current_term_years,
        current_monthly_payment=request.current_monthly_payment,
        user_id=current_user.id,
        team_id=current_user.team_id,
    )
    draft_id: str | None = None
    if request.to_email:
        draft = save_email_draft(
            db,
            draft_id=None,
            user_id=current_user.id,
            team_id=current_user.team_id,
            to_email=request.to_email,
            subject=f"{request.title} proposal",
            body=(
                f"Hi {request.client_name or 'there'},\n\n"
                "I prepared a financing proposal for review. The attached deliverables include the branded workbook and PDF comparison summary.\n\n"
                "Let me know if you want a revised structure, a lower cash-to-close option, or a refinance comparison.\n"
            ),
            tone="professional and warm",
        )
        draft_id = draft["id"]
        link_proposal_sheet_to_draft(db, proposal.proposal_id, draft_id)
        if proposal.pdf_download_id:
            attach_download_to_draft(
                db,
                draft_id=draft_id,
                download_id=proposal.pdf_download_id,
                team_id=current_user.team_id,
                user_id=current_user.id,
            )
    return ProposalCreateResponse(
        proposal_id=proposal.proposal_id,
        file_name=proposal.file_name,
        variant=request.variant,
        summary=proposal.summary,
        draft_id=draft_id,
        download_url=f"/api/integrations/mail/proposals/{proposal.proposal_id}/download",
        pdf_download_url=f"/api/integrations/mail/proposals/{proposal.proposal_id}/download?format=pdf",
    )


@router.get("/mail/proposals/{proposal_id}/download")
def download_mail_proposal(
    proposal_id: str,
    format: Literal["workbook", "pdf"] = Query(default="workbook"),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    proposal = get_proposal_sheet(db, proposal_id, user_id=current_user.id)
    if proposal is None:
        raise HTTPException(status_code=404, detail="Proposal sheet not found")
    base_name = proposal.file_name.rsplit(".", 1)[0]
    if format == "pdf":
        payload = _proposal_payload_from_html(proposal.csv_content)
        if payload is None:
            raise HTTPException(status_code=500, detail="Unable to render proposal PDF")
        return Response(
            content=_proposal_pdf_bytes(payload),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{base_name}.pdf"'},
        )
    file_name = proposal.file_name if proposal.file_name.lower().endswith(".xls") else f"{base_name}.xls"
    return Response(
        content=proposal.csv_content,
        media_type="application/vnd.ms-excel",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.get("/calendar/events", response_model=CalendarEventsResponse)
def get_calendar_events(
    provider: ProviderName | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=25),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    payload = fetch_calendar_events(db, provider=provider, limit=limit, user_id=current_user.id, team_id=current_user.team_id)
    return CalendarEventsResponse(provider=payload.get("provider"), account_email=payload.get("account_email"), events=payload["events"])


@router.post("/calendar/events", response_model=CalendarEventCreateResponse)
def create_integration_calendar_event(request: CalendarEventCreateRequest, provider: ProviderName | None = Query(default=None), db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    starts_at = datetime.fromisoformat(request.starts_at.replace("Z", "+00:00"))
    ends_at = datetime.fromisoformat(request.ends_at.replace("Z", "+00:00")) if request.ends_at else None
    payload = create_calendar_event(
        db,
        title=request.title,
        starts_at=starts_at,
        ends_at=ends_at,
        description=request.description,
        location=request.location,
        provider=provider,
        user_id=current_user.id,
        team_id=current_user.team_id,
    )
    return CalendarEventCreateResponse(provider=payload["provider"], account_email=payload.get("account_email"), event=payload["event"])


@router.delete("/calendar/events/{event_id}", response_model=CalendarEventDeleteResponse)
def remove_calendar_event(
    event_id: str,
    provider: ProviderName | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    payload = delete_calendar_event(
        db,
        event_id,
        provider=provider,
        user_id=current_user.id,
        team_id=current_user.team_id,
    )
    return CalendarEventDeleteResponse(**payload)


@router.get("/sms", response_model=SmsIntegrationSummaryResponse)
def get_sms_integrations(current_user=Depends(require_current_user)):
    payload = sms_provider_status()
    return SmsIntegrationSummaryResponse(
        selected_provider=payload["selected_provider"],
        providers=[SmsProviderResponse(**item) for item in payload["providers"]],
        message=payload["message"],
    )


@router.post("/sms/send", response_model=SmsSendResponse)
def send_sms(request: SmsSendRequest, db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    if request.lead_id is not None:
        payload = sync_sms_timeline(
            db,
            lead_id=request.lead_id,
            direction="outbound",
            to_phone=request.to_phone,
            body=request.body,
            provider=request.provider,
            team_id=current_user.team_id,
        )
    else:
        payload = send_sms_message(to_phone=request.to_phone, body=request.body, provider=request.provider)
    return SmsSendResponse(**payload)


@router.post("/sms/inbound", response_model=SmsSendResponse)
async def sync_inbound_sms(
    request: Request,
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    db: Session = Depends(get_db),
):
    validate_shared_webhook_secret(x_webhook_secret, request=request)
    content_type = request.headers.get("content-type", "").lower()
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        payload = {
            "from_phone": form.get("From") or form.get("from_phone"),
            "to_phone": form.get("To") or form.get("to_phone"),
            "body": form.get("Body") or form.get("body"),
            "provider": "twilio" if form.get("MessageSid") else form.get("provider"),
            "external_id": form.get("MessageSid") or form.get("external_id"),
        }
    else:
        inbound = SmsInboundSyncRequest(**(await request.json()))
        payload = inbound.model_dump()
    response = sync_sms_timeline(
        db,
        lead_id=payload.get("lead_id"),
        direction="inbound",
        from_phone=payload.get("from_phone"),
        to_phone=payload.get("to_phone"),
        body=payload.get("body", ""),
        provider=payload.get("provider"),
        external_id=payload.get("external_id"),
    )
    return SmsSendResponse(**response)


@router.post("/sms/twilio/webhook", response_model=SmsSendResponse)
async def sync_twilio_webhook(
    request: Request,
    x_twilio_signature: str | None = Header(default=None, alias="X-Twilio-Signature"),
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    if x_webhook_secret:
        validate_shared_webhook_secret(x_webhook_secret, request=request)
    else:
        validate_twilio_signature(x_twilio_signature or request.headers.get("X-Twilio-Signature"), str(request.url), raw_body, request=request)

    form = await request.form()
    body = str(form.get("Body") or "")
    from_phone = str(form.get("From") or "")
    to_phone = str(form.get("To") or "")
    external_id = str(form.get("MessageSid") or "")
    status = str(form.get("MessageStatus") or form.get("SmsStatus") or "")
    error_message = str(form.get("ErrorMessage") or "") or None

    if body:
        response = sync_sms_timeline(
            db,
            direction="inbound",
            from_phone=from_phone,
            to_phone=to_phone,
            body=body,
            provider="twilio",
            external_id=external_id,
        )
    else:
        response = sync_sms_status(
            db,
            to_phone=to_phone,
            status=status or "received",
            provider="twilio",
            external_id=external_id,
            error_message=error_message,
        )
    return SmsSendResponse(**response)
