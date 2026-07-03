from __future__ import annotations

import base64
from email.message import EmailMessage
import hashlib
import hmac
import html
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
from app.core.crypto import decrypt_secret, encrypt_secret
from app.db.lead_interactions_dao import create_lead_interaction, get_interactions_for_lead
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_email_draft import AssistantEmailDraft
from app.models.assistant_proposal_sheet import AssistantProposalSheet
from app.models.managed_download import ManagedDownload
from app.models.lead import Lead
from app.models.integration_connection import IntegrationConnection
from app.services.assistant_llm import (
    configured_provider_name,
    fallback_provider_name,
    generate_json_response,
    model_for_provider,
    parse_json_payload,
    provider_is_configured,
)
from app.services.finance_workspace import get_proposal_sheet, list_proposal_sheets_for_draft, serialize_proposal_sheet
from app.services.downloads import attach_download_to_draft, build_email_attachment_payload, create_managed_download, list_draft_downloads, serialize_managed_download
from app.services.mail_signature import build_signature_context, render_composed_mail_body
from app.services.lead_conversion import build_conversion_snapshot, persist_conversion_snapshot

ProviderName = Literal["gmail", "outlook"]
MailFolderName = Literal["inbox", "sent"]
RECIPIENT_EMAIL_PATTERN = re.compile(r"^[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+$", flags=re.IGNORECASE)
EMAIL_ADDRESS_FINDER = re.compile(r"[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+", flags=re.IGNORECASE)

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


def _connection_token(connection: IntegrationConnection, stored_value: str | None) -> str | None:
    try:
        return decrypt_secret(stored_value)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"{connection.provider.title()} needs to be reconnected. The saved session could not be decrypted.",
        ) from exc


def _connection_access_token(connection: IntegrationConnection) -> str:
    access_token = _connection_token(connection, connection.access_token)
    if not access_token:
        raise HTTPException(status_code=409, detail=f"{connection.provider.title()} needs to be reconnected.")
    return access_token


def _connection_refresh_token(connection: IntegrationConnection) -> str | None:
    return _connection_token(connection, connection.refresh_token)


def refresh_access_token(db: Session, connection: IntegrationConnection) -> IntegrationConnection:
    refresh_token = _connection_refresh_token(connection)
    if not refresh_token:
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
        "refresh_token": refresh_token,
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
    connection.access_token = encrypt_secret(token_payload.get("access_token")) or connection.access_token
    connection.refresh_token = encrypt_secret(token_payload.get("refresh_token")) or connection.refresh_token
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


def _decode_gmail_body_data(value: str | None) -> bytes:
    if not value:
        return b""
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}".encode("utf-8"))


def _strip_html_to_text(value: str | None) -> str:
    if not value:
        return ""
    text = html.unescape(value)
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n\n", text)
    text = re.sub(r"(?i)</div\s*>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _join_message_parts(parts: list[str]) -> str:
    return "\n\n".join(part for part in parts if part.strip()).strip()


def _extract_gmail_message_content(payload: dict[str, Any] | None) -> tuple[str, str]:
    if not payload:
        return "", ""

    plain_parts: list[str] = []
    html_parts: list[str] = []

    def _walk(part: dict[str, Any] | None) -> None:
        if not part:
            return
        mime_type = str(part.get("mimeType") or "").lower()
        body = part.get("body") or {}
        data = body.get("data")
        decoded = _decode_gmail_body_data(data).decode("utf-8", errors="ignore").strip() if data else ""
        if decoded:
            if mime_type == "text/plain":
                plain_parts.append(decoded)
            elif mime_type == "text/html":
                html_parts.append(decoded)
        for child in part.get("parts") or []:
            _walk(child)

    _walk(payload)
    plain_text = _join_message_parts(plain_parts)
    html_body = _join_message_parts(html_parts)
    if not plain_text and html_body:
        plain_text = _strip_html_to_text(html_body)
    return plain_text, html_body


def _extract_gmail_message_body(payload: dict[str, Any] | None) -> str:
    return _extract_gmail_message_content(payload)[0]


def _extract_outlook_message_content(payload: dict[str, Any]) -> tuple[str, str]:
    body_payload = payload.get("body") or {}
    content = str(body_payload.get("content") or "").strip()
    content_type = str(body_payload.get("contentType") or "").strip().lower()
    html_body = content if content and (content_type == "html" or bool(re.search(r"<[a-z][\s\S]*?>", content, re.IGNORECASE))) else ""
    plain_text = _strip_html_to_text(content) if content else ""
    return plain_text or str(payload.get("bodyPreview") or ""), html_body


def _mail_attachment_tags(
    *,
    provider: ProviderName,
    message_id: str,
    attachment_id: str,
    thread_id: str | None = None,
) -> list[str]:
    tags = [
        "mail_attachment",
        f"provider:{provider}",
        f"mail_message:{message_id}",
        f"mail_attachment_id:{attachment_id}",
    ]
    if thread_id:
        tags.append(f"mail_thread:{thread_id}")
    return tags


def _stable_gmail_attachment_id(
    *,
    part_id: str | None,
    filename: str,
    mime_type: str | None,
    size: int | None,
) -> str:
    candidate = (part_id or "").strip()
    if candidate:
        return f"gmail-part:{candidate}"
    fingerprint = "|".join(
        [
            filename.strip().lower(),
            (mime_type or "application/octet-stream").strip().lower(),
            str(int(size or 0)),
        ]
    )
    return f"gmail-file:{hashlib.sha256(fingerprint.encode('utf-8')).hexdigest()[:24]}"


def _find_existing_saved_mail_attachment(
    db: Session,
    *,
    filename: str,
    provider: ProviderName,
    message_id: str,
    attachment_id: str,
    team_id: int | None,
    user_id: int | None,
) -> ManagedDownload | None:
    if db is None:
        return None
    query = db.query(ManagedDownload).filter(
        ManagedDownload.source_label == "mail_attachment",
        ManagedDownload.filename == filename,
    )
    if team_id is not None:
        query = query.filter(ManagedDownload.team_id == team_id)
    elif user_id is not None:
        query = query.filter(ManagedDownload.user_id == user_id)
    candidates = query.order_by(ManagedDownload.created_at.desc()).limit(20).all()
    expected_tags = {
        f"provider:{provider}",
        f"mail_message:{message_id}",
        f"mail_attachment_id:{attachment_id}",
    }
    for candidate in candidates:
        tag_set = set(candidate.tags or [])
        if expected_tags.issubset(tag_set):
            return candidate
    return None


def _build_saved_attachment_lookup(
    db: Session,
    *,
    attachments: list[dict[str, Any]],
    team_id: int | None,
    user_id: int | None,
    provider: ProviderName,
    message_id: str,
) -> dict[str, dict[str, str]]:
    saved_lookup: dict[str, dict[str, str]] = {}
    for attachment in attachments:
        attachment_id = str(attachment.get("id") or "").strip()
        filename = str(attachment.get("filename") or "").strip()
        if not attachment_id or not filename:
            continue
        existing = _find_existing_saved_mail_attachment(
            db,
            filename=filename,
            provider=provider,
            message_id=message_id,
            attachment_id=attachment_id,
            team_id=team_id,
            user_id=user_id,
        )
        if existing is not None:
            saved_lookup[attachment_id] = {
                "saved_download_id": existing.id,
                "saved_download_app_url": f"/downloads?download={existing.id}&preview=1",
            }
    return saved_lookup


def _collect_gmail_attachments(
    payload: dict[str, Any] | None,
    *,
    provider: ProviderName,
    message_id: str,
    team_id: int | None,
    user_id: int | None,
    db: Session,
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []

    def _walk(parts: list[dict[str, Any]] | None):
        for part in parts or []:
            filename = (part.get("filename") or "").strip()
            body = part.get("body") or {}
            provider_attachment_id = body.get("attachmentId")
            stable_attachment_id = _stable_gmail_attachment_id(
                part_id=str(part.get("partId") or "") or None,
                filename=filename,
                mime_type=part.get("mimeType"),
                size=int(body.get("size") or 0),
            )
            headers = {str(item.get("name") or "").lower(): str(item.get("value") or "") for item in part.get("headers") or []}
            disposition = headers.get("content-disposition", "").lower()
            is_inline = "inline" in disposition or bool(headers.get("content-id"))
            if filename and provider_attachment_id:
                collected.append(
                    {
                        "id": stable_attachment_id,
                        "provider_attachment_id": str(provider_attachment_id),
                        "filename": filename,
                        "mime_type": part.get("mimeType") or "application/octet-stream",
                        "size": int(body.get("size") or 0),
                        "is_inline": is_inline,
                    }
                )
            nested_parts = part.get("parts")
            if isinstance(nested_parts, list) and nested_parts:
                _walk(nested_parts)

    _walk((payload or {}).get("parts"))
    saved_lookup = _build_saved_attachment_lookup(
        db,
        attachments=collected,
        team_id=team_id,
        user_id=user_id,
        provider=provider,
        message_id=message_id,
    )
    for item in collected:
        item.update(saved_lookup.get(item["id"], {}))
    return collected


def _fetch_outlook_attachment_metadata(
    db: Session,
    connection: IntegrationConnection,
    *,
    message_id: str,
    team_id: int | None,
    user_id: int | None,
) -> list[dict[str, Any]]:
    response = _provider_request(
        db,
        connection,
        method="GET",
        url=f"https://graph.microsoft.com/v1.0/me/messages/{message_id}/attachments",
        action="load mail attachments",
        params={"$select": "id,name,contentType,size,isInline,@odata.type"},
        retry_on_refresh=False,
    )
    attachments = [
        {
            "id": item.get("id"),
            "filename": item.get("name"),
            "mime_type": item.get("contentType") or "application/octet-stream",
            "size": int(item.get("size") or 0),
            "is_inline": bool(item.get("isInline")),
        }
        for item in response.json().get("value", [])
        if item.get("@odata.type") in {None, "#microsoft.graph.fileAttachment"} and item.get("name")
    ]
    saved_lookup = _build_saved_attachment_lookup(
        db,
        attachments=attachments,
        team_id=team_id,
        user_id=user_id,
        provider="outlook",
        message_id=message_id,
    )
    for item in attachments:
        item.update(saved_lookup.get(item["id"], {}))
    return attachments


def _extract_email_address(value: str | None) -> str | None:
    candidate = (value or "").strip()
    if not candidate:
        return None
    match = EMAIL_ADDRESS_FINDER.search(candidate)
    if not match:
        return None
    return match.group(0).strip().lower()


def _extract_display_name(value: str | None) -> str | None:
    candidate = html.unescape((value or "").strip()).strip()
    if not candidate:
        return None
    candidate = re.sub(r"<[^>]+>", "", candidate).replace('"', "").strip(" ,")
    email = _extract_email_address(value)
    if not candidate or candidate.lower() == (email or "").lower():
        return None
    return candidate


def _format_party_label(name: str | None, address: str | None, fallback: str) -> str:
    normalized_name = (name or "").strip()
    normalized_address = (address or "").strip()
    if normalized_name and normalized_address and normalized_name.lower() != normalized_address.lower():
        return f"{normalized_name} <{normalized_address}>"
    if normalized_address:
        return normalized_address
    if normalized_name:
        return normalized_name
    return fallback


def _gmail_header_map(payload: dict[str, Any] | None) -> dict[str, str]:
    return {
        str(entry.get("name") or "").lower(): str(entry.get("value") or "")
        for entry in (payload or {}).get("headers", [])
    }


def _serialize_gmail_message_payload(payload: dict[str, Any]) -> dict[str, Any]:
    part_payload = payload.get("payload") or {}
    headers = _gmail_header_map(part_payload)
    party_label = headers.get("from") or headers.get("to") or "Unknown sender"
    snippet = str(payload.get("snippet") or "").strip()
    body_text, html_body = _extract_gmail_message_content(part_payload)
    return {
        "id": payload.get("id"),
        "thread_id": payload.get("threadId"),
        "from": party_label,
        "subject": headers.get("subject", "No subject"),
        "preview": snippet,
        "body": body_text or snippet,
        "html_body": html_body or None,
        "received_at": headers.get("date"),
        "web_link": f"https://mail.google.com/mail/u/0/#all/{payload.get('id')}" if payload.get("id") else None,
    }


def _serialize_outlook_message_payload(payload: dict[str, Any]) -> dict[str, Any]:
    from_payload = ((payload.get("from") or {}).get("emailAddress") or {})
    to_payload = ((payload.get("toRecipients") or [{}])[0].get("emailAddress") or {})
    party_label = _format_party_label(
        str(from_payload.get("name") or "").strip() or str(to_payload.get("name") or "").strip() or None,
        str(from_payload.get("address") or "").strip() or str(to_payload.get("address") or "").strip() or None,
        "Unknown sender",
    )
    body_text, html_body = _extract_outlook_message_content(payload)
    return {
        "id": payload.get("id"),
        "thread_id": payload.get("conversationId"),
        "from": party_label,
        "subject": payload.get("subject") or "No subject",
        "preview": payload.get("bodyPreview") or "",
        "body": body_text,
        "html_body": html_body or None,
        "received_at": payload.get("receivedDateTime") or payload.get("sentDateTime"),
        "web_link": payload.get("webLink"),
    }


def _fetch_provider_message(
    db: Session,
    connection: IntegrationConnection,
    *,
    message_id: str,
) -> dict[str, Any]:
    if connection.provider == "gmail":
        response = _provider_request(
            db,
            connection,
            method="GET",
            url=f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}",
            action="load inbox message",
            params={"format": "full"},
            retry_on_refresh=False,
        )
        return _serialize_gmail_message_payload(response.json())

    response = _provider_request(
        db,
        connection,
        method="GET",
        url=f"https://graph.microsoft.com/v1.0/me/messages/{message_id}",
        action="load inbox message",
        params={
            "$select": "id,subject,receivedDateTime,sentDateTime,bodyPreview,body,webLink,from,toRecipients,conversationId",
        },
        retry_on_refresh=False,
    )
    return _serialize_outlook_message_payload(response.json())


def _fetch_provider_thread_messages(
    db: Session,
    connection: IntegrationConnection,
    *,
    thread_id: str | None,
) -> list[dict[str, Any]]:
    normalized_thread = (thread_id or "").strip()
    if not normalized_thread:
        return []
    if connection.provider == "gmail":
        response = _provider_request(
            db,
            connection,
            method="GET",
            url=f"https://gmail.googleapis.com/gmail/v1/users/me/threads/{normalized_thread}",
            action="load mail thread",
            params={"format": "full"},
            retry_on_refresh=False,
        )
        return [_serialize_gmail_message_payload(item) for item in response.json().get("messages", [])]

    escaped_thread = normalized_thread.replace("'", "''")
    response = _provider_request(
        db,
        connection,
        method="GET",
        url="https://graph.microsoft.com/v1.0/me/messages",
        action="load mail thread",
        params={
            "$filter": f"conversationId eq '{escaped_thread}'",
            "$orderby": "receivedDateTime ASC",
            "$top": 25,
            "$select": "id,subject,receivedDateTime,sentDateTime,bodyPreview,body,webLink,from,toRecipients,conversationId",
        },
        retry_on_refresh=False,
    )
    return [_serialize_outlook_message_payload(item) for item in response.json().get("value", [])]


def _lookup_related_lead(
    db: Session,
    *,
    party_label: str | None,
    team_id: int | None,
) -> Lead | None:
    sender_email = _extract_email_address(party_label)
    if not sender_email:
        return None
    query = db.query(Lead).filter(Lead.email.isnot(None), Lead.email.ilike(sender_email))
    if team_id is not None:
        query = query.filter(Lead.team_id == team_id)
    return query.order_by(Lead.updated_at.desc(), Lead.created_at.desc()).first()


def _build_mail_app_context(lead: Lead | None) -> tuple[dict[str, Any], str]:
    if lead is None:
        return {}, ""
    summary_parts = [
        f"Matched lead: {lead.lead_name}",
        f"Status: {lead.status}",
        f"Property: {lead.property_address}",
    ]
    if lead.notes:
        summary_parts.append(f"Notes: {lead.notes}")
    if lead.next_best_actions:
        summary_parts.append(f"Next best actions: {lead.next_best_actions}")
    context = {
        "lead_name": lead.lead_name,
        "status": lead.status,
        "property_address": lead.property_address,
        "notes": lead.notes,
        "next_best_actions": lead.next_best_actions,
    }
    return context, "\n".join(part for part in summary_parts if part.strip())


def _normalize_reply_subject(subject: str | None) -> str:
    normalized = (subject or "").strip() or "No subject"
    return normalized if normalized.lower().startswith("re:") else f"Re: {normalized}"


def _mail_greeting_name(party_label: str | None) -> str:
    display_name = _extract_display_name(party_label)
    if display_name:
        return display_name.split()[0]
    email = _extract_email_address(party_label)
    if email:
        return email.split("@", 1)[0].replace(".", " ").title()
    return "there"


def _strip_verbatim_instruction_from_reply(body: str | None, instruction: str | None) -> str:
    cleaned_body = (body or "").strip()
    normalized_instruction = (instruction or "").strip()
    if not cleaned_body or not normalized_instruction:
        return cleaned_body

    escaped_instruction = re.escape(normalized_instruction)
    cleaned_body = re.sub(rf"(?im)^[ \t>*-]*{escaped_instruction}[ \t]*\n?", "", cleaned_body)
    cleaned_body = re.sub(
        rf"(?i)([.!?])\s*{escaped_instruction}(?=(?:\s*\n\s*\n(?:best|regards|thanks|sincerely|warmly|cheers|kind regards)\b)|\s*$)",
        r"\1",
        cleaned_body,
    )
    cleaned_body = re.sub(r"[ \t]+\n", "\n", cleaned_body)
    cleaned_body = re.sub(r"\n{3,}", "\n\n", cleaned_body)
    return cleaned_body.strip()


def _build_fallback_mail_reply(
    *,
    current_message: dict[str, Any],
    app_context: dict[str, Any],
    instruction: str | None,
) -> dict[str, Any]:
    greeting_name = _mail_greeting_name(current_message.get("from"))
    property_address = str(app_context.get("property_address") or "").strip()
    property_clause = f" about {property_address}" if property_address else ""
    body = (
        f"Hi {greeting_name},\n\n"
        f"Thanks for your email{property_clause}. I can help with that and keep the next step moving.\n\n"
        "Best,\nRiz"
    )
    return {
        "subject": _normalize_reply_subject(current_message.get("subject")),
        "body": _strip_verbatim_instruction_from_reply(body, instruction),
    }


def generate_mail_reply_draft(
    db: Session,
    *,
    message_id: str,
    thread_id: str | None,
    instruction: str | None,
    existing_draft_body: str | None,
    include_app_context: bool,
    provider: ProviderName | None = None,
    user_id: int | None = None,
    team_id: int | None = None,
) -> dict[str, Any]:
    connection = get_active_connection(db, provider, user_id=user_id)
    if not connection:
        raise HTTPException(status_code=409, detail="No connected mail provider is available. Connect Gmail or Outlook first.")

    current_message = _fetch_provider_message(db, connection, message_id=message_id)
    context_scope: list[str] = []
    fallback_used = False

    thread_messages: list[dict[str, Any]] = []
    requested_thread = (thread_id or current_message.get("thread_id") or "").strip()
    if requested_thread:
        try:
            thread_messages = _fetch_provider_thread_messages(db, connection, thread_id=requested_thread)
        except HTTPException:
            thread_messages = []
            fallback_used = True

    if len(thread_messages) > 1:
        context_scope.append("email_thread")
    else:
        thread_messages = [current_message]
        context_scope.append("current_message")
        fallback_used = fallback_used or bool(requested_thread)

    related_lead = _lookup_related_lead(db, party_label=current_message.get("from"), team_id=team_id) if include_app_context else None
    app_context, app_context_summary = _build_mail_app_context(related_lead)
    if app_context_summary:
        context_scope.append("app_context")

    thread_summary = [
        {
            "from": item.get("from"),
            "subject": item.get("subject"),
            "received_at": item.get("received_at"),
            "body": item.get("body"),
        }
        for item in thread_messages
    ]

    system_prompt = (
        "You write natural email replies for a real estate operator. "
        "Return JSON only in the shape {\"subject\":\"...\",\"body\":\"...\"}. "
        "Rules: keep the reply professional, warm, and concise; use plain text only; do not invent facts; "
        "respect the thread context first, then any supplied CRM context; keep the subject as a reply subject; "
        "if a refinement instruction is provided, apply it silently and never quote, repeat, or mention that instruction text in the email."
    )
    user_prompt = (
        f"Current message: {current_message}\n"
        f"Thread summary: {thread_summary}\n"
        f"Existing draft body: {(existing_draft_body or '').strip()}\n"
        f"Refinement instruction (apply silently and never quote verbatim in the email): {(instruction or '').strip()}\n"
        f"App context: {app_context_summary or 'None'}\n"
        "Write the best direct reply for the operator to review and send."
    )

    provider_candidates = [configured_provider_name().lower()]
    fallback_provider = fallback_provider_name().lower()
    if fallback_provider not in provider_candidates:
        provider_candidates.append(fallback_provider)

    for candidate in provider_candidates:
        if candidate == "fallback" or not provider_is_configured(candidate):
            continue
        llm_result = generate_json_response(
            provider=candidate,
            model=model_for_provider(candidate),
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        if not llm_result:
            continue
        parsed = parse_json_payload(llm_result.content)
        subject = str((parsed or {}).get("subject") or "").strip()
        body = _strip_verbatim_instruction_from_reply((parsed or {}).get("body"), instruction)
        if subject and body:
            return {
                "subject": _normalize_reply_subject(subject),
                "body": body,
                "context_scope": context_scope,
                "fallback_used": fallback_used,
            }

    fallback = _build_fallback_mail_reply(
        current_message=current_message,
        app_context=app_context,
        instruction=instruction,
    )
    return {
        "subject": fallback["subject"],
        "body": fallback["body"],
        "context_scope": context_scope,
        "fallback_used": True if context_scope == ["current_message"] else fallback_used,
    }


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
            access_token=encrypt_secret(access_token) or access_token,
            created_at=now,
            updated_at=now,
            is_active=True,
        )
        db.add(existing)

    existing.provider_account_id = identity.get("provider_account_id")
    existing.account_email = identity.get("account_email")
    existing.access_token = encrypt_secret(access_token) or access_token
    existing.refresh_token = encrypt_secret(token_payload.get("refresh_token")) or existing.refresh_token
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
    return {"Authorization": f"Bearer {_connection_access_token(connection)}"}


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


def _encode_gmail_message(
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    attachments: list[dict[str, Any]] | None = None,
) -> str:
    message = EmailMessage()
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")
        html_part = message.get_body(preferencelist=("html",))
        for attachment in attachments or []:
            if not attachment.get("is_inline"):
                continue
            content_type = str(attachment.get("content_type") or "application/octet-stream")
            maintype, subtype = content_type.split("/", 1)
            if html_part is not None:
                html_part.add_related(
                    attachment.get("content_bytes") or base64.b64decode(str(attachment["content_bytes_b64"])),
                    maintype=maintype,
                    subtype=subtype,
                    cid=f"<{attachment['content_id']}>",
                    filename=attachment.get("file_name"),
                    disposition="inline",
                )
    for attachment in attachments or []:
        if attachment.get("is_inline"):
            continue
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
    signature_context = build_signature_context(
        db,
        user_id=draft.user_id or user_id or 0,
        team_id=draft.team_id,
        sender_email=connection.account_email,
    )
    composed_body = render_composed_mail_body(
        draft.body,
        text_signature=signature_context["text_signature"],
        html_signature=signature_context["html_signature"],
    )
    if signature_context["inline_logo"] is not None:
        attachments.append(
            {
                "file_name": signature_context["inline_logo"]["file_name"],
                "content_type": signature_context["inline_logo"]["content_type"],
                "content_bytes_b64": base64.b64encode(signature_context["inline_logo"]["content_bytes"]).decode("utf-8"),
                "content_id": signature_context["inline_logo"]["content_id"],
                "is_inline": True,
                "content_bytes": signature_context["inline_logo"]["content_bytes"],
            }
        )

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
            json={"raw": _encode_gmail_message(recipient_email, draft.subject, composed_body["text_body"], composed_body["html_body"], attachments)},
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
                    "body": {"contentType": "HTML", "content": composed_body["html_body"]},
                    "toRecipients": [{"emailAddress": {"address": recipient_email}}],
                    "attachments": [
                        {
                            "@odata.type": "#microsoft.graph.fileAttachment",
                            "name": attachment["file_name"],
                            "contentType": attachment["content_type"],
                            "contentBytes": attachment["content_bytes_b64"],
                            **({"isInline": True, "contentId": attachment["content_id"]} if attachment.get("is_inline") else {}),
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
                    "content": composed_body["text_body"],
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
    clean_title = title.strip()
    start_value = starts_at if starts_at.tzinfo else starts_at.replace(tzinfo=timezone.utc)
    end_value = ends_at if ends_at and ends_at.tzinfo else (ends_at.replace(tzinfo=timezone.utc) if ends_at else start_value + timedelta(hours=1))
    if end_value <= start_value:
        raise HTTPException(status_code=400, detail="Calendar event end time must be after the start time.")

    duplicate_query = db.query(AssistantCalendarEvent).filter(
        AssistantCalendarEvent.title == clean_title,
        AssistantCalendarEvent.starts_at == start_value,
        AssistantCalendarEvent.ends_at == end_value,
        AssistantCalendarEvent.related_entity_type == related_entity_type,
        AssistantCalendarEvent.related_entity_id == related_entity_id,
        AssistantCalendarEvent.location == location,
        AssistantCalendarEvent.status != "canceled",
    )
    if team_id is None:
        duplicate_query = duplicate_query.filter(AssistantCalendarEvent.team_id.is_(None))
    else:
        duplicate_query = duplicate_query.filter(AssistantCalendarEvent.team_id == team_id)
    if user_id is None:
        duplicate_query = duplicate_query.filter(AssistantCalendarEvent.user_id.is_(None))
    else:
        duplicate_query = duplicate_query.filter(AssistantCalendarEvent.user_id == user_id)
    existing_event = duplicate_query.order_by(AssistantCalendarEvent.created_at.desc(), AssistantCalendarEvent.id.desc()).first()
    if existing_event is not None:
        event_payload = _serialize_calendar_event_row(existing_event)
        event_payload["duplicate_prevented"] = True
        return {
            "provider": existing_event.source or "assistant-local",
            "account_email": None,
            "duplicate_prevented": True,
            "event": event_payload,
        }

    connection = get_active_connection(db, provider, user_id=user_id)
    event_id = uuid4().hex
    external_event_id = None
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
        title=clean_title,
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
        "duplicate_prevented": False,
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
                params={"format": "full"},
                retry_on_refresh=False,
            )
            payload = detail.json()
            headers = {entry.get("name", "").lower(): entry.get("value", "") for entry in payload.get("payload", {}).get("headers", [])}
            snippet = payload.get("snippet", "")
            body_text, html_body = _extract_gmail_message_content(payload.get("payload"))
            party_label = headers.get("to" if is_sent_folder else "from", "Unknown recipient" if is_sent_folder else "Unknown sender")
            attachments = _collect_gmail_attachments(
                payload.get("payload"),
                provider="gmail",
                message_id=str(payload.get("id") or message["id"]),
                team_id=getattr(connection, "team_id", None),
                user_id=user_id,
                db=db,
            )
            items.append(
                {
                    "id": payload.get("id"),
                    "thread_id": payload.get("threadId"),
                    "from": party_label,
                    "subject": headers.get("subject", "No subject"),
                    "preview": snippet,
                    "body": body_text or snippet,
                    "html_body": html_body or None,
                    "received_at": headers.get("date"),
                    "web_link": f"https://mail.google.com/mail/u/0/#{'sent' if is_sent_folder else 'inbox'}/{payload.get('id')}",
                    "attachments": attachments,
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
        "$select": "id,subject,sentDateTime,receivedDateTime,bodyPreview,body,webLink,toRecipients,from,conversationId",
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
    items = []
    for message in response.json().get("value", []):
        body_text, html_body = _extract_outlook_message_content(message)
        items.append(
            {
                "id": message.get("id"),
                "thread_id": message.get("conversationId"),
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
                "body": body_text or (message.get("bodyPreview") or ""),
                "html_body": html_body or None,
                "received_at": message.get("sentDateTime") if is_sent_folder else message.get("receivedDateTime"),
                "web_link": message.get("webLink"),
                "attachments": _fetch_outlook_attachment_metadata(
                    db,
                    connection,
                    message_id=str(message.get("id") or ""),
                    team_id=getattr(connection, "team_id", None),
                    user_id=user_id,
                )
                if message.get("id")
                else [],
            }
        )
    return {
        "provider": connection.provider,
        "account_email": connection.account_email,
        "messages": items,
        "search_query": normalized_query or None,
    }


def save_mail_attachment_to_downloads(
    db: Session,
    *,
    message_id: str,
    attachment_id: str,
    provider: ProviderName | None = None,
    user_id: int | None = None,
    team_id: int | None = None,
) -> dict[str, Any]:
    connection = get_active_connection(db, provider, user_id=user_id)
    if not connection:
        raise HTTPException(status_code=404, detail="No connected mail provider is available.")

    if connection.provider == "gmail":
        detail = _provider_request(
            db,
            connection,
            method="GET",
            url=f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}",
            action="load mail message",
            params={"format": "full"},
            retry_on_refresh=False,
        )
        payload = detail.json()
        headers = {entry.get("name", "").lower(): entry.get("value", "") for entry in payload.get("payload", {}).get("headers", [])}
        attachments = _collect_gmail_attachments(
            payload.get("payload"),
            provider="gmail",
            message_id=message_id,
            team_id=team_id,
            user_id=user_id,
            db=db,
        )
        attachment_meta = next((item for item in attachments if item.get("id") == attachment_id), None)
        if attachment_meta is None:
            raise HTTPException(status_code=404, detail="Attachment not found")
        provider_attachment_id = str(attachment_meta.get("provider_attachment_id") or "").strip()
        if not provider_attachment_id:
            raise HTTPException(status_code=404, detail="Attachment not found")
        existing = _find_existing_saved_mail_attachment(
            db,
            filename=str(attachment_meta.get("filename") or "attachment"),
            provider="gmail",
            message_id=message_id,
            attachment_id=attachment_id,
            team_id=team_id,
            user_id=user_id,
        )
        if existing is not None:
            return {
                "provider": connection.provider,
                "account_email": connection.account_email,
                "message_id": message_id,
                "attachment_id": attachment_id,
                "already_saved": True,
                "download": serialize_managed_download(existing),
            }
        attachment_response = _provider_request(
            db,
            connection,
            method="GET",
            url=f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}/attachments/{provider_attachment_id}",
            action="download mail attachment",
            retry_on_refresh=False,
        )
        attachment_bytes = _decode_gmail_body_data(attachment_response.json().get("data"))
        if not attachment_bytes:
            raise HTTPException(status_code=409, detail="This attachment could not be downloaded from Gmail.")
        download = create_managed_download(
            db,
            filename=str(attachment_meta.get("filename") or "attachment"),
            original_filename=str(attachment_meta.get("filename") or "attachment"),
            content=attachment_bytes,
            mime_type=str(attachment_meta.get("mime_type") or "application/octet-stream"),
            source_label="mail_attachment",
            created_by="mail_attachment_save",
            category=None,
            team_id=team_id,
            user_id=user_id,
            related_entity_type="mail_message",
            tags=_mail_attachment_tags(
                provider="gmail",
                message_id=message_id,
                attachment_id=attachment_id,
                thread_id=str(payload.get("threadId") or "") or None,
            )
            + [
                f"mail_sender:{headers.get('from', headers.get('to', 'unknown'))}",
                f"mail_subject:{headers.get('subject', 'No subject')}",
            ],
            assistant_accessible=True,
        )
        return {
            "provider": connection.provider,
            "account_email": connection.account_email,
            "message_id": message_id,
            "attachment_id": attachment_id,
            "already_saved": False,
            "download": serialize_managed_download(download),
        }

    detail = _provider_request(
        db,
        connection,
        method="GET",
        url=f"https://graph.microsoft.com/v1.0/me/messages/{message_id}",
        action="load mail message",
        params={"$select": "id,subject,internetMessageId,webLink,conversationId,from,toRecipients"},
        retry_on_refresh=False,
    )
    payload = detail.json()
    attachments = _fetch_outlook_attachment_metadata(db, connection, message_id=message_id, team_id=team_id, user_id=user_id)
    attachment_meta = next((item for item in attachments if item.get("id") == attachment_id), None)
    if attachment_meta is None:
        raise HTTPException(status_code=404, detail="Attachment not found")
    existing = _find_existing_saved_mail_attachment(
        db,
        filename=str(attachment_meta.get("filename") or "attachment"),
        provider="outlook",
        message_id=message_id,
        attachment_id=attachment_id,
        team_id=team_id,
        user_id=user_id,
    )
    if existing is not None:
        return {
            "provider": connection.provider,
            "account_email": connection.account_email,
            "message_id": message_id,
            "attachment_id": attachment_id,
            "already_saved": True,
            "download": serialize_managed_download(existing),
        }
    attachment_response = _provider_request(
        db,
        connection,
        method="GET",
        url=f"https://graph.microsoft.com/v1.0/me/messages/{message_id}/attachments/{attachment_id}",
        action="download mail attachment",
        params={"$select": "id,name,contentType,size,isInline,contentBytes,@odata.type"},
        retry_on_refresh=False,
    )
    attachment_payload = attachment_response.json()
    if attachment_payload.get("@odata.type") not in {None, "#microsoft.graph.fileAttachment"}:
        raise HTTPException(status_code=409, detail="Only file attachments can be saved to Downloads.")
    content_b64 = attachment_payload.get("contentBytes")
    if not content_b64:
        raise HTTPException(status_code=409, detail="This attachment could not be downloaded from Outlook.")
    attachment_bytes = base64.b64decode(content_b64)
    sender = (((payload.get("from") or {}).get("emailAddress") or {}).get("address")) or (((payload.get("toRecipients") or [{}])[0].get("emailAddress") or {}).get("address")) or "unknown"
    download = create_managed_download(
        db,
        filename=str(attachment_meta.get("filename") or "attachment"),
        original_filename=str(attachment_meta.get("filename") or "attachment"),
        content=attachment_bytes,
        mime_type=str(attachment_meta.get("mime_type") or "application/octet-stream"),
        source_label="mail_attachment",
        created_by="mail_attachment_save",
        category=None,
        team_id=team_id,
        user_id=user_id,
        related_entity_type="mail_message",
        tags=_mail_attachment_tags(
            provider="outlook",
            message_id=message_id,
            attachment_id=attachment_id,
            thread_id=str(payload.get("conversationId") or "") or None,
        )
        + [
            f"mail_sender:{sender}",
            f"mail_subject:{payload.get('subject') or 'No subject'}",
        ],
        assistant_accessible=True,
    )
    return {
        "provider": connection.provider,
        "account_email": connection.account_email,
        "message_id": message_id,
        "attachment_id": attachment_id,
        "already_saved": False,
        "download": serialize_managed_download(download),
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
