from __future__ import annotations

from pydantic import BaseModel, Field


class MailProviderResponse(BaseModel):
    provider: str
    label: str
    connected: bool = False
    configured: bool
    authorize_path: str
    scopes: list[str]
    account_email: str | None = None
    connected_at: str | None = None


class MailIntegrationSummaryResponse(BaseModel):
    providers: list[MailProviderResponse]
    callback_ready: bool
    message: str


class MailAuthorizeResponse(BaseModel):
    provider: str
    authorize_url: str


class ExternalMailMessageResponse(BaseModel):
    id: str | None = None
    thread_id: str | None = None
    from_: str | None = None
    subject: str | None = None
    preview: str | None = None
    body: str | None = None
    html_body: str | None = None
    received_at: str | None = None
    web_link: str | None = None
    attachments: list[dict[str, object]] = Field(default_factory=list)


class MailMessagesResponse(BaseModel):
    provider: str | None = None
    account_email: str | None = None
    messages: list[ExternalMailMessageResponse]


class MailAttachmentSaveResponse(BaseModel):
    provider: str | None = None
    account_email: str | None = None
    message_id: str
    attachment_id: str
    already_saved: bool = False
    download: dict[str, object]


class MailReplyDraftRequest(BaseModel):
    thread_id: str | None = None
    instruction: str | None = Field(default=None, max_length=1000)
    existing_draft_body: str | None = Field(default=None, max_length=20000)
    include_app_context: bool = True


class MailReplyDraftResponse(BaseModel):
    subject: str
    body: str
    context_scope: list[str] = Field(default_factory=list)
    fallback_used: bool = False


class MailDraftRequest(BaseModel):
    draft_id: str | None = None
    to_email: str | None = None
    subject: str = Field(min_length=2, max_length=255)
    body: str = Field(min_length=2, max_length=20000)
    tone: str | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None


class MailDraftResponse(BaseModel):
    id: str
    to_email: str | None = None
    subject: str
    body: str
    tone: str | None = None
    status: str
    related_entity_type: str | None = None
    related_entity_id: int | None = None
    proposal_sheets: list[dict[str, str | None]] = Field(default_factory=list)
    download_attachments: list[dict[str, object]] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None


class MailDraftListResponse(BaseModel):
    drafts: list[MailDraftResponse]


class MailDraftDeleteResponse(BaseModel):
    id: str
    deleted: bool


class MailSignatureLogoResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    file_url: str
    app_url: str


class MailSignatureResponse(BaseModel):
    sign_off: str | None = None
    name: str | None = None
    title: str | None = None
    mls_id: str | None = None
    phone: str | None = None
    brokerage_label: str | None = None
    sender_email: str | None = None
    text_preview: str
    html_preview: str
    logo: MailSignatureLogoResponse | None = None


class MailSignatureUpdateRequest(BaseModel):
    sign_off: str | None = Field(default=None, max_length=255)
    name: str | None = Field(default=None, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    mls_id: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    brokerage_label: str | None = Field(default=None, max_length=255)
    clear_logo: bool = False


class MailSendResponse(BaseModel):
    draft: MailDraftResponse
    provider: str
    account_email: str | None = None
    external_id: str | None = None
    web_link: str | None = None


class ProposalCreateRequest(BaseModel):
    client_name: str | None = None
    to_email: str | None = None
    title: str = Field(default="Client financing proposal", min_length=2, max_length=255)
    variant: str = Field(default="buyer")
    home_price: float = Field(gt=0)
    down_payment: float = Field(ge=0)
    annual_rate_percent: float = Field(ge=0)
    term_years: int = Field(default=30, ge=1, le=40)
    annual_taxes: float = Field(default=0, ge=0)
    annual_insurance: float = Field(default=0, ge=0)
    monthly_pmi: float = Field(default=0, ge=0)
    monthly_hoa: float = Field(default=0, ge=0)
    fixed30_rate: float | None = Field(default=None, ge=0)
    arm5_rate: float | None = Field(default=None, ge=0)
    arm7_rate: float | None = Field(default=None, ge=0)
    arm10_rate: float | None = Field(default=None, ge=0)
    current_loan_balance: float | None = Field(default=None, ge=0)
    current_rate_percent: float | None = Field(default=None, ge=0)
    current_term_years: int | None = Field(default=None, ge=1, le=40)
    current_monthly_payment: float | None = Field(default=None, ge=0)


class ProposalCreateResponse(BaseModel):
    proposal_id: str
    file_name: str
    variant: str
    summary: str
    draft_id: str | None = None
    download_url: str
    pdf_download_url: str


class CalendarEventResponse(BaseModel):
    id: str | None = None
    title: str | None = None
    starts_at: str | None = None
    ends_at: str | None = None
    location: str | None = None
    web_link: str | None = None


class CalendarEventsResponse(BaseModel):
    provider: str | None = None
    account_email: str | None = None
    events: list[CalendarEventResponse]


class CalendarEventCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    starts_at: str
    ends_at: str | None = None
    description: str | None = None
    location: str | None = None


class CalendarEventCreateResponse(BaseModel):
    provider: str
    account_email: str | None = None
    event: CalendarEventResponse


class CalendarEventDeleteResponse(BaseModel):
    id: str
    deleted: bool
    provider: str | None = None


class SmsProviderResponse(BaseModel):
    id: str
    label: str
    configured: bool
    can_send: bool


class SmsIntegrationSummaryResponse(BaseModel):
    selected_provider: str
    providers: list[SmsProviderResponse]
    message: str


class SmsSendRequest(BaseModel):
    to_phone: str = Field(min_length=7, max_length=32)
    body: str = Field(min_length=2, max_length=1600)
    provider: str | None = None
    lead_id: int | None = None


class SmsSendResponse(BaseModel):
    provider: str
    status: str
    external_id: str
    to_phone: str
    body: str
    created_at: str
    lead_id: int | None = None


class SmsInboundSyncRequest(BaseModel):
    from_phone: str = Field(min_length=7, max_length=32)
    body: str = Field(min_length=1, max_length=1600)
    to_phone: str | None = None
    provider: str | None = None
    external_id: str | None = None
    lead_id: int | None = None
