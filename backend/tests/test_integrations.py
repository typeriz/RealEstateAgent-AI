import atexit
import base64
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from types import SimpleNamespace

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes import integrations as integrations_route
from app.core.config import settings
from app.core.crypto import ENCRYPTED_SECRET_PREFIX, decrypt_secret
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.assistant_proposal_sheet import AssistantProposalSheet
from app.models.integration_connection import IntegrationConnection
from app.core.database import SessionLocal
from app.services import mail_integrations


client = TestClient(app)
client.__enter__()
atexit.register(lambda: client.__exit__(None, None, None))


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str = "demo.owner@example.test", password: str = "OpenSourceDemoPass!42") -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def test_mail_integrations_reports_connected_provider():
    auth = _login()
    user_id = auth["user"]["id"]
    headers = _auth_headers(auth["access_token"])

    with SessionLocal() as db:
        db.query(IntegrationConnection).delete()
        db.add(
            IntegrationConnection(
                user_id=user_id,
                provider="gmail",
                account_email="agent@example.com",
                access_token="token",
                refresh_token="refresh",
                token_type="Bearer",
                scopes="gmail.readonly",
                is_active=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    response = client.get("/api/integrations/mail", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    gmail = next(item for item in payload["providers"] if item["provider"] == "gmail")
    assert gmail["connected"] is True
    assert gmail["account_email"] == "agent@example.com"

    with SessionLocal() as db:
        db.query(IntegrationConnection).delete()
        db.commit()


def test_mail_integrations_treats_mock_oauth_as_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "google_oauth_client_id", "mock")
    monkeypatch.setattr(settings, "google_oauth_client_secret", None)
    monkeypatch.setattr(settings, "google_oauth_redirect_uri", "mock")
    assert mail_integrations.provider_configured("gmail") is False

    try:
        mail_integrations.build_authorize_url("gmail", user_id=123)
        raise AssertionError("Expected Gmail OAuth config check to fail for mock credentials")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 409


def test_mail_callback_redirects_after_token_exchange(monkeypatch):
    state = mail_integrations.sign_state({"provider": "gmail", "target": "http://localhost:3000/mail"})

    monkeypatch.setattr(integrations_route, "exchange_code_for_token", lambda provider, code: {"access_token": "abc", "refresh_token": "xyz"})
    monkeypatch.setattr(integrations_route, "upsert_connection", lambda db, provider, token_payload, user_id=None: None)

    response = client.get(f"/api/integrations/mail/gmail/callback?code=sample-code&state={state}", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:3000/mail?provider=gmail&status=connected"


def test_mail_oauth_tokens_are_encrypted_and_legacy_plaintext_still_reads(monkeypatch):
    auth = _login()
    monkeypatch.setattr(
        mail_integrations,
        "_get_provider_identity",
        lambda provider, access_token: {"provider_account_id": "acct-1", "account_email": "agent@example.com"},
    )

    with SessionLocal() as db:
        db.query(IntegrationConnection).delete()
        connection = mail_integrations.upsert_connection(
            db,
            "gmail",
            {
                "access_token": "access-token",
                "refresh_token": "refresh-token",
                "token_type": "Bearer",
                "scope": "gmail.readonly",
            },
            user_id=auth["user"]["id"],
        )

        assert connection.access_token.startswith(ENCRYPTED_SECRET_PREFIX)
        assert connection.refresh_token.startswith(ENCRYPTED_SECRET_PREFIX)
        assert decrypt_secret(connection.access_token) == "access-token"
        assert mail_integrations._bearer_headers(connection) == {"Authorization": "Bearer access-token"}

        connection.access_token = "legacy-plaintext-token"
        db.commit()
        assert mail_integrations._bearer_headers(connection) == {"Authorization": "Bearer legacy-plaintext-token"}

        db.query(IntegrationConnection).delete()
        db.commit()


def test_mail_draft_save_and_send(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    saved_response = client.post(
        "/api/integrations/mail/drafts",
        headers=headers,
        json={"to_email": "client@example.com", "subject": "Test send", "body": "Hello from the app"},
    )
    assert saved_response.status_code == 200
    draft_id = saved_response.json()["id"]

    monkeypatch.setattr(
        integrations_route,
        "send_email_draft",
        lambda db, draft_id, provider=None, user_id=None: {
            "draft": {
                "id": draft_id,
                "to_email": "client@example.com",
                "subject": "Test send",
                "body": "Hello from the app",
                "tone": None,
                "status": "sent",
                "related_entity_type": None,
                "related_entity_id": None,
                "created_at": None,
                "updated_at": None,
            },
            "provider": "gmail",
            "account_email": "agent@example.com",
            "external_id": "abc123",
            "web_link": "https://mail.google.com",
        },
    )

    send_response = client.post(f"/api/integrations/mail/drafts/{draft_id}/send", headers=headers)
    assert send_response.status_code == 200
    payload = send_response.json()
    assert payload["provider"] == "gmail"
    assert payload["draft"]["status"] == "sent"


def test_mail_signature_crud_and_logo_upload():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    response = client.get("/api/integrations/mail/signature", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["sign_off"] is None
    assert payload["name"] is None
    assert payload["text_preview"] == ""
    assert payload["html_preview"] == ""
    assert payload["logo"] is None

    update_response = client.put(
        "/api/integrations/mail/signature",
        headers=headers,
        json={
            "sign_off": "Best regards,",
            "name": "Demo Agent",
            "title": "Realtor",
            "mls_id": "CA DRE 01234567",
            "phone": "555-111-2222",
            "brokerage_label": "Demo Realty",
        },
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["sign_off"] == "Best regards,"
    assert updated["name"] == "Demo Agent"
    assert updated["title"] == "Realtor"
    assert updated["mls_id"] == "CA DRE 01234567"
    assert updated["phone"] == "555-111-2222"
    assert updated["brokerage_label"] == "Demo Realty"
    assert "Best regards," in updated["text_preview"]
    assert "Demo Realty" in updated["html_preview"]

    logo_response = client.post(
        "/api/integrations/mail/signature/logo",
        headers=headers,
        files={"file": ("signature-logo.png", b"\x89PNG\r\n\x1a\nmock-image", "image/png")},
    )
    assert logo_response.status_code == 200
    logo_payload = logo_response.json()
    assert logo_payload["logo"]["filename"] == "signature-logo.png"
    assert logo_payload["logo"]["mime_type"] == "image/png"

    refreshed = client.get("/api/integrations/mail/signature", headers=headers)
    assert refreshed.status_code == 200
    assert refreshed.json()["logo"]["filename"] == "signature-logo.png"


def test_send_email_draft_appends_signature_for_gmail(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    update_response = client.put(
        "/api/integrations/mail/signature",
        headers=headers,
        json={
            "sign_off": "Best regards,",
            "name": "Demo Agent",
            "title": "Realtor",
            "mls_id": "CA DRE 01234567",
            "phone": "555-111-2222",
            "brokerage_label": "Demo Realty",
        },
    )
    assert update_response.status_code == 200

    saved_response = client.post(
        "/api/integrations/mail/drafts",
        headers=headers,
        json={"to_email": "client@example.com", "subject": "Signature test", "body": "Hello from the app"},
    )
    assert saved_response.status_code == 200
    draft_id = saved_response.json()["id"]

    captured: dict[str, object] = {}

    def _fake_provider_request(db, connection, *, method, url, action, headers=None, json=None, **kwargs):
        captured["json"] = json
        return SimpleNamespace(json=lambda: {"id": "gmail-message-1"})

    monkeypatch.setattr(
        mail_integrations,
        "get_active_connection",
        lambda db, provider=None, user_id=None: SimpleNamespace(provider="gmail", account_email="agent@example.com"),
    )
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)

    with SessionLocal() as db:
        payload = mail_integrations.send_email_draft(db, draft_id, user_id=auth["user"]["id"])

    assert payload["provider"] == "gmail"
    raw_message = str((captured.get("json") or {}).get("raw") or "")
    parsed = BytesParser(policy=policy.default).parsebytes(
        base64.urlsafe_b64decode(f"{raw_message}{'=' * (-len(raw_message) % 4)}".encode("utf-8"))
    )
    plain_part = parsed.get_body(preferencelist=("plain",))
    html_part = parsed.get_body(preferencelist=("html",))
    assert plain_part is not None
    assert html_part is not None
    plain_text = plain_part.get_content()
    html_text = html_part.get_content()
    assert "Hello from the app" in plain_text
    assert "Best regards," in plain_text
    assert "Demo Agent" in plain_text
    assert "CA DRE 01234567" in plain_text
    assert "agent@example.com" in plain_text
    assert "Demo Realty" in html_text
    assert "<br" in html_text


def test_serialize_gmail_message_payload_preserves_html_body():
    plain_text = "Stand out on Google with a free Business Profile"
    html_body = '<div><h1>Stand out on Google</h1><img src="https://example.com/phone.png" alt="Business profile preview" /></div>'
    payload = {
        "id": "gmail-message-1",
        "threadId": "thread-1",
        "snippet": "Business Tip",
        "payload": {
            "headers": [
                {"name": "From", "value": "Google Community Team <google@example.com>"},
                {"name": "Subject", "value": "Business Tip"},
                {"name": "Date", "value": "Tue, 7 Apr 2026 15:42:00 -0700"},
            ],
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {
                        "data": base64.urlsafe_b64encode(plain_text.encode("utf-8")).decode("utf-8").rstrip("="),
                    },
                },
                {
                    "mimeType": "text/html",
                    "body": {
                        "data": base64.urlsafe_b64encode(html_body.encode("utf-8")).decode("utf-8").rstrip("="),
                    },
                },
            ],
        },
    }

    serialized = mail_integrations._serialize_gmail_message_payload(payload)

    assert serialized["body"] == plain_text
    assert serialized["html_body"] == html_body
    assert serialized["preview"] == "Business Tip"


def test_serialize_outlook_message_payload_preserves_html_body():
    html_body = '<div><h1>Stand out on Google</h1><img src="https://example.com/phone.png" alt="Business profile preview" /></div>'
    payload = {
        "id": "outlook-message-1",
        "conversationId": "thread-1",
        "subject": "Business Tip",
        "bodyPreview": "Business Tip preview",
        "body": {"contentType": "html", "content": html_body},
        "receivedDateTime": "2026-04-07T22:42:00Z",
        "webLink": "https://outlook.office.com/mail/message/1",
        "from": {"emailAddress": {"name": "Google Community Team", "address": "google@example.com"}},
        "toRecipients": [{"emailAddress": {"name": "Agent", "address": "agent@example.com"}}],
    }

    serialized = mail_integrations._serialize_outlook_message_payload(payload)

    assert "Stand out on Google" in serialized["body"]
    assert serialized["html_body"] == html_body
    assert serialized["preview"] == "Business Tip preview"


def test_mail_draft_send_rejects_invalid_recipient_but_save_succeeds():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    saved_response = client.post(
        "/api/integrations/mail/drafts",
        headers=headers,
        json={"to_email": "not-an-email", "subject": "Draft only", "body": "This should still save."},
    )
    assert saved_response.status_code == 200
    assert saved_response.json()["to_email"] == "not-an-email"

    draft_id = saved_response.json()["id"]
    send_response = client.post(f"/api/integrations/mail/drafts/{draft_id}/send", headers=headers)
    assert send_response.status_code == 400
    assert send_response.json()["detail"] == "Enter a valid email address before sending."


def test_mail_draft_attachment_upload_links_manual_file():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    saved_response = client.post(
        "/api/integrations/mail/drafts",
        headers=headers,
        json={"to_email": "client@example.com", "subject": "Attached contract", "body": "Please see attached."},
    )
    assert saved_response.status_code == 200
    draft_id = saved_response.json()["id"]

    upload_response = client.post(
        f"/api/integrations/mail/drafts/{draft_id}/attachments",
        headers=headers,
        files={"file": ("contract.pdf", b"sample-pdf", "application/pdf")},
    )
    assert upload_response.status_code == 200
    payload = upload_response.json()
    assert payload["id"] == draft_id
    assert len(payload["download_attachments"]) == 1
    assert payload["download_attachments"][0]["filename"] == "contract.pdf"
    assert payload["download_attachments"][0]["source_label"] == "mail_upload"


def test_mail_draft_delete_detaches_linked_proposals():
    with SessionLocal() as db:
        payload = mail_integrations.save_email_draft(
            db,
            draft_id=None,
            user_id=77,
            team_id=None,
            to_email="client@example.com",
            subject="Delete me",
            body="Draft body",
            tone="professional and warm",
        )
        draft_id = payload["id"]
        db.add(
            AssistantProposalSheet(
                id="proposal-delete-test",
                user_id=77,
                draft_id=draft_id,
                title="Delete draft proposal",
                client_name="Jamie Client",
                recipient_email="client@example.com",
                file_name="proposal.xls",
                summary="summary",
                csv_content="a,b\n1,2",
            )
        )
        db.commit()

        deleted = integrations_route.remove_mail_draft(
            draft_id,
            db=db,
            current_user=SimpleNamespace(id=77, team_id=12),
        )

        assert deleted.id == draft_id
        assert deleted.deleted is True
        assert mail_integrations.get_email_draft(db, draft_id, user_id=77) is None
        proposal = db.query(AssistantProposalSheet).filter(AssistantProposalSheet.id == "proposal-delete-test").first()
        assert proposal is not None
        assert proposal.draft_id is None


def test_mail_messages_route_supports_search_query(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_fetch_messages(db, provider=None, limit=12, user_id=None, folder="inbox", search_query=None):
        captured["provider"] = provider
        captured["limit"] = limit
        captured["user_id"] = user_id
        captured["folder"] = folder
        captured["search_query"] = search_query
        return {
            "provider": "gmail",
            "account_email": "ziza.mailer@gmail.com",
            "messages": [
                {
                    "id": "msg-1",
                    "thread_id": "thr-1",
                    "from": "Unbreen Farooqui <unbreen@gmail.com>",
                    "subject": "Re: ziza-dev - email tester",
                    "preview": "Latest test message",
                    "received_at": "Mon, 30 Mar 2026 12:10:25 PM",
                    "web_link": "https://mail.google.com/mail/u/0/#inbox/msg-1",
                }
            ],
        }

    monkeypatch.setattr(integrations_route, "fetch_messages", _fake_fetch_messages)

    payload = integrations_route.get_mail_messages(
        provider=None,
        folder="sent",
        limit=5,
        q="Unbreen Farooqui",
        db=None,
        current_user=SimpleNamespace(id=77),
    )

    assert captured["folder"] == "sent"
    assert captured["search_query"] == "Unbreen Farooqui"
    assert captured["limit"] == 5
    assert payload.messages[0].from_ == "Unbreen Farooqui <unbreen@gmail.com>"


def test_mail_reply_draft_route_returns_generated_payload(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    captured: dict[str, object] = {}

    def _fake_generate_mail_reply_draft(
        db,
        *,
        message_id,
        thread_id,
        instruction,
        existing_draft_body,
        include_app_context,
        provider=None,
        user_id=None,
        team_id=None,
    ):
        captured.update(
            {
                "message_id": message_id,
                "thread_id": thread_id,
                "instruction": instruction,
                "existing_draft_body": existing_draft_body,
                "include_app_context": include_app_context,
                "provider": provider,
                "user_id": user_id,
                "team_id": team_id,
            }
        )
        return {
            "subject": "Re: Timeline update",
            "body": "Hi Jamie,\n\nI can help with that.\n\nBest,\nRiz",
            "context_scope": ["email_thread", "app_context"],
            "fallback_used": False,
        }

    monkeypatch.setattr(integrations_route, "generate_mail_reply_draft", _fake_generate_mail_reply_draft)

    response = client.post(
        "/api/integrations/mail/messages/msg-1/reply-draft",
        headers=headers,
        json={
            "thread_id": "thread-1",
            "instruction": "Make it shorter",
            "existing_draft_body": "Old draft body",
            "include_app_context": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["subject"] == "Re: Timeline update"
    assert payload["context_scope"] == ["email_thread", "app_context"]
    assert payload["fallback_used"] is False
    assert captured["message_id"] == "msg-1"
    assert captured["thread_id"] == "thread-1"
    assert captured["instruction"] == "Make it shorter"
    assert captured["existing_draft_body"] == "Old draft body"
    assert captured["include_app_context"] is True


def test_generate_mail_reply_draft_uses_gmail_thread_and_related_lead_context(monkeypatch):
    connection = SimpleNamespace(provider="gmail", account_email="agent@example.com", team_id=12)
    captured: dict[str, object] = {}

    def _fake_provider_request(db, active_connection, *, method, url, action, params=None, **kwargs):
        if url.endswith("/users/me/messages/msg-1"):
            return SimpleNamespace(
                json=lambda: {
                    "id": "msg-1",
                    "threadId": "thread-1",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "Jamie Buyer <jamie@example.com>"},
                            {"name": "Subject", "value": "Timeline update"},
                            {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                        ],
                        "parts": [
                            {
                                "mimeType": "text/plain",
                                "body": {"data": "SSBjYW4gbW92ZSBuZXh0IHdlZWs_"},
                            }
                        ],
                    },
                    "snippet": "I can move next week",
                }
            )
        if url.endswith("/users/me/threads/thread-1"):
            return SimpleNamespace(
                json=lambda: {
                    "messages": [
                        {
                            "id": "older-1",
                            "threadId": "thread-1",
                            "payload": {
                                "headers": [
                                    {"name": "From", "value": "Agent <agent@example.com>"},
                                    {"name": "Subject", "value": "Timeline update"},
                                    {"name": "Date", "value": "Mon, 30 Mar 2026 09:15:00 -0700"},
                                ],
                                "parts": [
                                    {
                                        "mimeType": "text/plain",
                                        "body": {"data": "SGkgSmFtaWUsIGNhbiB5b3Ugc2hhcmUgeW91ciB0aW1pbmc_"},
                                    }
                                ],
                            },
                            "snippet": "Hi Jamie, can you share your timing?",
                        },
                        {
                            "id": "msg-1",
                            "threadId": "thread-1",
                            "payload": {
                                "headers": [
                                    {"name": "From", "value": "Jamie Buyer <jamie@example.com>"},
                                    {"name": "Subject", "value": "Timeline update"},
                                    {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                                ],
                                "parts": [
                                    {
                                        "mimeType": "text/plain",
                                        "body": {"data": "SSBjYW4gbW92ZSBuZXh0IHdlZWs_"},
                                    }
                                ],
                            },
                            "snippet": "I can move next week",
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected provider request: {url}")

    monkeypatch.setattr(mail_integrations, "get_active_connection", lambda db, provider=None, user_id=None: connection)
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)

    def _fake_generate_json_response(*, provider, model, system_prompt, user_prompt):
        captured["provider"] = provider
        captured["model"] = model
        captured["system_prompt"] = system_prompt
        captured["user_prompt"] = user_prompt
        return SimpleNamespace(
            content='{"subject":"Re: Timeline update","body":"Hi Jamie,\\n\\nNext week works well on my end.\\n\\nBest,\\nRiz"}'
        )

    monkeypatch.setattr(mail_integrations, "generate_json_response", _fake_generate_json_response)
    monkeypatch.setattr(mail_integrations, "configured_provider_name", lambda: "ollama")
    monkeypatch.setattr(mail_integrations, "fallback_provider_name", lambda: "fallback")
    monkeypatch.setattr(mail_integrations, "provider_is_configured", lambda provider: provider == "ollama")
    monkeypatch.setattr(mail_integrations, "model_for_provider", lambda provider: "test-model")

    with SessionLocal() as db:
        db.add(
            mail_integrations.Lead(
                lead_name="Jamie Buyer",
                lead_message="Initial website inquiry",
                property_address="123 Main St",
                agent_name="Riz",
                team_id=12,
                email="jamie@example.com",
                status="active",
                notes="Prefers a quick move and morning calls.",
            )
        )
        db.commit()

        payload = mail_integrations.generate_mail_reply_draft(
            db,
            message_id="msg-1",
            thread_id="thread-1",
            instruction="Keep it warm and concise",
            existing_draft_body="",
            include_app_context=True,
            user_id=77,
            team_id=12,
        )

    assert payload["subject"] == "Re: Timeline update"
    assert payload["context_scope"] == ["email_thread", "app_context"]
    assert payload["fallback_used"] is False
    assert "Jamie Buyer" in str(captured["user_prompt"])
    assert "Prefers a quick move" in str(captured["user_prompt"])
    assert "I can move next week" in str(captured["user_prompt"])


def test_generate_mail_reply_draft_falls_back_to_current_message_when_thread_lookup_fails(monkeypatch):
    connection = SimpleNamespace(provider="gmail", account_email="agent@example.com", team_id=12)

    def _fake_provider_request(db, active_connection, *, method, url, action, params=None, **kwargs):
        if url.endswith("/users/me/messages/msg-2"):
            return SimpleNamespace(
                json=lambda: {
                    "id": "msg-2",
                    "threadId": "thread-2",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "Jamie Buyer <jamie@example.com>"},
                            {"name": "Subject", "value": "Need docs"},
                            {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                        ],
                        "parts": [
                            {
                                "mimeType": "text/plain",
                                "body": {"data": "UGxlYXNlIHNlbmQgdGhlIGRvY3Mu"},
                            }
                        ],
                    },
                    "snippet": "Please send the docs.",
                }
            )
        if url.endswith("/users/me/threads/thread-2"):
            raise HTTPException(status_code=502, detail="thread lookup failed")
        raise AssertionError(f"Unexpected provider request: {url}")

    monkeypatch.setattr(mail_integrations, "get_active_connection", lambda db, provider=None, user_id=None: connection)
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)
    monkeypatch.setattr(
        mail_integrations,
        "generate_json_response",
        lambda **kwargs: SimpleNamespace(
            content='{"subject":"Re: Need docs","body":"Hi Jamie,\\n\\nI can send those over today.\\n\\nBest,\\nRiz"}'
        ),
    )
    monkeypatch.setattr(mail_integrations, "configured_provider_name", lambda: "ollama")
    monkeypatch.setattr(mail_integrations, "fallback_provider_name", lambda: "fallback")
    monkeypatch.setattr(mail_integrations, "provider_is_configured", lambda provider: provider == "ollama")
    monkeypatch.setattr(mail_integrations, "model_for_provider", lambda provider: "test-model")

    with SessionLocal() as db:
        payload = mail_integrations.generate_mail_reply_draft(
            db,
            message_id="msg-2",
            thread_id="thread-2",
            instruction="Ask one clarifying question",
            existing_draft_body="",
            include_app_context=False,
            user_id=77,
            team_id=12,
        )

    assert payload["subject"] == "Re: Need docs"
    assert payload["context_scope"] == ["current_message"]
    assert payload["fallback_used"] is True
    assert "Ask one clarifying question" not in payload["body"]


def test_generate_mail_reply_draft_strips_verbatim_instruction_from_model_output(monkeypatch):
    connection = SimpleNamespace(provider="gmail", account_email="agent@example.com", team_id=12)

    def _fake_provider_request(db, active_connection, *, method, url, action, params=None, **kwargs):
        if url.endswith("/users/me/messages/msg-3"):
            return SimpleNamespace(
                json=lambda: {
                    "id": "msg-3",
                    "threadId": "thread-3",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "Jamie Buyer <jamie@example.com>"},
                            {"name": "Subject", "value": "Command center test"},
                            {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                        ],
                        "parts": [
                            {
                                "mimeType": "text/plain",
                                "body": {"data": "VGVzdGluZyByZXBseSB0b25lLg=="},
                            }
                        ],
                    },
                    "snippet": "Testing reply tone.",
                }
            )
        if url.endswith("/users/me/threads/thread-3"):
            return SimpleNamespace(
                json=lambda: {
                    "messages": [
                        {
                            "id": "older-3",
                            "threadId": "thread-3",
                            "payload": {
                                "headers": [
                                    {"name": "From", "value": "Agent <agent@example.com>"},
                                    {"name": "Subject", "value": "Command center test"},
                                    {"name": "Date", "value": "Mon, 30 Mar 2026 09:15:00 -0700"},
                                ],
                                "parts": [
                                    {
                                        "mimeType": "text/plain",
                                        "body": {"data": "SGkgSmFtaWUsIGNoZWNraW5nIGluLg=="},
                                    }
                                ],
                            },
                            "snippet": "Hi Jamie, checking in.",
                        },
                        {
                            "id": "msg-3",
                            "threadId": "thread-3",
                            "payload": {
                                "headers": [
                                    {"name": "From", "value": "Jamie Buyer <jamie@example.com>"},
                                    {"name": "Subject", "value": "Command center test"},
                                    {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                                ],
                                "parts": [
                                    {
                                        "mimeType": "text/plain",
                                        "body": {"data": "VGVzdGluZyByZXBseSB0b25lLg=="},
                                    }
                                ],
                            },
                            "snippet": "Testing reply tone.",
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected provider request: {url}")

    monkeypatch.setattr(mail_integrations, "get_active_connection", lambda db, provider=None, user_id=None: connection)
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)
    monkeypatch.setattr(
        mail_integrations,
        "generate_json_response",
        lambda **kwargs: SimpleNamespace(
            content='{"subject":"Re: Command center test","body":"Hi Jamie,\\n\\nThanks for your email. I can help with that and keep the next step moving. Make it warmer\\n\\nBest,\\nRiz"}'
        ),
    )
    monkeypatch.setattr(mail_integrations, "configured_provider_name", lambda: "ollama")
    monkeypatch.setattr(mail_integrations, "fallback_provider_name", lambda: "fallback")
    monkeypatch.setattr(mail_integrations, "provider_is_configured", lambda provider: provider == "ollama")
    monkeypatch.setattr(mail_integrations, "model_for_provider", lambda provider: "test-model")

    with SessionLocal() as db:
        payload = mail_integrations.generate_mail_reply_draft(
            db,
            message_id="msg-3",
            thread_id="thread-3",
            instruction="Make it warmer",
            existing_draft_body="Hi Jamie,\n\nThanks for your email. I can help with that and keep the next step moving.\n\nBest,\nRiz",
            include_app_context=False,
            user_id=77,
            team_id=12,
        )

    assert payload["subject"] == "Re: Command center test"
    assert payload["context_scope"] == ["email_thread"]
    assert payload["fallback_used"] is False
    assert "Make it warmer" not in payload["body"]
    assert "Thanks for your email. I can help with that and keep the next step moving." in payload["body"]


def test_generate_mail_reply_draft_fallback_does_not_echo_instruction(monkeypatch):
    connection = SimpleNamespace(provider="gmail", account_email="agent@example.com", team_id=12)

    def _fake_provider_request(db, active_connection, *, method, url, action, params=None, **kwargs):
        if url.endswith("/users/me/messages/msg-4"):
            return SimpleNamespace(
                json=lambda: {
                    "id": "msg-4",
                    "threadId": "thread-4",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "Jamie Buyer <jamie@example.com>"},
                            {"name": "Subject", "value": "Need docs"},
                            {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                        ],
                        "parts": [
                            {
                                "mimeType": "text/plain",
                                "body": {"data": "UGxlYXNlIHNlbmQgdGhlIGRvY3Mu"},
                            }
                        ],
                    },
                    "snippet": "Please send the docs.",
                }
            )
        if url.endswith("/users/me/threads/thread-4"):
            raise HTTPException(status_code=502, detail="thread lookup failed")
        raise AssertionError(f"Unexpected provider request: {url}")

    monkeypatch.setattr(mail_integrations, "get_active_connection", lambda db, provider=None, user_id=None: connection)
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)
    monkeypatch.setattr(mail_integrations, "configured_provider_name", lambda: "ollama")
    monkeypatch.setattr(mail_integrations, "fallback_provider_name", lambda: "fallback")
    monkeypatch.setattr(mail_integrations, "provider_is_configured", lambda provider: False)

    with SessionLocal() as db:
        payload = mail_integrations.generate_mail_reply_draft(
            db,
            message_id="msg-4",
            thread_id=None,
            instruction="Make it warmer",
            existing_draft_body="Hi Jamie,\n\nPlease see attached.\n\nBest,\nRiz",
            include_app_context=False,
            user_id=77,
            team_id=12,
        )

    assert payload["fallback_used"] is True
    assert payload["context_scope"] == ["current_message"]
    assert "Make it warmer" not in payload["body"]


def test_fetch_messages_reads_gmail_sent_folder(monkeypatch):
    connection = SimpleNamespace(provider="gmail", account_email="ziza.mailer@gmail.com")
    observed: dict[str, object] = {}

    def _fake_provider_request(db, active_connection, *, method, url, action, params=None, **kwargs):
        observed.setdefault("calls", []).append({"url": url, "action": action, "params": params})
        if url.endswith("/users/me/messages"):
            return SimpleNamespace(json=lambda: {"messages": [{"id": "sent-1"}]})
        return SimpleNamespace(
            json=lambda: {
                "id": "sent-1",
                "threadId": "thread-1",
                "snippet": "Checking in on the showing.",
                "payload": {
                    "headers": [
                        {"name": "To", "value": "Demo Client <client@example.test>"},
                        {"name": "Subject", "value": "Test sent folder"},
                        {"name": "Date", "value": "Tue, 31 Mar 2026 10:15:00 -0700"},
                    ],
                    "parts": [
                        {
                            "partId": "2",
                            "filename": "disclosure.pdf",
                            "mimeType": "application/pdf",
                            "body": {"attachmentId": "att-1", "size": 2048},
                            "headers": [{"name": "Content-Disposition", "value": "attachment; filename=disclosure.pdf"}],
                        }
                    ],
                },
            }
        )

    monkeypatch.setattr(mail_integrations, "get_active_connection", lambda db, provider=None, user_id=None: connection)
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)

    payload = mail_integrations.fetch_messages(None, user_id=77, folder="sent")

    assert observed["calls"][0]["params"]["labelIds"] == "SENT"
    assert payload["messages"][0]["from"] == "Demo Client <client@example.test>"
    assert payload["messages"][0]["web_link"] == "https://mail.google.com/mail/u/0/#sent/sent-1"
    assert payload["messages"][0]["attachments"][0]["filename"] == "disclosure.pdf"
    assert payload["messages"][0]["attachments"][0]["id"] == "gmail-part:2"


def test_save_mail_attachment_to_downloads_uses_stable_gmail_attachment_id(monkeypatch):
    connection = SimpleNamespace(provider="gmail", account_email="ziza.mailer@gmail.com", team_id=12)
    created: dict[str, object] = {}

    def _fake_provider_request(db, active_connection, *, method, url, action, params=None, **kwargs):
        if url.endswith("/attachments/provider-att-2"):
            return SimpleNamespace(json=lambda: {"data": "cGRmLWRhdGE"})
        if url.endswith("/users/me/messages/msg-1"):
            return SimpleNamespace(
                json=lambda: {
                    "id": "msg-1",
                    "threadId": "thread-1",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "Jordan Avery <client@example.test>"},
                            {"name": "Subject", "value": "Testing download"},
                        ],
                        "parts": [
                            {
                                "partId": "2",
                                "filename": "disclosure.pdf",
                                "mimeType": "application/pdf",
                                "body": {"attachmentId": "provider-att-2", "size": 2048},
                                "headers": [{"name": "Content-Disposition", "value": "attachment; filename=disclosure.pdf"}],
                            }
                        ],
                    },
                }
            )
        raise AssertionError(f"Unexpected provider request: {url}")

    monkeypatch.setattr(mail_integrations, "get_active_connection", lambda db, provider=None, user_id=None: connection)
    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)
    monkeypatch.setattr(mail_integrations, "_find_existing_saved_mail_attachment", lambda *args, **kwargs: None)

    def _fake_create_managed_download(db, **kwargs):
        created.update(kwargs)
        return SimpleNamespace(id="download-1")

    monkeypatch.setattr(mail_integrations, "create_managed_download", _fake_create_managed_download)
    monkeypatch.setattr(
        mail_integrations,
        "serialize_managed_download",
        lambda download: {"id": download.id, "filename": created["filename"], "app_url": "/downloads?download=download-1"},
    )

    payload = mail_integrations.save_mail_attachment_to_downloads(
        None,
        message_id="msg-1",
        attachment_id="gmail-part:2",
        provider="gmail",
        user_id=77,
        team_id=12,
    )

    assert payload["already_saved"] is False
    assert payload["attachment_id"] == "gmail-part:2"
    assert created["filename"] == "disclosure.pdf"
    assert "mail_attachment_id:gmail-part:2" in created["tags"]


def test_save_mail_message_attachment_route_returns_managed_download(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    monkeypatch.setattr(
        integrations_route,
        "save_mail_attachment_to_downloads",
        lambda db, message_id, attachment_id, provider=None, user_id=None, team_id=None: {
            "provider": "gmail",
            "account_email": "ziza.mailer@gmail.com",
            "message_id": message_id,
            "attachment_id": attachment_id,
            "already_saved": False,
            "download": {
                "id": "download-1",
                "filename": "disclosure.pdf",
                "app_url": "/downloads?download=download-1",
            },
        },
    )

    response = client.post(
        "/api/integrations/mail/messages/msg-1/attachments/att-1/save",
        headers=headers,
        json={},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message_id"] == "msg-1"
    assert payload["attachment_id"] == "att-1"
    assert payload["download"]["id"] == "download-1"


def test_calendar_event_create(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    monkeypatch.setattr(
        integrations_route,
        "create_calendar_event",
        lambda db, title, starts_at, ends_at=None, description=None, location=None, provider=None, user_id=None, team_id=None: {
            "provider": "gmail",
            "account_email": "agent@example.com",
            "event": {
                "id": "evt-1",
                "title": title,
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat() if ends_at else starts_at.isoformat(),
                "location": location,
                "web_link": "https://calendar.google.com",
            },
        },
    )

    response = client.post(
        "/api/integrations/calendar/events",
        headers=headers,
        json={
            "title": "Showing",
            "starts_at": "2026-03-25T10:00:00+00:00",
            "ends_at": "2026-03-25T11:00:00+00:00",
            "location": "123 Main St",
            "description": "Property tour",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "gmail"
    assert payload["event"]["id"] == "evt-1"


def test_calendar_event_delete_removes_provider_backed_local_event(monkeypatch):
    deleted: dict[str, str] = {}

    def _fake_provider_request(db, connection, *, method, url, action, **kwargs):
        deleted["method"] = method
        deleted["url"] = url
        deleted["action"] = action
        return SimpleNamespace(status_code=204)

    monkeypatch.setattr(mail_integrations, "_provider_request", _fake_provider_request)

    with SessionLocal() as db:
        now = datetime.now(timezone.utc)
        db.add(
            IntegrationConnection(
                user_id=None,
                provider="gmail",
                account_email="ziza.mailer@gmail.com",
                access_token="token",
                refresh_token="refresh",
                token_type="Bearer",
                scopes="calendar.events",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            AssistantCalendarEvent(
                id="evt-local-delete",
                user_id=None,
                team_id=12,
                title="Delete me",
                starts_at=now,
                ends_at=now,
                source="gmail",
                external_event_id="google-event-123",
                route="https://calendar.google.com",
            )
        )
        db.commit()

        payload = mail_integrations.delete_calendar_event(db, "evt-local-delete", user_id=None, team_id=12)

        assert payload["deleted"] is True
        assert payload["provider"] == "gmail"
        assert db.query(AssistantCalendarEvent).filter(AssistantCalendarEvent.id == "evt-local-delete").first() is None
        assert deleted["method"] == "DELETE"
        assert deleted["action"] == "delete calendar event"
        assert deleted["url"].endswith("/google-event-123")


def test_calendar_event_delete_route_supports_provider_event(monkeypatch):
    monkeypatch.setattr(
        integrations_route,
        "delete_calendar_event",
        lambda db, event_id, provider=None, user_id=None, team_id=None: {
            "id": event_id,
            "deleted": True,
            "provider": provider or "gmail",
        },
    )

    payload = integrations_route.remove_calendar_event(
        "provider-event-1",
        provider="gmail",
        db=None,
        current_user=SimpleNamespace(id=77, team_id=12),
    )

    assert payload.id == "provider-event-1"
    assert payload.deleted is True
    assert payload.provider == "gmail"


def test_mail_proposal_download():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    session_response = client.post("/api/assistant/sessions", headers=headers, json={"route": "/finance"})
    assert session_response.status_code == 200
    session_id = session_response.json()["id"]

    message_response = client.post(
        f"/api/assistant/sessions/{session_id}/messages",
        headers=headers,
        json={
            "content": "Create a proposal spreadsheet for borrower@example.com for $700000 with 20% down at 6.1%",
            "context": {"route": "/finance"},
        },
    )
    assert message_response.status_code == 200
    action = message_response.json()["actions"][0]
    download_path = action["result_payload"]["download_url"]

    draft_id = action["result_payload"]["draft_id"]
    draft_response = client.get(f"/api/integrations/mail/drafts/{draft_id}", headers=headers)
    assert draft_response.status_code == 200
    draft_payload = draft_response.json()
    assert draft_payload["proposal_sheets"]
    assert draft_payload["proposal_sheets"][0]["file_name"].endswith(".xls")

    download_response = client.get(download_path, headers=headers)
    assert download_response.status_code == 200
    assert "application/vnd.ms-excel" in download_response.headers["content-type"]
    assert "Fixed and ARM Comparison" in download_response.text

    unauthorized_download = client.get(download_path)
    assert unauthorized_download.status_code == 401

    other_user = _login("demo.agent@example.test", "OpenSourceDemoPass!42")
    forbidden_download = client.get(download_path, headers=_auth_headers(other_user["access_token"]))
    assert forbidden_download.status_code == 404


def test_create_mail_proposal_route_returns_downloads_and_optional_draft():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    response = client.post(
        "/api/integrations/mail/proposals",
        headers=headers,
        json={
            "client_name": "Jamie Client",
            "to_email": "jamie@example.com",
            "title": "Mortgage options",
            "variant": "buyer",
            "home_price": 700000,
            "down_payment": 140000,
            "annual_rate_percent": 6.1,
            "term_years": 30,
            "annual_taxes": 0,
            "annual_insurance": 0,
            "monthly_pmi": 0,
            "monthly_hoa": 0,
            "fixed30_rate": 6.1,
            "arm5_rate": 5.4,
            "arm7_rate": 5.6,
            "arm10_rate": 5.8,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["proposal_id"]
    assert payload["draft_id"]
    assert payload["download_url"].endswith("/download")
    assert payload["pdf_download_url"].endswith("format=pdf")

    with SessionLocal() as db:
        proposal = db.query(AssistantProposalSheet).filter(AssistantProposalSheet.id == payload["proposal_id"]).first()
        assert proposal is not None
        assert proposal.user_id == auth["user"]["id"]

    pdf_response = client.get(payload["pdf_download_url"], headers=headers)
    assert pdf_response.status_code == 200
    assert pdf_response.headers["content-type"].startswith("application/pdf")
    assert pdf_response.content.startswith(b"%PDF")


def test_sms_integration_status_and_local_send():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    status_response = client.get("/api/integrations/sms", headers=headers)
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["selected_provider"]
    assert status_payload["providers"]

    send_response = client.post(
        "/api/integrations/sms/send",
        headers=headers,
        json={"to_phone": "5551112222", "body": "Quick follow-up from the agent."},
    )
    assert send_response.status_code == 200
    payload = send_response.json()
    assert payload["provider"] in {"local", "twilio"}
    assert payload["to_phone"] == "5551112222"


def test_sms_inbound_sync_attaches_to_lead_timeline():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    intake_response = client.post(
        "/api/leads/intake",
        headers=headers,
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Taylor Text",
                "phone": "5557778888",
                "message": "Can you text me details?",
            },
        },
    )
    assert intake_response.status_code == 200
    lead_id = intake_response.json()["id"]

    inbound_response = client.post(
        "/api/integrations/sms/inbound",
        json={
            "from_phone": "5557778888",
            "body": "Yes, I can talk tomorrow after 5.",
            "provider": "local",
        },
    )
    assert inbound_response.status_code == 200
    payload = inbound_response.json()
    assert payload["lead_id"] == lead_id

    detail_response = client.get(f"/api/leads/{lead_id}", headers=headers)
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert any(message["channel"] == "text" and "tomorrow after 5" in message["content"] for message in detail["conversation_messages"])


def test_sms_inbound_requires_configured_secret_outside_development(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "lead_webhook_secret", None)

    response = client.post(
        "/api/integrations/sms/inbound",
        json={"from_phone": "5557778888", "body": "This should not be accepted.", "provider": "local"},
    )

    assert response.status_code == 503
    assert "LEAD_WEBHOOK_SECRET" in response.json()["detail"]


def test_twilio_webhook_status_sync_uses_shared_secret():
    auth = _login()
    headers = _auth_headers(auth["access_token"])

    monkeypatch_secret = "shared-secret"
    settings.lead_webhook_secret = monkeypatch_secret
    intake_response = client.post(
        "/api/leads/intake",
        headers=headers,
        json={
            "source": "website",
            "sequence_template_id": "new-lead-speed-to-lead",
            "payload": {
                "name": "Casey Callback",
                "phone": "5551239876",
                "message": "Text me the details.",
            },
        },
    )
    assert intake_response.status_code == 200
    lead_id = intake_response.json()["id"]

    response = client.post(
        "/api/integrations/sms/twilio/webhook",
        headers={"X-Webhook-Secret": monkeypatch_secret, "Content-Type": "application/x-www-form-urlencoded"},
        data={"To": "5551239876", "MessageStatus": "delivered", "MessageSid": "SM123"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["lead_id"] == lead_id
    assert payload["status"] == "delivered"
    settings.lead_webhook_secret = None
