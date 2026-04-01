from __future__ import annotations

import base64
from email.message import EmailMessage
import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from urllib.parse import quote, urlencode
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session, object_session

from app.core.config import settings
from app.db.lead_interactions_dao import create_lead_interaction, get_interactions_for_lead
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_email_draft import AssistantEmailDraft
from app.models.assistant_proposal_sheet import AssistantProposalSheet
from app.models.lead import Lead
from app.models.integration_connection import IntegrationConnection
from app.services.finance_workspace import get_proposal_sheet, list_proposal_sheets_for_draft, serialize_proposal_sheet
from app.services.downloads import attach_download_to_draft, build_email_attachment_payload, list_draft_downloads, serialize_managed_download
from app.services.lead_conversion import build_conversion_snapshot, persist_conversion_snapshot

ProviderName = Literal["gmail", "outlook"]
MailFolderName = Literal["inbox", "sent"]
RECIPIENT_EMAIL_PATTERN = re.compile(r"^[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+$", flags=re.IGNORECASE)

MAIL_PROVIDER_CONFIG: dict[ProviderName, dict[str, object]] = {
    "gmail": {
        "label": "Gmail",
        "authorize_base": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "userinfo_url": "https://openidconnect.googleapis.com/v1/userinfo",
        "scopes": [
            "openid",
            "email",
            "profile",
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/calendar.events",
        ],
    },
    "outlook": {
        "label": "Outlook",
        "authorize_base": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "userinfo_url": "https://graph.microsoft.com/v1.0/me",
        "scopes": [
            "openid",
            "email",
            "profile",
            "offline_access",
            "https://graph.microsoft.com/Mail.Read",
            "https://graph.microsoft.com/Mail.Send",
            "https://graph.microsoft.com/Calendars.Read",
            "https://graph.microsoft.com/Calendars.ReadWrite",
        ],
    },
}


def provider_credentials(provider: ProviderName) -> tuple[str | None, str | None, str | None]:
    if provider == "gmail":
        return settings.google_oauth_client_id, settings.google_oauth_client_secret, settings.google_oauth_redirect_uri
    return settings.microsoft_oauth_client_id, settings.microsoft_oauth_client_secret, settings.microsoft_oauth_redirect_uri


def normalize_recipient_email(value: str | None) -> str | None:
    normalized = (value or "").strip()
    return normalized or None


def recipient_email_is_valid(value: str | None) -> bool:
    normalized = normalize_recipient_email(value)
    return bool(normalized and RECIPIENT_EMAIL_PATTERN.fullmatch(normalized))


def provider_configured(provider: ProviderName) -> bool:
    client_id, _, redirect_uri = provider_credentials(provider)
    if client_id == "mock" or redirect_uri == "mock":
        return False
    return bool(client_id and redirect_uri)


def sign_state(payload: dict[str, str]) -> str:
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(settings.secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    token = base64.urlsafe_b64encode(payload_bytes).decode("utf-8")
    return f"{token}.{signature}"


def verify_state(token: str) -> dict[str, str]:
    try:
        payload_token, signature = token.split(".", 1)
        payload_bytes = base64.urlsafe_b64decode(payload_token.encode("utf-8"))
        expected = hmac.new(settings.secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid signature")
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid integration state") from exc
    if not isinstance(payload, dict) or "provider" not in payload or "target" not in payload:
        raise HTTPException(status_code=400, detail="Invalid integration state")
    return {str(key): str(value) for key, value in payload.items()}


def build_authorize_url(provider: ProviderName, user_id: int) -> str:
    config = MAIL_PROVIDER_CONFIG[provider]
    client_id, _, redirect_uri = provider_credentials(provider)
    if not provider_configured(provider) or not client_id or not redirect_uri:
        raise HTTPException(status_code=409, detail=f"{provider} OAuth is not configured")

    state = sign_state({"provider": provider, "user_id": str(user_id), "target": f"{settings.frontend_base_url}/mail"})

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(config["scopes"]),  # type: ignore[arg-type]
        "state": state,
    }
    if provider == "gmail":
        params["access_type"] = "offline"
        params["prompt"] = "consent"

    return f"{config['authorize_base']}?{urlencode(params)}"


def _serialize_expiry(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.now(timezone.utc) + timedelta(seconds=int(value))
    except Exception:
        return None


def exchange_code_for_token(provider: ProviderName, code: str) -> dict[str, Any]:
    config = MAIL_PROVIDER_CONFIG[provider]
    client_id, client_secret, redirect_uri = provider_credentials(provider)
    if not provider_configured(provider) or not client_id or not redirect_uri:
        raise HTTPException(status_code=409, detail=f"{provider} OAuth is not configured")

    payload = {
        "client_id": client_id,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if client_secret:
        payload["client_secret"] = client_secret
    if provider == "outlook":
        payload["scope"] = " ".join(config["scopes"])  # type: ignore[arg-type]

    response = httpx.post(str(config["token_url"]), data=payload, timeout=20.0)
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"{provider} token exchange failed")
    return response.json()


def refresh_access_token(db: Session, connection: IntegrationConnection) -> IntegrationConnection:
    if not connection.refresh_token:
        raise HTTPException(
            status_code=409,
            detail=f"{connection.provider.title()} needs to be reconnected. The saved session no longer has a refresh token.",
        )

    client_id, client_secret, redirect_uri = provider_credentials(connection.provider)  # type: ignore[arg-type]
    if not client_id or not redirect_uri:
        raise HTTPException(status_code=409, detail=f"{connection.provider.title()} OAuth is not configured on the backend.")

    config = MAIL_PROVIDER_CONFIG[connection.provider]  # type: ignore[index]
    payload = {
        "client_id": client_id,
        "refresh_token": connection.refresh_token,
        "grant_type": "refresh_token",
        "redirect_uri": redirect_uri,
    }
    if client_secret:
        payload["client_secret"] = client_secret
    if connection.provider == "outlook":
        payload["scope"] = " ".join(config["scopes"])  # type: ignore[arg-type]

    response = httpx.post(str(config["token_url"]), data=payload, timeout=20.0)
    if response.status_code >= 400:
        connection.is_active = False
        connection.updated_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=f"{connection.provider.title()} access expired and could not be refreshed. Reconnect the account to continue.",
        )

    token_payload = response.json()
    connection.access_token = token_payload.get("access_token") or connection.access_token
    connection.refresh_token = token_payload.get("refresh_token") or connection.refresh_token
    connection.token_type = token_payload.get("token_type") or connection.token_type
    connection.scopes = token_payload.get("scope") or connection.scopes
    connection.expires_at = _serialize_expiry(token_payload.get("expires_in")) or connection.expires_at
    connection.updated_at = datetime.now(timezone.utc)
    connection.is_active = True
    db.commit()
    db.refresh(connection)
    return connection


def _integration_error(provider: str, action: str, status_code: int) -> HTTPException:
    title = provider.title()
    if status_code == 401:
        return HTTPException(status_code=409, detail=f"{title} sign-in expired. Reconnect the account and try again.")
    if status_code == 403:
        return HTTPException(status_code=409, detail=f"{title} account is missing permission for {action}. Reconnect and approve the requested scopes.")
    return HTTPException(status_code=502, detail=f"{title} could not complete {action} right now.")


def _provider_request(
    db: Session,
    connection: IntegrationConnection,
    *,
    method: str,
    url: str,
    action: str,
    retry_on_refresh: bool = True,
    **kwargs: Any,
) -> httpx.Response:
    extra_headers = dict(kwargs.pop("headers", {}) or {})
    headers = {**_bearer_headers(connection), **extra_headers}
    response = httpx.request(method, url, headers=headers, timeout=20.0, **kwargs)
    if response.status_code == 401 and retry_on_refresh:
        refreshed = refresh_access_token(db, connection)
        return _provider_request(
            db,
            refreshed,
            method=method,
            url=url,
            action=action,
            retry_on_refresh=False,
            headers=extra_headers,
            **kwargs,
        )
    if response.status_code >= 400:
        raise _integration_error(connection.provider, action, response.status_code)
    return response


def _get_provider_identity(provider: ProviderName, access_token: str) -> dict[str, str | None]:
    config = MAIL_PROVIDER_CONFIG[provider]
    response = httpx.get(
        str(config["userinfo_url"]),
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=20.0,
    )
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"{provider.title()} profile lookup failed")
    payload = response.json()
    if provider == "gmail":
        return {
            "provider_account_id": payload.get("sub"),
            "account_email": payload.get("email"),
        }
    return {
        "provider_account_id": payload.get("id"),
        "account_email": payload.get("mail") or payload.get("userPrincipalName"),
    }


def upsert_connection(db: Session, provider: ProviderName, token_payload: dict[str, Any], user_id: int | None = None) -> IntegrationConnection:
    access_token = token_payload.get("access_token")
    if not access_token:
        raise HTTPException(status_code=502, detail=f"{provider} did not return an access token")
    identity = _get_provider_identity(provider, access_token)
    now = datetime.now(timezone.utc)

    query = db.query(IntegrationConnection).filter(IntegrationConnection.provider == provider, IntegrationConnection.is_active.is_(True))
    if user_id is not None:
        query = query.filter(IntegrationConnection.user_id == user_id)
        
    existing = query.order_by(IntegrationConnection.updated_at.desc(), IntegrationConnection.id.desc()).first()
    
    if existing is None:
        existing = IntegrationConnection(
            provider=provider,
            user_id=user_id,
            access_token=access_token,
            created_at=now,
            updated_at=now,
            is_active=True,
        )
        db.add(existing)

    existing.provider_account_id = identity.get("provider_account_id")
    existing.account_email = identity.get("account_email")
    existing.access_token = access_token
    existing.refresh_token = token_payload.get("refresh_token") or existing.refresh_token
    existing.token_type = token_payload.get("token_type")
    existing.scopes = token_payload.get("scope") or " ".join(MAIL_PROVIDER_CONFIG[provider]["scopes"])  # type: ignore[index]
    existing.expires_at = _serialize_expiry(token_payload.get("expires_in"))
    existing.updated_at = now
    existing.is_active = True
    db.commit()
    db.refresh(existing)
    return existing


def get_active_connection(db: Session, provider: ProviderName | None = None, *, user_id: int | None = None) -> IntegrationConnection | None:
    query = db.query(IntegrationConnection).filter(IntegrationConnection.is_active.is_(True))
    if provider:
        query = query.filter(IntegrationConnection.provider == provider)
    if user_id is not None:
        query = query.filter(IntegrationConnection.user_id == user_id)
    return query.order_by(IntegrationConnection.updated_at.desc(), IntegrationConnection.id.desc()).first()


def list_provider_statuses(db: Session, *, user_id: int | None = None) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for provider, config in MAIL_PROVIDER_CONFIG.items():
        connection = get_active_connection(db, provider, user_id=user_id)
        results.append(
            {
                "provider": provider,
                "label": config["label"],
                "connected": bool(connection),
                "configured": provider_configured(provider),
                "authorize_path": f"/integrations/mail/{provider}/authorize",
                "scopes": list(config["scopes"]),  # type: ignore[arg-type]
                "account_email": connection.account_email if connection else None,
                "connected_at": connection.updated_at.isoformat() if connection and connection.updated_at else None,
            }
        )
    return results


def _bearer_headers(connection: IntegrationConnection) -> dict[str, str]:
    return {"Authorization": f"Bearer {connection.access_token}"}


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _serialize_draft(draft: AssistantEmailDraft) -> dict[str, Any]:
    session = object_session(draft)
    return {
        "id": draft.id,
        "to_email": draft.to_email,
        "subject": draft.subject,
        "body": draft.body,
        "tone": draft.tone,
        "status": draft.status,
        "related_entity_type": draft.related_entity_type,
        "related_entity_id": draft.related_entity_id,
        "proposal_sheets": [serialize_proposal_sheet(item) for item in list_proposal_sheets_for_draft(session, draft.id)] if session else [],
        "download_attachments": [serialize_managed_download(item) for item in list_draft_downloads(session, draft.id)] if session else [],
        "created_at": _iso(draft.created_at),
        "updated_at": _iso(draft.updated_at),
    }


def serialize_email_draft(draft: AssistantEmailDraft) -> dict[str, Any]:
    return _serialize_draft(draft)


def list_email_drafts(db: Session, limit: int = 20, *, user_id: int | None = None, team_id: int | None = None) -> list[dict[str, Any]]:
    query = db.query(AssistantEmailDraft)
    if team_id is not None:
        query = query.filter(AssistantEmailDraft.team_id == team_id)
    elif user_id is not None:
        query = query.filter(AssistantEmailDraft.user_id == user_id)
    drafts = query.order_by(AssistantEmailDraft.updated_at.desc(), AssistantEmailDraft.created_at.desc()).limit(limit).all()
    return [_serialize_draft(draft) for draft in drafts]


def get_email_draft(db: Session, draft_id: str, *, user_id: int | None = None, team_id: int | None = None) -> AssistantEmailDraft | None:
    query = db.query(AssistantEmailDraft).filter(AssistantEmailDraft.id == draft_id)
    if team_id is not None:
        query = query.filter(AssistantEmailDraft.team_id == team_id)
    elif user_id is not None:
        query = query.filter(AssistantEmailDraft.user_id == user_id)
    return query.first()


def save_email_draft(
    db: Session,
    *,
    draft_id: str | None,
    user_id: int | None = None,
    team_id: int | None = None,
    to_email: str | None,
    subject: str,
    body: str,
    tone: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    normalized_recipient = normalize_recipient_email(to_email)
    draft = get_email_draft(db, draft_id, user_id=user_id) if draft_id else None
    if draft is None:
        draft = AssistantEmailDraft(
            id=uuid4().hex,
            user_id=user_id,
            team_id=team_id,
            to_email=normalized_recipient,
            subject=subject,
            body=body,
            tone=tone,
            status="draft",
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
        )
        db.add(draft)
    else:
        draft.to_email = normalized_recipient
        draft.subject = subject
        draft.body = body
        draft.tone = tone
        draft.related_entity_type = related_entity_type
        draft.related_entity_id = related_entity_id
        draft.status = "draft"
        draft.updated_at = now
    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft)


def delete_email_draft(
    db: Session,
    draft_id: str,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
) -> dict[str, Any]:
    draft = get_email_draft(db, draft_id, user_id=user_id, team_id=team_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    db.query(AssistantProposalSheet).filter(AssistantProposalSheet.draft_id == draft.id).update(
        {AssistantProposalSheet.draft_id: None},
        synchronize_session=False,
    )
    db.delete(draft)
    db.commit()
    return {"id": draft_id, "deleted": True}


def _build_mail_attachments(db: Session, draft_id: str) -> list[dict[str, str]]:
    attachments: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for proposal in list_proposal_sheets_for_draft(db, draft_id):
        content_type = "application/vnd.ms-excel" if proposal.file_name.lower().endswith(".xls") else "text/csv"
        key = (proposal.file_name, content_type)
        if key not in seen:
            seen.add(key)
            attachments.append(
                {
                    "file_name": proposal.file_name,
                    "content_type": content_type,
                    "content_bytes_b64": base64.b64encode((proposal.csv_content or "").encode("utf-8")).decode("utf-8"),
                }
            )
    for download in list_draft_downloads(db, draft_id):
        key = (download.filename, download.mime_type)
        if key in seen:
            continue
        seen.add(key)
        attachments.append(build_email_attachment_payload(download))
    return attachments


def _encode_gmail_message(to_email: str, subject: str, body: str, attachments: list[dict[str, str]] | None = None) -> str:
    message = EmailMessage()
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)
    for attachment in attachments or []:
        maintype, subtype = (attachment.get("content_type") or "text/csv").split("/", 1)
        message.add_attachment(
            base64.b64decode(attachment["content_bytes_b64"]),
            maintype=maintype,
            subtype=subtype,
            filename=attachment["file_name"],
        )
    return base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")


def send_email_draft(db: Session, draft_id: str, provider: ProviderName | None = None, *, user_id: int | None = None) -> dict[str, Any]:
    draft = get_email_draft(db, draft_id, user_id=user_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    recipient_email = normalize_recipient_email(draft.to_email)
    if not recipient_email:
        raise HTTPException(status_code=400, detail="Draft recipient is missing")
    if not recipient_email_is_valid(recipient_email):
        raise HTTPException(status_code=400, detail="Enter a valid email address before sending.")
    draft.to_email = recipient_email

    connection = get_active_connection(db, provider, user_id=user_id)
    if not connection:
        raise HTTPException(status_code=409, detail="No connected mail provider is available. Connect Gmail or Outlook first.")
    attachments = _build_mail_attachments(db, draft.id)

    external_id = None
    web_link = None
    if connection.provider == "gmail":
        response = _provider_request(
            db,
            connection,
            method="POST",
            url="https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            action="send email",
            headers={"Content-Type": "application/json"},
            json={"raw": _encode_gmail_message(recipient_email, draft.subject, draft.body, attachments)},
        )
        payload = response.json()
        external_id = payload.get("id")
        web_link = f"https://mail.google.com/mail/u/0/#sent/{external_id}" if external_id else None
    else:
        _provider_request(
            db,
            connection,
            method="POST",
            url="https://graph.microsoft.com/v1.0/me/sendMail",
            action="send email",
            headers={"Content-Type": "application/json"},
            json={
                "message": {
                    "subject": draft.subject,
                    "body": {"contentType": "Text", "content": draft.body},
                    "toRecipients": [{"emailAddress": {"address": recipient_email}}],
                    "attachments": [
                        {
                            "@odata.type": "#microsoft.graph.fileAttachment",
                            "name": attachment["file_name"],
                            "contentType": attachment["content_type"],
                            "contentBytes": attachment["content_bytes_b64"],
                        }
                        for attachment in attachments
                    ],
                },
                "saveToSentItems": True,
            },
        )

    draft.status = "sent"
    draft.updated_at = datetime.now(timezone.utc)
    if draft.related_entity_type == "lead" and draft.related_entity_id is not None:
        lead = db.query(Lead).filter(Lead.id == draft.related_entity_id).first()
        if lead is not None:
            create_lead_interaction(
                db,
                {
                    "lead_id": lead.id,
                    "interaction_type": "email",
                    "direction": "outbound",
                    "channel": "email",
                    "content": draft.body,
                    "interaction_metadata": {
                        "provider": connection.provider,
                        "subject": draft.subject,
                        "to_email": recipient_email,
                        "external_id": external_id,
                        "web_link": web_link,
                    },
                },
            )
            lead.last_contacted_at = datetime.now(timezone.utc)
            snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
            persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(draft)
    return {
        "draft": _serialize_draft(draft),
        "provider": connection.provider,
        "account_email": connection.account_email,
        "external_id": external_id,
        "web_link": web_link,
    }


def _serialize_calendar_event_row(event: AssistantCalendarEvent) -> dict[str, Any]:
    return {
        "id": event.id,
        "title": event.title,
        "starts_at": _iso(event.starts_at),
        "ends_at": _iso(event.ends_at),
        "location": event.location,
        "who": None,
        "web_link": event.route if event.route and event.route.startswith("http") else None,
    }


def _delete_provider_calendar_event(db: Session, connection: IntegrationConnection, external_event_id: str) -> None:
    encoded_id = quote(external_event_id, safe="")
    if connection.provider == "gmail":
        _provider_request(
            db,
            connection,
            method="DELETE",
            url=f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{encoded_id}",
            action="delete calendar event",
        )
        return
    _provider_request(
        db,
        connection,
        method="DELETE",
        url=f"https://graph.microsoft.com/v1.0/me/events/{encoded_id}",
        action="delete calendar event",
    )


def create_calendar_event(
    db: Session,
    *,
    title: str,
    starts_at: datetime,
    ends_at: datetime | None = None,
    description: str | None = None,
    location: str | None = None,
    provider: ProviderName | None = None,
    user_id: int | None = None,
    team_id: int | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> dict[str, Any]:
    connection = get_active_connection(db, provider, user_id=user_id)
    event_id = uuid4().hex
    external_event_id = None
    start_value = starts_at if starts_at.tzinfo else starts_at.replace(tzinfo=timezone.utc)
    end_value = ends_at if ends_at and ends_at.tzinfo else (ends_at.replace(tzinfo=timezone.utc) if ends_at else start_value + timedelta(hours=1))
    source = "assistant-local"
    web_link = None
    account_email = None

    if connection:
        account_email = connection.account_email
        if connection.provider == "gmail":
            response = _provider_request(
                db,
                connection,
                method="POST",
                url="https://www.googleapis.com/calendar/v3/calendars/primary/events",
                action="create calendar event",
                headers={"Content-Type": "application/json"},
                json={
                    "summary": title,
                    "description": description,
                    "location": location,
                    "start": {"dateTime": start_value.isoformat()},
                    "end": {"dateTime": end_value.isoformat()},
                },
            )
            payload = response.json()
            external_event_id = payload.get("id")
            web_link = payload.get("htmlLink")
            source = connection.provider
        else:
            response = _provider_request(
                db,
                connection,
                method="POST",
                url="https://graph.microsoft.com/v1.0/me/events",
                action="create calendar event",
                headers={"Content-Type": "application/json"},
                json={
                    "subject": title,
                    "body": {"contentType": "Text", "content": description or ""},
                    "start": {"dateTime": start_value.isoformat(), "timeZone": "UTC"},
                    "end": {"dateTime": end_value.isoformat(), "timeZone": "UTC"},
                    "location": {"displayName": location or ""},
                },
            )
            payload = response.json()
            external_event_id = payload.get("id")
            web_link = payload.get("webLink")
            source = connection.provider

    event = AssistantCalendarEvent(
        id=event_id,
        team_id=team_id,
        user_id=user_id,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        title=title,
        description=description,
        starts_at=start_value,
        ends_at=end_value,
        location=location,
        external_event_id=external_event_id,
        route=web_link or f"/calendar?event={event_id}",
        source=source,
    )
    db.add(event)
    if related_entity_type == "lead" and related_entity_id is not None:
        lead = db.query(Lead).filter(Lead.id == related_entity_id).first()
        if lead is not None:
            create_lead_interaction(
                db,
                {
                    "lead_id": lead.id,
                    "interaction_type": "note",
                    "direction": "internal",
                    "channel": "note",
                    "content": f"Calendar event scheduled: {title}",
                    "interaction_metadata": {
                        "event_id": event_id,
                        "starts_at": start_value.isoformat(),
                        "ends_at": end_value.isoformat(),
                        "location": location,
                        "provider": connection.provider if connection else "assistant-local",
                    },
                },
            )
            snapshot = build_conversion_snapshot(lead, get_interactions_for_lead(db, lead.id))
            persist_conversion_snapshot(lead, snapshot)
    db.commit()
    db.refresh(event)
    return {
        "provider": connection.provider if connection else "assistant-local",
        "account_email": account_email,
        "event": _serialize_calendar_event_row(event),
    }


def delete_calendar_event(
    db: Session,
    event_id: str,
    *,
    provider: ProviderName | None = None,
    user_id: int | None = None,
    team_id: int | None = None,
) -> dict[str, Any]:
    local_event_query = db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == event_id)
    if team_id is not None:
        local_event_query = local_event_query.filter(AssistantCalendarEvent.team_id == team_id)
    if user_id is not None:
        local_event_query = local_event_query.filter(AssistantCalendarEvent.user_id == user_id)

    local_event = local_event_query.first()
    if local_event is not None:
        active_provider = local_event.source if local_event.source in MAIL_PROVIDER_CONFIG else provider
        if active_provider and local_event.external_event_id:
            connection = get_active_connection(db, active_provider, user_id=user_id)
            if not connection:
                raise HTTPException(
                    status_code=409,
                    detail=f"Reconnect {active_provider.title()} to delete that calendar event.",
                )
            _delete_provider_calendar_event(db, connection, local_event.external_event_id)

        db.delete(local_event)
        db.commit()
        return {"id": event_id, "deleted": True, "provider": active_provider or "assistant-local"}

    connection = get_active_connection(db, provider, user_id=user_id)
    if not connection:
        raise HTTPException(status_code=404, detail="Calendar event not found")

    _delete_provider_calendar_event(db, connection, event_id)
    return {"id": event_id, "deleted": True, "provider": connection.provider}


def fetch_messages(
    db: Session,
    provider: ProviderName | None = None,
    limit: int = 12,
    *,
    user_id: int | None = None,
    folder: MailFolderName = "inbox",
    search_query: str | None = None,
) -> dict[str, Any]:
    connection = get_active_connection(db, provider, user_id=user_id)
    if not connection:
        mailbox_label = "sent mail" if folder == "sent" else "live inbox"
        return {"provider": provider, "messages": [], "warning": f"Connect Gmail or Outlook to load {mailbox_label}."}

    normalized_query = (search_query or "").strip()

    if connection.provider == "gmail":
        is_sent_folder = folder == "sent"
        params: dict[str, Any] = {"maxResults": limit, "labelIds": "SENT" if is_sent_folder else "INBOX"}
        if normalized_query:
            params["q"] = normalized_query
        list_response = _provider_request(
            db,
            connection,
            method="GET",
            url="https://gmail.googleapis.com/gmail/v1/users/me/messages",
            action="load sent mail" if is_sent_folder else "load inbox",
            params=params,
        )
        items: list[dict[str, Any]] = []
        for message in list_response.json().get("messages", [])[:limit]:
            detail = _provider_request(
                db,
                connection,
                method="GET",
                url=f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message['id']}",
                action="load sent message" if is_sent_folder else "load inbox message",
                params={"format": "metadata", "metadataHeaders": ["To", "Subject", "Date"] if is_sent_folder else ["From", "Subject", "Date"]},
                retry_on_refresh=False,
            )
            payload = detail.json()
            headers = {entry.get("name", "").lower(): entry.get("value", "") for entry in payload.get("payload", {}).get("headers", [])}
            snippet = payload.get("snippet", "")
            party_label = headers.get("to" if is_sent_folder else "from", "Unknown recipient" if is_sent_folder else "Unknown sender")
            items.append(
                {
                    "id": payload.get("id"),
                    "thread_id": payload.get("threadId"),
                    "from": party_label,
                    "subject": headers.get("subject", "No subject"),
                    "preview": snippet,
                    "received_at": headers.get("date"),
                    "web_link": f"https://mail.google.com/mail/u/0/#{'sent' if is_sent_folder else 'inbox'}/{payload.get('id')}",
                }
            )
        return {
            "provider": connection.provider,
            "account_email": connection.account_email,
            "messages": items,
            "search_query": normalized_query or None,
        }

    is_sent_folder = folder == "sent"
    params: dict[str, Any] = {
        "$top": limit,
        "$orderby": "sentDateTime DESC" if is_sent_folder else "receivedDateTime DESC",
        "$select": "id,subject,sentDateTime,bodyPreview,webLink,toRecipients" if is_sent_folder else "id,subject,receivedDateTime,bodyPreview,webLink,from",
    }
    headers: dict[str, str] | None = None
    if normalized_query:
        params["$search"] = f"\"{normalized_query}\""
        headers = {"ConsistencyLevel": "eventual"}

    response = _provider_request(
        db,
        connection,
        method="GET",
        url="https://graph.microsoft.com/v1.0/me/mailFolders/SentItems/messages" if is_sent_folder else "https://graph.microsoft.com/v1.0/me/messages",
        action="load sent mail" if is_sent_folder else "load inbox",
        params=params,
        headers=headers,
    )
    items = [
        {
            "id": message.get("id"),
            "thread_id": None,
            "from": (
                (
                    lambda email_address: (
                        f"{email_address.get('name')} <{email_address.get('address')}>"
                        if email_address.get("name") and email_address.get("address") and email_address.get("name") != email_address.get("address")
                        else email_address.get("address") or email_address.get("name") or "Unknown recipient"
                    )
                )(((message.get("toRecipients") or [{}])[0].get("emailAddress") or {}))
                if is_sent_folder
                else ((message.get("from") or {}).get("emailAddress") or {}).get("address", "Unknown sender")
            ),
            "subject": message.get("subject") or "No subject",
            "preview": message.get("bodyPreview") or "",
            "received_at": message.get("sentDateTime") if is_sent_folder else message.get("receivedDateTime"),
            "web_link": message.get("webLink"),
        }
        for message in response.json().get("value", [])
    ]
    return {
        "provider": connection.provider,
        "account_email": connection.account_email,
        "messages": items,
        "search_query": normalized_query or None,
    }


def fetch_calendar_events(
    db: Session,
    provider: ProviderName | None = None,
    limit: int = 10,
    *,
    user_id: int | None = None,
    team_id: int | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    search_query: str | None = None,
) -> dict[str, Any]:
    query = db.query(AssistantCalendarEvent)
    if team_id is not None:
        query = query.filter(AssistantCalendarEvent.team_id == team_id)
    if user_id is not None:
        query = query.filter(AssistantCalendarEvent.user_id == user_id)
    if start_at is not None:
        query = query.filter(AssistantCalendarEvent.starts_at >= start_at)
    if end_at is not None:
        query = query.filter(AssistantCalendarEvent.starts_at < end_at)
    local_events = query.order_by(AssistantCalendarEvent.starts_at.asc()).limit(limit).all()
    connection = get_active_connection(db, provider, user_id=user_id)
    normalized_query = (search_query or "").strip().lower()
    if not connection:
        local_items = [_serialize_calendar_event_row(item) for item in local_events]
        if normalized_query:
            local_items = [
                item for item in local_items
                if normalized_query in " ".join(
                    filter(None, [str(item.get("title") or ""), str(item.get("location") or ""), str(item.get("who") or "")])
                ).lower()
            ]
        return {
            "provider": "assistant-local",
            "events": local_items[:limit],
            "warning": "Connect Gmail or Outlook to see a live calendar alongside assistant-created events.",
        }

    now = start_at or datetime.now(timezone.utc)
    end = end_at or (now + timedelta(days=14))
    if connection.provider == "gmail":
        params: dict[str, Any] = {
            "timeMin": now.isoformat(),
            "timeMax": end.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": limit,
        }
        if normalized_query:
            params["q"] = search_query
        response = _provider_request(
            db,
            connection,
            method="GET",
            url="https://www.googleapis.com/calendar/v3/calendars/primary/events",
            action="load calendar",
            params=params,
        )
        items = [
            {
                "id": item.get("id"),
                "title": item.get("summary") or "Untitled event",
                "starts_at": (item.get("start") or {}).get("dateTime") or (item.get("start") or {}).get("date"),
                "ends_at": (item.get("end") or {}).get("dateTime") or (item.get("end") or {}).get("date"),
                "location": item.get("location"),
                "who": ", ".join(
                    filter(
                        None,
                        [
                            attendee.get("displayName") or attendee.get("email")
                            for attendee in (item.get("attendees") or [])
                            if isinstance(attendee, dict)
                        ],
                    )
                )
                or ((item.get("organizer") or {}).get("displayName") or (item.get("organizer") or {}).get("email")),
                "web_link": item.get("htmlLink"),
            }
            for item in response.json().get("items", [])
        ]
        merged = items + [_serialize_calendar_event_row(item) for item in local_events]
        merged.sort(key=lambda item: str(item.get("starts_at") or ""))
        return {"provider": connection.provider, "account_email": connection.account_email, "events": merged[:limit]}

    response = _provider_request(
        db,
        connection,
        method="GET",
        url="https://graph.microsoft.com/v1.0/me/calendarView",
        action="load calendar",
        headers={"Prefer": 'outlook.timezone="Pacific Standard Time"'},
        params={
            "startDateTime": now.isoformat(),
            "endDateTime": end.isoformat(),
            "$top": limit,
            "$orderby": "start/dateTime",
            "$select": "id,subject,start,end,location,webLink,organizer,attendees",
        },
    )
    items = [
        {
            "id": item.get("id"),
            "title": item.get("subject") or "Untitled event",
            "starts_at": ((item.get("start") or {}).get("dateTime")),
            "ends_at": ((item.get("end") or {}).get("dateTime")),
            "location": ((item.get("location") or {}).get("displayName")),
            "who": ", ".join(
                filter(
                    None,
                    [
                        ((attendee.get("emailAddress") or {}).get("name") or (attendee.get("emailAddress") or {}).get("address"))
                        for attendee in (item.get("attendees") or [])
                        if isinstance(attendee, dict)
                    ],
                )
            )
            or (((item.get("organizer") or {}).get("emailAddress") or {}).get("name") or ((item.get("organizer") or {}).get("emailAddress") or {}).get("address")),
            "web_link": item.get("webLink"),
        }
        for item in response.json().get("value", [])
    ]
    if normalized_query:
        items = [
            item for item in items
            if normalized_query in " ".join(
                filter(None, [str(item.get("title") or ""), str(item.get("location") or ""), str(item.get("who") or "")])
            ).lower()
        ]
    merged = items + [_serialize_calendar_event_row(item) for item in local_events]
    merged.sort(key=lambda item: str(item.get("starts_at") or ""))
    return {"provider": connection.provider, "account_email": connection.account_email, "events": merged[:limit]}
