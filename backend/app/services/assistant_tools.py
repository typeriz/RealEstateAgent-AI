from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from pydantic import ValidationError
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings
from app.db import create_lead_interaction, create_task, get_all_tasks, get_lead_by_id, update_lead, update_task, create_lead_note, search_lead_notes
from app.db.tasks_dao import get_task_by_id
from app.models.assistant_calendar_event import AssistantCalendarEvent
from app.models.lead import Lead
from app.models.listing import Listing
from app.schemas.assistant import AppointmentType
from app.schemas.listings import ListingStatus
from app.schemas.leads import LeadReplyRequest
from app.schemas.tasks import TaskPriority, TaskStatus
from app.services.assistant_crm_updates import (
    append_lead_note_from_chat,
    assign_lead_owner_from_chat,
    update_lead_fields_from_chat,
    update_lead_stage_from_chat,
    update_lead_tags_from_chat,
)
from app.services.assistant_auto_mode import (
    execution_label,
    get_action_policy,
    normalize_auto_mode,
    should_auto_execute,
)
from app.services.assistant_learning import can_auto_execute_with_learning
from app.services.assistant_page_review import review_current_page
from app.services.assistant_lead_creation import create_lead_from_assistant_action
from app.services.assistant_download_review import review_managed_download
from app.services.california_real_estate_kb import (
    serialize_ca_real_estate_kb_match,
)
from app.services.california_real_estate_research import (
    build_california_real_estate_research_response,
    serialize_web_research_source,
)
from app.services.downloads import (
    attach_download_to_draft,
    get_managed_download,
    list_managed_downloads,
    search_managed_downloads,
    serialize_managed_download,
)
from app.services.gaussian_splat_processors import get_walkthrough_processor_health
from app.services.walkthroughs import (
    attach_walkthrough_to_listing_or_lead,
    build_walkthrough_marketing_copy,
    create_walkthrough_processing_job,
    create_walkthrough_share_link,
    get_walkthrough,
    list_property_walkthroughs,
    serialize_walkthrough,
    serialize_walkthrough_asset,
)
from app.services.document_intelligence import (
    analyze_document_intelligence,
    serialize_document_intelligence,
)
from app.services.document_kb_comparison import (
    analyze_document_against_ca_real_estate_kb,
    serialize_document_kb_comparison,
)
from app.services.document_task_persistence import (
    DocumentTaskOrigin,
    DocumentTaskPersistenceError,
    persist_document_task,
)
from app.services.deal_timeline import build_deal_timeline_answer, compute_deal_timeline, serialize_deal_timeline
from app.services.finance_workspace import (
    calculate_dti,
    calculate_ltv,
    create_proposal_sheet,
    estimate_closing_costs,
    estimate_mortgage_scenario,
    link_proposal_sheet_to_draft,
)
from app.services.generator import generate_lead_reply
from app.services.lead_scoring import normalize_preferences
from app.services.lead_communications import resolve_lead_for_message, send_lead_message
from app.services.mail_integrations import create_calendar_event, fetch_calendar_events, fetch_messages, save_email_draft, send_email_draft
from app.services.policy_lab import (
    get_active_policy_runtime,
    policy_blocks_tool,
    policy_requires_confirmation,
)
from app.services.transaction_coordinator import (
    build_transaction_coordinator_answer,
    compute_transaction_coordinator_snapshot,
    serialize_transaction_coordinator_snapshot,
)


ActionStatus = Literal["completed", "pending_confirmation", "failed"]

try:
    ASSISTANT_TOOLS_LOCAL_TZ = ZoneInfo(settings.app_timezone)
except ZoneInfoNotFoundError:
    ASSISTANT_TOOLS_LOCAL_TZ = timezone.utc


class ToolExecutionResult(BaseModel):
    tool_name: str
    title: str
    description: str
    status: ActionStatus
    requires_confirmation: bool = False
    route: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    result_payload: dict[str, Any] = Field(default_factory=dict)


class EmptyToolInput(BaseModel):
    pass


class GetDocumentContentToolInput(BaseModel):
    document_id: str
    page_number: int | None = None
    chunk_index: int = Field(default=0, ge=0)
    chunk_size: int = Field(default=4000, ge=500, le=12000)


class CompareDocumentToKnowledgeBaseToolInput(BaseModel):
    document_id: str
    query: str = Field(min_length=2)
    top_k: int = Field(default=8, ge=2, le=10)
    max_concepts: int = Field(default=6, ge=3, le=8)


class AnalyzeDocumentIntelligenceToolInput(BaseModel):
    document_id: str
    query: str = Field(min_length=2)


class GetDealTimelineToolInput(BaseModel):
    lead_id: int | None = None
    include_completed: bool = True


class GetTransactionCoordinatorSnapshotToolInput(BaseModel):
    lead_id: int | None = None


class ListDownloadsToolInput(BaseModel):
    limit: int = Field(default=12, ge=1, le=50)
    category: str | None = None
    source_label: str | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None
    created_since: datetime | None = None
    created_before: datetime | None = None
    sort: Literal["newest", "oldest"] = "newest"


class SearchDownloadsToolInput(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=12, ge=1, le=50)
    category: str | None = None
    source_label: str | None = None


class GetLatestDownloadToolInput(BaseModel):
    category: str | None = None
    source_label: str | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None


class GetDownloadMetadataToolInput(BaseModel):
    download_id: str


class AttachDownloadToEmailToolInput(BaseModel):
    download_id: str | None = None
    query: str | None = None
    category: str | None = None
    source_label: str | None = None
    draft_id: str | None = None
    to_email: str | None = None
    subject: str | None = None
    body: str | None = None


class ReviewManagedDownloadToolInput(BaseModel):
    query: str = Field(min_length=2)
    reference: str | None = None
    download_id: str | None = None
    mode: Literal["auto", "summary", "compare"] = "auto"
    category_hint: str | None = None


class ListWalkthroughsToolInput(BaseModel):
    limit: int = Field(default=10, ge=1, le=25)
    listing_id: int | None = None
    lead_id: int | None = None
    status: str | None = None


class GetWalkthroughStatusToolInput(BaseModel):
    walkthrough_id: str


class GetWalkthroughAssetsToolInput(BaseModel):
    walkthrough_id: str


class GetWalkthroughProcessorHealthToolInput(BaseModel):
    pass


class CreateWalkthroughProcessingJobToolInput(BaseModel):
    walkthrough_id: str


class AttachWalkthroughToListingToolInput(BaseModel):
    walkthrough_id: str
    listing_id: int | None = None
    lead_id: int | None = None


class GenerateWalkthroughMarketingCopyToolInput(BaseModel):
    walkthrough_id: str
    channel: Literal["listing", "email", "social"] = "listing"


class CreateWalkthroughShareLinkToolInput(BaseModel):
    walkthrough_id: str
    expires_in_hours: int = Field(default=168, ge=1, le=24 * 30)


class ReviewCurrentPageToolInput(BaseModel):
    query: str | None = None


class NavigationToolInput(BaseModel):
    route: str
    label: str | None = None
    workflow: dict[str, Any] | None = None


class ListTasksToolInput(BaseModel):
    due_today: bool = False
    due_since: datetime | None = None
    due_before: datetime | None = None
    status: TaskStatus | None = None


class ListRecentLeadsToolInput(BaseModel):
    window: Literal["today", "recent"] = "today"
    limit: int = Field(default=10, ge=1, le=25)


class CreateTaskToolInput(BaseModel):
    title: str = Field(min_length=2)
    due_date: datetime | None = None
    priority: TaskPriority = "medium"
    notes: str | None = None
    lead_reference: str | None = None
    related_entity_type: Literal["listing", "lead", "pipeline"] | None = None
    related_entity_id: int | None = None
    source_document_id: str | None = None
    source_document_name: str | None = None
    source_finding_type: str | None = None
    source_finding_key: str | None = None
    require_due_date: bool = False


class UpdateTaskToolInput(BaseModel):
    task_id: int
    title: str | None = Field(default=None, min_length=2)
    due_date: datetime | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    notes: str | None = None


class CompleteTaskToolInput(BaseModel):
    task_id: int


class ProposeAppointmentSlotsInput(BaseModel):
    lead_reference: str | None = None
    appointment_type: AppointmentType = "showing"
    title: str = Field(min_length=2)
    slots: list[dict[str, str]] = Field(min_length=1)  # [{"start": ISO, "end": ISO}]
    description: str | None = None

class ConfirmAppointmentInput(BaseModel):
    event_id: str
    selected_slot_index: int = 0

class CalendarEventToolInput(BaseModel):
    lead_reference: str | None = None
    title: str = Field(min_length=2)
    starts_at: datetime
    ends_at: datetime
    description: str | None = None
    location: str | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None


class UpdateCalendarEventToolInput(BaseModel):
    event_id: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    title: str | None = None
    description: str | None = None
    location: str | None = None


class CancelCalendarEventToolInput(BaseModel):
    event_id: str


class DeleteTaskToolInput(BaseModel):
    task_id: int


class ConfirmPendingActionInput(BaseModel):
    action_id: str


class CancelPendingActionInput(BaseModel):
    action_id: str


class UpdatePendingActionInput(BaseModel):
    action_id: str
    updates: dict[str, Any]


class SendSmsToolInput(BaseModel):
    lead_reference: str | None = None
    body: str = Field(min_length=2)
    provider: str | None = None


class SendLeadMessageToolInput(BaseModel):
    lead_reference: str | None = None
    lead_id: int | None = None
    channel: Literal["sms", "email"]
    body: str = Field(min_length=2)
    subject: str | None = None
    provider: str | None = None


class CompleteLeadTaskToolInput(BaseModel):
    lead_reference: str | None = None
    task_title: str | None = None


class RescheduleLeadEventToolInput(BaseModel):
    lead_reference: str | None = None
    title: str = Field(min_length=2)
    starts_at: datetime


class DraftEmailToolInput(BaseModel):
    to_email: str | None = None
    subject: str = Field(min_length=2)
    body: str = Field(min_length=4)
    tone: str | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None


class SendEmailToolInput(BaseModel):
    to_email: str
    subject: str = Field(min_length=2)
    body: str = Field(min_length=4)
    tone: str | None = None


class CreateListingToolInput(BaseModel):
    address: str = Field(min_length=5)
    price: int = Field(gt=0)
    property_type: str = Field(default="Single-family home")
    bedrooms: int = Field(default=3, ge=0)
    bathrooms: float = Field(default=2, ge=0)
    square_feet: int = Field(default=2000, ge=100)
    city: str = Field(min_length=2)
    neighborhood: str = Field(default="Market area")
    description: str | None = None
    notes: str | None = None
    lot_size_sqft: int | None = Field(default=None, ge=100)
    hoa_information: str = Field(default="Not provided")
    tone: str = Field(default="modern, confident, warm")
    related_entity_type: str | None = None
    related_entity_id: int | None = None


class SummarizeLeadToolInput(BaseModel):
    lead_id: int | None = None


class CreateLeadFollowupToolInput(BaseModel):
    lead_id: int | None = None
    tone: str = "warm"


class CreateLeadToolInput(BaseModel):
    full_name: str = Field(min_length=2)
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    lead_type: str | None = None
    notes: str | None = None
    tags: list[str] = Field(default_factory=list)
    preferred_contact_method: str | None = None
    timeline: str | None = None
    budget: int | None = Field(default=None, ge=0)


class UpdateLeadToolInput(BaseModel):
    lead_reference: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    lead_type: str | None = None
    budget: int | None = Field(default=None, ge=0)
    timeline: str | None = None


class AppendLeadNoteToolInput(BaseModel):
    lead_reference: str | None = None
    note: str = Field(min_length=2)


class AssignLeadOwnerToolInput(BaseModel):
    lead_reference: str | None = None
    owner_name: str = Field(min_length=2)


class TagLeadToolInput(BaseModel):
    lead_reference: str | None = None
    tags: list[str] = Field(default_factory=list)


class UpdateLeadStageToolInput(BaseModel):
    lead_reference: str | None = None
    stage: str = Field(min_length=2)


class AttachNoteToContactToolInput(BaseModel):
    lead_id: int | None = None
    note: str = Field(min_length=2)


class SearchCRMIntelligenceToolInput(BaseModel):
    query: str = Field(min_length=1)


class SearchInboxMessagesToolInput(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=20)


class SearchCalendarEventsToolInput(BaseModel):
    query: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    limit: int = Field(default=10, ge=1, le=20)


class SearchCaliforniaRealEstateKnowledgeBaseToolInput(BaseModel):
    query: str = Field(min_length=2)
    top_k: int = Field(default=5, ge=1, le=8)


class SearchLeadNotesToolInput(BaseModel):
    query: str = Field(min_length=1)
    lead_id: int | None = None


class SearchPropertiesToolInput(BaseModel):
    query: str = Field(min_length=1)


class MortgageScenarioToolInput(BaseModel):
    home_price: float = Field(gt=0)
    down_payment: float = Field(ge=0)
    annual_rate_percent: float = Field(ge=0)
    term_years: int = Field(default=30, ge=1, le=40)
    annual_taxes: float = Field(default=0, ge=0)
    annual_insurance: float = Field(default=0, ge=0)
    monthly_pmi: float = Field(default=0, ge=0)
    monthly_hoa: float = Field(default=0, ge=0)
    scenario_label: str | None = None
    scenario_type: Literal["fixed", "arm"] | None = None
    arm_note: str | None = None


class MortgageComparisonScenarioInput(BaseModel):
    label: str
    annual_rate_percent: float = Field(ge=0)
    term_years: int = Field(default=30, ge=1, le=40)
    scenario_type: Literal["fixed", "arm"] = "fixed"
    arm_note: str | None = None


class MortgageScenarioBatchToolInput(MortgageScenarioToolInput):
    comparison_scenarios: list[MortgageComparisonScenarioInput] = Field(default_factory=list)


class AffordabilityToolInput(BaseModel):
    gross_monthly_income: float = Field(gt=0)
    monthly_debt_payments: float = Field(default=0, ge=0)
    proposed_housing_payment: float = Field(default=0, ge=0)


class LtvToolInput(BaseModel):
    property_value: float = Field(gt=0)
    loan_amount: float = Field(ge=0)


class ClosingCostToolInput(BaseModel):
    loan_amount: float = Field(gt=0)
    low_percent: float = Field(default=2, ge=0)
    high_percent: float = Field(default=5, ge=0)


class ProposalSpreadsheetToolInput(MortgageScenarioToolInput):
    client_name: str | None = None
    to_email: str | None = None
    title: str = Field(default="Mortgage proposal")
    variant: Literal["buyer", "agent", "refinance"] = "buyer"
    fixed30_rate: float | None = Field(default=None, ge=0)
    arm5_rate: float | None = Field(default=None, ge=0)
    arm7_rate: float | None = Field(default=None, ge=0)
    arm10_rate: float | None = Field(default=None, ge=0)
    current_loan_balance: float | None = Field(default=None, ge=0)
    current_rate_percent: float | None = Field(default=None, ge=0)
    current_term_years: int | None = Field(default=None, ge=1, le=40)
    current_monthly_payment: float | None = Field(default=None, ge=0)


class SendProposalEmailToolInput(ProposalSpreadsheetToolInput):
    to_email: str


ToolHandler = Callable[[Session, BaseModel, dict[str, Any]], ToolExecutionResult]


@dataclass
class ToolDefinition:
    name: str
    input_model: type[BaseModel]
    handler: ToolHandler
    requires_confirmation: bool = False


def normalize_route(route: str) -> str:
    if not route.startswith("/"):
        route = f"/{route}"
    allowed_roots = {"/", "/dashboard", "/workspace", "/leads", "/pipeline", "/tasks", "/mls", "/calendar", "/mail", "/listings", "/notifications", "/automation", "/finance", "/downloads", "/settings"}
    for root in sorted(allowed_roots, key=len, reverse=True):
        if route == root or route.startswith(f"{root}/") or route.startswith(f"{root}?"):
            return route
    return "/dashboard"


def _default_related_entity(context: dict[str, Any]) -> tuple[str, int | None]:
    entity_type = context.get("entity_type")
    entity_id = context.get("entity_id")
    if entity_type in {"listing", "lead", "pipeline"}:
        return str(entity_type), int(entity_id) if entity_id is not None else None
    return "lead", None


def _calendar_route(event_id: str) -> str:
    return f"/calendar?event={event_id}"


def _mail_route(draft_id: str) -> str:
    return f"/mail?draft={draft_id}"


def _downloads_route(download_id: str | None = None, *, preview: bool = False) -> str:
    if not download_id:
        return "/downloads"
    route = f"/downloads?download={download_id}"
    if preview:
        route += "&preview=1"
    return route


def _lead_route(lead_id: int) -> str:
    return f"/leads/{lead_id}"


def _task_route(task_id: int) -> str:
    return f"/tasks?task={task_id}"


def _proposal_download_path(proposal_id: str) -> str:
    return f"/api/integrations/mail/proposals/{proposal_id}/download"


def _handle_navigate(_: Session, payload: NavigationToolInput, __: dict[str, Any]) -> ToolExecutionResult:
    route = normalize_route(payload.route)
    result_payload: dict[str, Any] = {"route": route}
    if payload.workflow:
        workflow = dict(payload.workflow)
        if workflow.get("type") == "workspace.studio" and workflow.get("listing_id"):
            listing = _.query(Listing).filter(Listing.id == int(workflow["listing_id"])).first()
            if listing:
                listing_copy = listing.mls_description or listing.description or ""
                workflow = {
                    **workflow,
                    "address": listing.address,
                    "city": listing.city,
                    "neighborhood": listing.neighborhood,
                    "price": listing.price,
                    "property_type": listing.property_type,
                    "hoa_information": getattr(listing, "hoa_information", "") or "No HOA details added",
                    "tone": getattr(listing, "tone", "") or "modern, confident, warm",
                    "broker_notes": getattr(listing, "notes", "") or "",
                    "bedrooms": listing.bedrooms,
                    "bathrooms": listing.bathrooms,
                    "square_feet": listing.square_feet,
                    "lot_size_sqft": getattr(listing, "lot_size_sqft", None),
                    "draft": {
                        "headline": f"{listing.address} | {listing.city}",
                        "mls_description": listing_copy,
                        "zillow_description": getattr(listing, "social_version", None) or listing_copy,
                        "redfin_description": getattr(listing, "luxury_version", None) or listing_copy,
                        "social_version": getattr(listing, "social_version", None) or listing_copy,
                        "luxury_version": getattr(listing, "luxury_version", None) or "",
                        "features": list(getattr(listing, "features", []) or []),
                        "upgrades": list(getattr(listing, "upgrades", []) or []),
                        "neighborhood_highlights": list(getattr(listing, "neighborhood_highlights", []) or []),
                        "confidence_summary": "Loaded from the current listing record. Review facts and copy before publishing.",
                        "image_urls": list(getattr(listing, "gallery_images", []) or []),
                        "verification_checklist": [
                            "Verify price, HOA details, and inventory status before publishing.",
                            "Confirm bedroom, bathroom, square footage, and lot size facts.",
                            "Review MLS, Zillow, and Redfin copy for portal-specific compliance.",
                        ],
                    },
                }
        result_payload["workflow"] = workflow
    return ToolExecutionResult(
        tool_name="navigateToRoute",
        title=payload.label or f"Navigating to {route}",
        description=f"Opening {route}.",
        status="completed",
        route=route,
        result_payload=result_payload,
    )


def _handle_list_tasks(db: Session, payload: ListTasksToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    owner_user_id = context.get("user_id") if str(context.get("user_role") or "") == "agent" else None
    tasks = get_all_tasks(db, team_id=context.get("team_id"), owner_user_id=owner_user_id)
    now = datetime.now(timezone.utc)
    items = []
    for task in tasks:
        due = task.due_date if task.due_date.tzinfo else task.due_date.replace(tzinfo=timezone.utc)
        if payload.due_today and due.date() != now.date():
            continue
        if payload.due_since and due < (payload.due_since if payload.due_since.tzinfo else payload.due_since.replace(tzinfo=timezone.utc)):
            continue
        if payload.due_before and due >= (payload.due_before if payload.due_before.tzinfo else payload.due_before.replace(tzinfo=timezone.utc)):
            continue
        if payload.status and task.status != payload.status:
            continue
        items.append({"id": task.id, "title": task.title, "due_date": due.isoformat(), "priority": task.priority, "status": task.status})
    label = "today" if payload.due_today else "selected window" if payload.due_since or payload.due_before else "matching"
    return ToolExecutionResult(
        tool_name="listTasks",
        title=f"Tasks for {label}",
        description=f"Found {len(items)} tasks.",
        status="completed",
        route="/tasks",
        result_payload={
            "items": items,
            "due_since": payload.due_since.isoformat() if payload.due_since else None,
            "due_before": payload.due_before.isoformat() if payload.due_before else None,
        },
    )


def _handle_create_task(db: Session, payload: CreateTaskToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    related_entity_type, related_entity_id = _default_related_entity(context)
    if payload.lead_reference:
        try:
            lead = resolve_lead_for_message(db, lead_reference=payload.lead_reference, context=context, fallback_message=payload.lead_reference)
            related_entity_type = "lead"
            related_entity_id = lead.id
        except HTTPException:
            # If there is no active lead context, treat unresolved names as generic task text
            # instead of blocking simple reminders like "call John tomorrow".
            if context.get("entity_type") == "lead" or str(payload.lead_reference).strip().lower() in {"__context__", "this lead", "current lead"}:
                raise
            related_entity_id = None
    resolved_related_type = payload.related_entity_type or related_entity_type
    resolved_related_id = payload.related_entity_id if payload.related_entity_id is not None else related_entity_id
    if payload.source_document_id and payload.source_finding_type and payload.source_finding_key:
        try:
            task, created = persist_document_task(
                db,
                team_id=context.get("team_id"),
                owner_user_id=context.get("user_id"),
                title=payload.title,
                due_date=payload.due_date,
                priority=payload.priority,
                notes=payload.notes,
                related_entity_type=resolved_related_type or "lead",
                related_entity_id=resolved_related_id,
                origin=DocumentTaskOrigin(
                    document_id=payload.source_document_id,
                    filename=payload.source_document_name or "document.pdf",
                    finding_type=payload.source_finding_type,  # type: ignore[arg-type]
                    finding_key=payload.source_finding_key,
                    require_due_date=payload.require_due_date,
                ),
            )
            db.flush()
            db.refresh(task)
        except DocumentTaskPersistenceError as exc:
            return ToolExecutionResult(
                tool_name="createTask",
                title="Task creation failed",
                description=str(exc),
                status="failed",
                result_payload={"error": str(exc)},
            )
        if not created:
            return ToolExecutionResult(
                tool_name="createTask",
                title="Task already exists",
                description=f"{task.title} is already tracked from this document finding.",
                status="completed",
                route=_task_route(task.id),
                entity_type="task",
                entity_id=str(task.id),
                result_payload={
                    "task_id": task.id,
                    "title": task.title,
                    "due_date": task.due_date.isoformat(),
                    "duplicate_prevented": True,
                    "workflow": {"type": "task.edit", "task_id": task.id},
                },
            )
    else:
        task = create_task(
            db,
            {
                "team_id": context.get("team_id"),
                "owner_user_id": context.get("user_id"),
                "title": payload.title,
                "due_date": payload.due_date or datetime.now(timezone.utc) + timedelta(hours=24),
                "priority": payload.priority,
                "status": "open",
                "related_entity_type": resolved_related_type,
                "related_entity_id": resolved_related_id,
                "notes": payload.notes,
                "origin_type": "assistant",
                "origin_id": context.get("session_id"),
                "origin_title": "Assistant task",
                "origin_action_path": "/command-center",
            },
        )
        if resolved_related_type == "lead" and resolved_related_id is not None:
            create_lead_interaction(
                db,
                {
                    "lead_id": resolved_related_id,
                    "interaction_type": "note",
                    "direction": "internal",
                    "channel": "note",
                    "content": f"Task created: {task.title}",
                    "interaction_metadata": {"task_id": task.id, "due_date": task.due_date.isoformat(), "priority": task.priority},
                },
            )
    return ToolExecutionResult(
        tool_name="createTask",
        title="Task created",
        description=f"{task.title} was added to your task queue.",
        status="completed",
        route=_task_route(task.id),
        entity_type="task",
        entity_id=str(task.id),
        result_payload={
            "task_id": task.id,
            "title": task.title,
            "due_date": task.due_date.isoformat(),
            "workflow": {"type": "task.edit", "task_id": task.id},
        },
    )


def _handle_update_task(db: Session, payload: UpdateTaskToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    existing = get_task_by_id(db, payload.task_id, team_id=context.get("team_id"))
    if existing is None:
        return ToolExecutionResult(tool_name="updateTask", title="Task update failed", description="Task not found.", status="failed")
    if str(context.get("user_role") or "") == "agent" and existing.owner_user_id not in {None, context.get("user_id")}:
        return ToolExecutionResult(tool_name="updateTask", title="Task update blocked", description="You do not have permission to update that task.", status="failed")
    task = update_task(db, payload.task_id, payload.model_dump(exclude_none=True))
    if task is None:
        return ToolExecutionResult(tool_name="updateTask", title="Task update failed", description="Task not found.", status="failed")
    if task.related_entity_type == "lead" and task.related_entity_id is not None and payload.status == "completed":
        create_lead_interaction(
            db,
            {
                "lead_id": task.related_entity_id,
                "interaction_type": "note",
                "direction": "internal",
                "channel": "note",
                "content": f"Task completed: {task.title}",
                "interaction_metadata": {"task_id": task.id},
            },
        )
    return ToolExecutionResult(
        tool_name="updateTask",
        title="Task updated",
        description=f"{task.title} has been updated.",
        status="completed",
        route=_task_route(task.id),
        entity_type="task",
        entity_id=str(task.id),
        result_payload={"task_id": task.id, "status": task.status, "workflow": {"type": "task.edit", "task_id": task.id}},
    )


def _handle_create_calendar_event(db: Session, payload: CalendarEventToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    related_entity_type, related_entity_id = _default_related_entity(context)
    if payload.lead_reference:
        try:
            lead = resolve_lead_for_message(db, lead_reference=payload.lead_reference, context=context, fallback_message=payload.lead_reference)
            related_entity_type = "lead"
            related_entity_id = lead.id
        except Exception:
            pass
    created = create_calendar_event(
        db,
        title=payload.title,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        description=payload.description,
        location=payload.location,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        related_entity_type=payload.related_entity_type or related_entity_type,
        related_entity_id=payload.related_entity_id if payload.related_entity_id is not None else related_entity_id,
    )
    event = created["event"]
    duplicate_prevented = bool(created.get("duplicate_prevented"))
    return ToolExecutionResult(
        tool_name="createCalendarEvent",
        title="Calendar event already exists" if duplicate_prevented else "Calendar event scheduled",
        description=(
            f"{event['title']} was already on the calendar, so I reused the existing event."
            if duplicate_prevented
            else f"{event['title']} is scheduled on the calendar."
        ),
        status="completed",
        route=_calendar_route(event["id"]),
        entity_type="calendar_event",
        entity_id=event["id"],
        result_payload={
            "event_id": event["id"],
            "starts_at": event["starts_at"],
            "ends_at": event["ends_at"],
            "duplicate_prevented": duplicate_prevented,
            "workflow": {"type": "calendar.event", "event_id": event["id"]},
        },
    )


def _handle_complete_task(db: Session, payload: CompleteTaskToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    existing = get_task_by_id(db, payload.task_id, team_id=context.get("team_id"))
    if existing is None:
        return ToolExecutionResult(tool_name="completeTask", title="Task completion failed", description="Task not found.", status="failed")

    if str(context.get("user_role") or "") == "agent" and existing.owner_user_id not in {None, context.get("user_id")}:
        return ToolExecutionResult(tool_name="completeTask", title="Action blocked", description="You do not have permission to complete this task.", status="failed")

    task = update_task(db, payload.task_id, {"status": "completed"})
    if task is None:
        return ToolExecutionResult(tool_name="completeTask", title="Task completion failed", description="Task not found.", status="failed")

    if task.related_entity_type == "lead" and task.related_entity_id is not None:
        create_lead_interaction(
            db,
            {
                "lead_id": task.related_entity_id,
                "interaction_type": "note",
                "direction": "internal",
                "channel": "note",
                "content": f"Task completed via Assistant: {task.title}",
                "interaction_metadata": {"task_id": task.id},
            },
        )
    return ToolExecutionResult(
        tool_name="completeTask",
        title="Task completed",
        description=f"Great work! {task.title} is marked as completed.",
        status="completed",
        route=_task_route(task.id),
        entity_type="task",
        entity_id=str(task.id),
        result_payload={"task_id": task.id, "status": "completed"},
    )


def _handle_update_calendar_event(db: Session, payload: UpdateCalendarEventToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    event = (
        db.query(AssistantCalendarEvent)
        .filter(AssistantCalendarEvent.id == payload.event_id, AssistantCalendarEvent.team_id == context.get("team_id"))
        .first()
    )
    if event is None:
        return ToolExecutionResult(tool_name="updateCalendarEvent", title="Calendar event update failed", description="Calendar event not found.", status="failed")

    if str(context.get("user_role") or "") == "agent" and event.user_id not in {None, context.get("user_id")}:
        return ToolExecutionResult(tool_name="updateCalendarEvent", title="Calendar event update blocked", description="You do not have permission to update that event.", status="failed")

    if payload.title is not None:
        event.title = payload.title
    if payload.starts_at is not None:
        event.starts_at = payload.starts_at
    if payload.ends_at is not None:
        event.ends_at = payload.ends_at
    if payload.description is not None:
        event.description = payload.description
    if payload.location is not None:
        event.location = payload.location
    db.commit()
    db.refresh(event)
    return ToolExecutionResult(
        tool_name="updateCalendarEvent",
        title="Calendar event updated",
        description=f"{event.title} has been updated.",
        status="completed",
        route=_calendar_route(event.id),
        entity_type="calendar_event",
        entity_id=event.id,
        result_payload={"event_id": event.id, "title": event.title, "starts_at": event.starts_at.isoformat(), "ends_at": event.ends_at.isoformat()},
    )


def _handle_cancel_calendar_event(db: Session, payload: CancelCalendarEventToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.services.booking_engine import cancel_appointment
    event = cancel_appointment(db, event_id=payload.event_id)
    if event is None:
        return ToolExecutionResult(tool_name="cancelCalendarEvent", title="Cancellation failed", description="Calendar event not found.", status="failed")

    return ToolExecutionResult(
        tool_name="cancelCalendarEvent",
        title="Event cancelled",
        description=f"Cancelled {event.title}.",
        status="completed",
        route="/calendar",
        entity_type="calendar_event",
        entity_id=event.id,
        result_payload={"event_id": event.id, "status": "cancelled"},
    )


def _handle_delete_task(db: Session, payload: DeleteTaskToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.models.task import Task
    task = db.query(Task).filter(Task.id == payload.task_id, Task.team_id == context.get("team_id")).first()
    if task is None:
        return ToolExecutionResult(tool_name="deleteTask", title="Deletion failed", description="Task not found.", status="failed")
    
    title = task.title
    db.delete(task)
    db.commit()
    
    return ToolExecutionResult(
        tool_name="deleteTask",
        title="Task deleted",
        description=f"Deleted {title}.",
        status="completed",
        route="/tasks",
        result_payload={"task_id": payload.task_id},
    )


def _handle_confirm_pending_action(db: Session, payload: ConfirmPendingActionInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.services.assistant import confirm_action
    result = confirm_action(db, session_id=context.get("session_id"), action_id=payload.action_id, user_id=context.get("user_id"), team_id=context.get("team_id"))
    if not result:
        return ToolExecutionResult(tool_name="confirmPendingAction", title="Confirmation failed", description="Action not found or already completed.", status="failed")
    
    return ToolExecutionResult(
        tool_name="confirmPendingAction",
        title=result.title,
        description=result.description,
        status="completed",
        route=result.route,
        entity_type=result.entity_type,
        entity_id=result.entity_id,
        result_payload=result.result_payload,
    )


def _handle_cancel_pending_action(db: Session, payload: CancelPendingActionInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.models.agent_learning import ActionFeedbackEvent, AgentActionOutcome
    from app.models.assistant_action import AssistantAction
    action = db.query(AssistantAction).filter(AssistantAction.id == payload.action_id, AssistantAction.session_id == context.get("session_id")).first()
    if not action:
        return ToolExecutionResult(tool_name="cancelPendingAction", title="Cancellation failed", description="Action not found.", status="failed")
    
    title = action.title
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
    
    return ToolExecutionResult(
        tool_name="cancelPendingAction",
        title="Action cancelled",
        description=f"Draft for '{title}' was removed.",
        status="completed",
        result_payload={"action_id": payload.action_id},
    )


def _handle_update_pending_action(db: Session, payload: UpdatePendingActionInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.models.assistant_action import AssistantAction
    action = db.query(AssistantAction).filter(AssistantAction.id == payload.action_id, AssistantAction.session_id == context.get("session_id")).first()
    if not action:
        return ToolExecutionResult(tool_name="updatePendingAction", title="Update failed", description="Action not found.", status="failed")
    
    current_payload = dict(action.input_payload or {})
    current_payload.update(payload.updates)
    action.input_payload = current_payload
    
    # Also update description to reflect changes if appropriate
    if "title" in payload.updates:
        action.title = f"Confirm {action.tool_name}: {payload.updates['title']}"
    
    db.commit()
    db.refresh(action)
    
    return ToolExecutionResult(
        tool_name="updatePendingAction",
        title="Draft updated",
        description=f"Updated the {action.tool_name} draft with your changes.",
        status="completed",
        result_payload={"action_id": action.id, "updated_payload": action.input_payload},
    )


def _handle_list_calendar_events(db: Session, _: EmptyToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    payload = fetch_calendar_events(db, limit=10, user_id=context.get("user_id"), team_id=context.get("team_id"))
    events = payload["events"]
    return ToolExecutionResult(
        tool_name="listCalendarEvents",
        title="Upcoming calendar events",
        description=f"Found {len(events)} assistant-managed calendar entries.",
        status="completed",
        route="/calendar",
        result_payload={"items": events},
    )


def _handle_draft_email(db: Session, payload: DraftEmailToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    draft = save_email_draft(
        db,
        draft_id=None,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        to_email=payload.to_email,
        subject=payload.subject,
        body=payload.body,
        tone=payload.tone,
        related_entity_type=payload.related_entity_type,
        related_entity_id=payload.related_entity_id,
    )
    return ToolExecutionResult(
        tool_name="draftEmail",
        title="Draft email ready",
        description=f"Prepared draft: {draft['subject']}",
        status="completed",
        route=_mail_route(draft["id"]),
        entity_type="email_draft",
        entity_id=draft["id"],
        result_payload={
            "draft_id": draft["id"],
            "subject": draft["subject"],
            "to_email": draft["to_email"],
            "body": draft["body"],
            "workflow": {"type": "mail.draft", "draft_id": draft["id"]},
        },
    )


def _handle_reply_to_email(db: Session, payload: DraftEmailToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = _handle_draft_email(db, payload, context)
    return result.model_copy(update={"tool_name": "replyToEmail", "title": "Reply draft ready"})


def _handle_send_email(db: Session, payload: SendEmailToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    draft = save_email_draft(
        db,
        draft_id=None,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        to_email=payload.to_email,
        subject=payload.subject,
        body=payload.body,
        tone=payload.tone,
        related_entity_type=payload.related_entity_type,
        related_entity_id=payload.related_entity_id,
    )
    sent = send_email_draft(db, draft["id"], user_id=context.get("user_id"))
    return ToolExecutionResult(
        tool_name="sendEmail",
        title="Email sent",
        description=f"Sent {draft['subject']} to {draft['to_email']}.",
        status="completed",
        route=_mail_route(draft["id"]),
        entity_type="email_draft",
        entity_id=draft["id"],
        result_payload={
            "draft_id": draft["id"],
            "provider": sent["provider"],
            "web_link": sent.get("web_link"),
            "workflow": {"type": "mail.draft", "draft_id": draft["id"]},
        },
    )


def _handle_send_sms(db: Session, payload: SendSmsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = resolve_lead_for_message(db, lead_reference=payload.lead_reference, context=context, fallback_message=payload.lead_reference)
    sent = send_lead_message(db, lead=lead, channel="sms", body=payload.body, context=context, provider=payload.provider)
    return ToolExecutionResult(
        tool_name="sendSms",
        title="SMS sent",
        description=f"Sent a text to {lead.lead_name}.",
        status="completed",
        route=sent["route"],
        entity_type="lead",
        entity_id=str(lead.id),
        result_payload=sent,
    )


def _handle_send_lead_message(db: Session, payload: SendLeadMessageToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = resolve_lead_for_message(
        db,
        lead_reference=payload.lead_reference,
        lead_id=payload.lead_id,
        context=context,
        fallback_message=payload.lead_reference,
    )
    sent = send_lead_message(
        db,
        lead=lead,
        channel=payload.channel,
        body=payload.body,
        subject=payload.subject,
        provider=payload.provider,
        context=context,
    )
    title = "SMS sent" if payload.channel == "sms" else "Email sent"
    description = f"Sent a {payload.channel} message to {lead.lead_name}."
    return ToolExecutionResult(
        tool_name="sendLeadMessage",
        title=title,
        description=description,
        status="completed",
        route=sent["route"],
        entity_type="lead",
        entity_id=str(lead.id),
        result_payload=sent,
    )


def _handle_complete_lead_task(db: Session, payload: CompleteLeadTaskToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = resolve_lead_for_message(db, lead_reference=payload.lead_reference, context=context, fallback_message=payload.lead_reference)
    tasks = [
        task
        for task in get_all_tasks(db, team_id=context.get("team_id"), owner_user_id=context.get("user_id") if str(context.get("user_role") or "") == "agent" else None)
        if task.related_entity_type == "lead" and task.related_entity_id == lead.id and task.status != "completed"
    ]
    if payload.task_title:
        needle = payload.task_title.lower()
        tasks = [task for task in tasks if needle in task.title.lower()]
    if not tasks:
        return ToolExecutionResult(tool_name="completeLeadTask", title="Task not found", description=f"I couldn't find an open task for {lead.lead_name}.", status="failed")
    task = tasks[0]
    task = update_task(db, task.id, {"status": "completed"})
    if task is None:
        return ToolExecutionResult(tool_name="completeLeadTask", title="Task update failed", description="Task not found.", status="failed")
    create_lead_interaction(
        db,
        {
            "lead_id": lead.id,
            "interaction_type": "note",
            "direction": "internal",
            "channel": "note",
            "content": f"Task completed: {task.title}",
            "interaction_metadata": {"task_id": task.id},
        },
    )
    return ToolExecutionResult(
        tool_name="completeLeadTask",
        title="Task completed",
        description=f"Marked {task.title} as complete.",
        status="completed",
        route=_task_route(task.id),
        entity_type="task",
        entity_id=str(task.id),
        result_payload={"task_id": task.id, "status": task.status},
    )


def _handle_reschedule_lead_event(db: Session, payload: RescheduleLeadEventToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = resolve_lead_for_message(db, lead_reference=payload.lead_reference, context=context, fallback_message=payload.lead_reference)
    query = db.query(AssistantCalendarEvent).filter(
        AssistantCalendarEvent.team_id == context.get("team_id"),
        AssistantCalendarEvent.related_entity_type == "lead",
        AssistantCalendarEvent.related_entity_id == lead.id,
    )
    if str(context.get("user_role") or "") == "agent":
        query = query.filter(AssistantCalendarEvent.user_id == context.get("user_id"))
    events = query.order_by(AssistantCalendarEvent.starts_at.asc()).all()
    needle = payload.title.lower()
    matching = [event for event in events if needle in event.title.lower()]
    if not matching:
        return ToolExecutionResult(tool_name="rescheduleLeadEvent", title="Calendar event not found", description=f"I couldn't find a matching event for {lead.lead_name}.", status="failed")
    event = matching[0]
    event.starts_at = payload.starts_at
    event.ends_at = payload.starts_at + timedelta(hours=1)
    db.commit()
    db.refresh(event)
    create_lead_interaction(
        db,
        {
            "lead_id": lead.id,
            "interaction_type": "note",
            "direction": "internal",
            "channel": "note",
            "content": f"Calendar event moved: {event.title}",
            "interaction_metadata": {"event_id": event.id, "starts_at": event.starts_at.isoformat()},
        },
    )
    return ToolExecutionResult(
        tool_name="rescheduleLeadEvent",
        title="Calendar event updated",
        description=f"Moved {event.title} to {event.starts_at.isoformat()}.",
        status="completed",
        route=_calendar_route(event.id),
        entity_type="calendar_event",
        entity_id=event.id,
        result_payload={"event_id": event.id, "starts_at": event.starts_at.isoformat(), "ends_at": event.ends_at.isoformat()},
    )


def _resolve_lead(db: Session, payload_id: int | None, context: dict[str, Any]) -> Lead | None:
    team_id = context.get("team_id")
    if payload_id is not None:
        return get_lead_by_id(db, payload_id, team_id=team_id)
    if context.get("entity_type") == "lead" and context.get("entity_id") is not None:
        return get_lead_by_id(db, int(context["entity_id"]), team_id=team_id)
    return None


def _default_recipient_email(db: Session, context: dict[str, Any]) -> str | None:
    lead = _resolve_lead(db, None, context)
    return lead.email if lead and lead.email else None


def _handle_summarize_lead(db: Session, payload: SummarizeLeadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = _resolve_lead(db, payload.lead_id, context)
    if lead is None:
        return ToolExecutionResult(tool_name="summarizeLead", title="Lead summary unavailable", description="No lead context was available.", status="failed")
    summary = (
        f"{lead.lead_name} is in {lead.status} stage"
        f"{f', interested in {lead.property_address}' if lead.property_address else ''}. "
        f"Source: {lead.source}. "
        f"{f'Budget ${lead.budget:,.0f}. ' if lead.budget else ''}"
        f"{lead.notes or 'No note is stored yet.'}"
    )
    return ToolExecutionResult(
        tool_name="summarizeLead",
        title=f"Lead summary for {lead.lead_name}",
        description=summary,
        status="completed",
        route=_lead_route(lead.id),
        entity_type="lead",
        entity_id=str(lead.id),
        result_payload={"lead_id": lead.id, "summary": summary},
    )


def _handle_create_lead_followup(db: Session, payload: CreateLeadFollowupToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = _resolve_lead(db, payload.lead_id, context)
    if lead is None:
        return ToolExecutionResult(tool_name="createLeadFollowup", title="Follow-up unavailable", description="No lead context was available.", status="failed")
    body = generate_lead_reply(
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
            preferences=normalize_preferences(lead.preferences),
            notes=lead.notes,
            next_follow_up_at=lead.next_follow_up_at,
        )
    )
    draft = save_email_draft(
        db,
        draft_id=None,
        user_id=context.get("user_id"),
        to_email=lead.email,
        subject=f"Follow-up for {lead.lead_name}",
        body=body,
        tone=payload.tone,
        related_entity_type="lead",
        related_entity_id=lead.id,
    )
    return ToolExecutionResult(
        tool_name="createLeadFollowup",
        title="Lead follow-up drafted",
        description=f"A follow-up draft for {lead.lead_name} is ready.",
        status="completed",
        route=_mail_route(draft["id"]),
        entity_type="email_draft",
        entity_id=draft["id"],
        result_payload={"draft_id": draft["id"], "lead_id": lead.id, "body": body, "workflow": {"type": "mail.draft", "draft_id": draft["id"]}},
    )


def _handle_create_lead(db: Session, payload: CreateLeadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = create_lead_from_assistant_action(db, payload=payload, context=context)
    if result.status == "created":
        return ToolExecutionResult(
            tool_name="createLead",
            title="Lead created",
            description=result.message,
            status="completed",
            route=result.route,
            entity_type="lead",
            entity_id=str(result.lead_id) if result.lead_id is not None else None,
                result_payload={
                    "lead": {
                        "id": result.lead_id,
                        "name": result.display_name,
                        "email": result.email,
                        "phone": result.phone,
                        "source": result.source,
                        "lead_type": result.lead_type,
                    },
                    "workflow_summary": result.workflow_summary,
                },
            )
    if result.status == "duplicate_found":
        return ToolExecutionResult(
            tool_name="createLead",
            title="Existing lead found",
            description=result.message,
            status="completed",
            route=result.route,
            entity_type="lead",
            entity_id=str(result.duplicate.lead_id) if result.duplicate and result.duplicate.lead_id is not None else None,
            result_payload={"duplicate": result.duplicate.model_dump() if result.duplicate else {}},
        )
    return ToolExecutionResult(
        tool_name="createLead",
        title="Lead creation blocked",
        description=result.message,
        status="failed",
        result_payload={},
    )


def _handle_update_lead(db: Session, payload: UpdateLeadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = update_lead_fields_from_chat(db, payload=payload, context=context, raw_message=payload.lead_reference or "")
    return ToolExecutionResult(
        tool_name="updateLead",
        title="Lead updated" if result.status == "completed" else "Lead update blocked",
        description=result.message,
        status="completed" if result.status == "completed" else "failed",
        route=result.route,
        entity_type="lead" if result.lead_id is not None else None,
        entity_id=str(result.lead_id) if result.lead_id is not None else None,
        result_payload={"changed_fields": result.changed_fields},
    )


def _handle_append_lead_note(db: Session, payload: AppendLeadNoteToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = append_lead_note_from_chat(db, payload=payload, context=context, raw_message="")
    return ToolExecutionResult(
        tool_name="appendLeadNote",
        title=result.status.title(),
        description=result.message,
        status="completed" if result.status == "completed" else "failed",
        route=result.route,
        entity_type="lead",
        entity_id=str(result.lead_id) if result.lead_id else None,
        result_payload=result.model_dump(),
    )


def _handle_search_lead_notes(db: Session, payload: SearchLeadNotesToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.models.lead_note import LeadNote
    query = db.query(LeadNote)
    if context.get("team_id") is not None:
        query = query.filter(LeadNote.team_id == context.get("team_id"))
    if payload.lead_id:
        query = query.filter(LeadNote.lead_id == payload.lead_id)
    
    needle = payload.query.lower().strip()
    notes = query.filter(LeadNote.content.ilike(f"%{needle}%")).all()
    
    items = []
    for note in notes:
        lead = db.query(Lead).filter(Lead.id == note.lead_id).first()
        items.append({
            "id": note.id,
            "lead_id": note.lead_id,
            "lead_name": lead.lead_name if lead else "Unknown",
            "content": note.content,
            "source": note.source,
            "created_at": note.created_at.isoformat(),
            "route": _lead_route(note.lead_id)
        })
    
    return ToolExecutionResult(
        tool_name="searchLeadNotes",
        title=f'Note search for "{payload.query}"',
        description=f"Found {len(items)} matching notes.",
        status="completed",
        result_payload={"items": items},
    )


def _handle_assign_lead_owner(db: Session, payload: AssignLeadOwnerToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = assign_lead_owner_from_chat(db, payload=payload, context=context, raw_message=f"{payload.lead_reference or ''} to {payload.owner_name}".strip())
    return ToolExecutionResult(
        tool_name="assignLeadOwner",
        title="Lead owner updated" if result.status == "completed" else "Lead assignment blocked",
        description=result.message,
        status="completed" if result.status == "completed" else "failed",
        route=result.route,
        entity_type="lead" if result.lead_id is not None else None,
        entity_id=str(result.lead_id) if result.lead_id is not None else None,
        result_payload={"changed_fields": result.changed_fields},
    )


def _handle_add_lead_tags(db: Session, payload: TagLeadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = update_lead_tags_from_chat(db, payload=payload, context=context, raw_message=f"{payload.lead_reference or ''} {' '.join(payload.tags)}".strip(), remove=False)
    return ToolExecutionResult(
        tool_name="addLeadTags",
        title="Lead tags updated" if result.status == "completed" else "Lead tags blocked",
        description=result.message,
        status="completed" if result.status == "completed" else "failed",
        route=result.route,
        entity_type="lead" if result.lead_id is not None else None,
        entity_id=str(result.lead_id) if result.lead_id is not None else None,
        result_payload={"changed_fields": result.changed_fields},
    )


def _handle_remove_lead_tags(db: Session, payload: TagLeadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = update_lead_tags_from_chat(db, payload=payload, context=context, raw_message=f"{payload.lead_reference or ''} {' '.join(payload.tags)}".strip(), remove=True)
    return ToolExecutionResult(
        tool_name="removeLeadTags",
        title="Lead tags updated" if result.status == "completed" else "Lead tags blocked",
        description=result.message,
        status="completed" if result.status == "completed" else "failed",
        route=result.route,
        entity_type="lead" if result.lead_id is not None else None,
        entity_id=str(result.lead_id) if result.lead_id is not None else None,
        result_payload={"changed_fields": result.changed_fields},
    )


def _handle_update_lead_stage(db: Session, payload: UpdateLeadStageToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = update_lead_stage_from_chat(db, payload=payload, context=context, raw_message=f"{payload.lead_reference or ''} {payload.stage}".strip())
    return ToolExecutionResult(
        tool_name="updateLeadStage",
        title="Lead stage updated" if result.status == "completed" else "Lead stage blocked",
        description=result.message,
        status="completed" if result.status == "completed" else "failed",
        route=result.route,
        entity_type="lead" if result.lead_id is not None else None,
        entity_id=str(result.lead_id) if result.lead_id is not None else None,
        result_payload={"changed_fields": result.changed_fields},
    )


def _handle_attach_note(db: Session, payload: AttachNoteToContactToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = _resolve_lead(db, payload.lead_id, context)
    if lead is None:
        return ToolExecutionResult(tool_name="attachNoteToContact", title="Note attach failed", description="No lead context was available.", status="failed")
    existing = lead.notes or ""
    separator = "\n\n" if existing.strip() else ""
    updated = update_lead(db, lead.id, {"notes": f"{existing}{separator}{payload.note}"})
    if updated is None:
        return ToolExecutionResult(tool_name="attachNoteToContact", title="Note attach failed", description="Lead update failed.", status="failed")
    create_lead_interaction(db, {"lead_id": lead.id, "interaction_type": "note", "content": payload.note})
    return ToolExecutionResult(
        tool_name="attachNoteToContact",
        title="Note attached to contact",
        description=f"Added note to {lead.lead_name}.",
        status="completed",
        route=_lead_route(lead.id),
        entity_type="lead",
        entity_id=str(lead.id),
        result_payload={"lead_id": lead.id, "note": payload.note},
    )


def _handle_search_crm_intelligence(db: Session, payload: SearchCRMIntelligenceToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.services.crm_search import search_crm_intelligence
    results = search_crm_intelligence(db, query=payload.query, team_id=context.get("team_id"))
    
    items = []
    for res in results:
        items.append({
            "id": res.lead_id,
            "name": res.lead_name,
            "status": res.status,
            "heat_score": res.heat_score,
            "explanation": res.explanation,
            "match_reasons": [m.model_dump() for m in res.match_reasons],
            "route": res.route
        })
        
    return ToolExecutionResult(
        tool_name="searchCRMIntelligence",
        title=f'Intelligence search for "{payload.query}"',
        description=f"Found {len(items)} matching leads with reasoning." if items else "No matching leads found.",
        status="completed",
        result_payload={"items": items},
    )


def _handle_list_recent_leads(db: Session, payload: ListRecentLeadsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    team_id = context.get("team_id")
    if team_id is None:
        return ToolExecutionResult(
            tool_name="listRecentLeads",
            title="Recent leads unavailable",
            description="No team context was available for the lead lookup.",
            status="failed",
        )

    now_utc = datetime.now(timezone.utc)
    if payload.window == "recent":
        cutoff = now_utc - timedelta(days=7)
        title = "Recent leads"
        empty_description = "No new leads arrived in the recent window."
    else:
        local_now = now_utc.astimezone(ASSISTANT_TOOLS_LOCAL_TZ)
        local_midnight = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff = local_midnight.astimezone(timezone.utc)
        title = "Today's new leads"
        empty_description = "No new leads arrived today."

    rows = (
        db.query(Lead)
        .filter(Lead.team_id == team_id, Lead.created_at >= cutoff)
        .order_by(Lead.created_at.desc(), Lead.id.desc())
        .limit(payload.limit)
        .all()
    )

    items: list[dict[str, Any]] = []
    for lead in rows:
        created_at = lead.created_at or now_utc
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        items.append(
            {
                "id": lead.id,
                "name": lead.lead_name,
                "stage": lead.status,
                "source": lead.source,
                "created_at": created_at.isoformat(),
                "route": f"/leads/{lead.id}",
            }
        )

    description = (
        f"Found {len(items)} new lead{'s' if len(items) != 1 else ''}."
        if items
        else empty_description
    )
    return ToolExecutionResult(
        tool_name="listRecentLeads",
        title=title,
        description=description,
        status="completed",
        route="/leads",
        result_payload={
            "items": items,
            "window": payload.window,
            "cutoff_at": cutoff.isoformat(),
        },
    )


def _handle_search_inbox_messages(db: Session, payload: SearchInboxMessagesToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    search = fetch_messages(
        db,
        limit=payload.limit,
        user_id=context.get("user_id"),
        search_query=payload.query,
    )
    items: list[dict[str, Any]] = []
    for message in search.get("messages", []):
        items.append(
            {
                "id": message.get("id"),
                "thread_id": message.get("thread_id"),
                "from": message.get("from"),
                "subject": message.get("subject"),
                "preview": message.get("preview"),
                "received_at": message.get("received_at"),
                "web_link": message.get("web_link"),
            }
        )
    provider = str(search.get("provider") or "mail")
    account_email = search.get("account_email")
    if items:
        top_match = items[0]
        sender = top_match.get("from") or "the inbox"
        subject = top_match.get("subject") or "No subject"
        description = f'Found {len(items)} inbox message{"s" if len(items) != 1 else ""}. Latest match: {sender} - {subject}.'
    else:
        description = f'No inbox messages matched "{payload.query}".'
    return ToolExecutionResult(
        tool_name="searchInboxMessages",
        title=f'Inbox search for "{payload.query}"',
        description=description,
        status="completed",
        route="/mail",
        result_payload={
            "items": items,
            "provider": provider,
            "account_email": account_email,
            "query": payload.query,
        },
    )


def _handle_search_calendar_events(db: Session, payload: SearchCalendarEventsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    search = fetch_calendar_events(
        db,
        limit=payload.limit,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        start_at=payload.start_at,
        end_at=payload.end_at,
        search_query=payload.query,
    )
    items = list(search.get("events", []))
    provider = str(search.get("provider") or "calendar")
    account_email = search.get("account_email")
    if items:
        top_match = items[0]
        title = top_match.get("title") or "Untitled event"
        starts_at = top_match.get("starts_at") or "unknown time"
        who = top_match.get("who")
        description = f'Found {len(items)} scheduled event{"s" if len(items) != 1 else ""}. Next: {title} at {starts_at}'
        if who:
            description += f" with {who}."
        else:
            description += "."
    else:
        scope = payload.query or "that calendar search"
        description = f'No scheduled events matched {scope!r}.'
    return ToolExecutionResult(
        tool_name="searchCalendarEvents",
        title="Calendar search",
        description=description,
        status="completed",
        route="/calendar",
        result_payload={
            "items": items,
            "provider": provider,
            "account_email": account_email,
            "query": payload.query,
            "start_at": payload.start_at.isoformat() if payload.start_at else None,
            "end_at": payload.end_at.isoformat() if payload.end_at else None,
        },
    )


def _handle_search_california_real_estate_knowledge_base(
    db: Session, payload: SearchCaliforniaRealEstateKnowledgeBaseToolInput, context: dict[str, Any]
) -> ToolExecutionResult:
    del db, context
    research = build_california_real_estate_research_response(payload.query, top_k=payload.top_k)
    matches = list(research.matches)
    return ToolExecutionResult(
        tool_name="searchCaliforniaRealEstateKnowledgeBase",
        title="California Real Estate Knowledge Base",
        description=(
            f"Found {len(matches)} knowledge-base matches and used web fallback."
            if research.fallback_mode in {"hybrid", "web"} and (matches or research.web_sources)
            else f"Found {len(matches)} grounded California real estate knowledge matches."
            if matches
            else "No confident California real estate knowledge base match was found."
        ),
        status="completed",
        result_payload={
            "type": "knowledge_base_search",
            "query": payload.query,
            "answer": research.answer,
            "items": [serialize_ca_real_estate_kb_match(match) for match in matches],
            "sources": [serialize_web_research_source(source) for source in research.web_sources],
            "fallback_mode": research.fallback_mode,
            "no_results": research.no_results,
        },
    )


def _handle_search_properties(db: Session, payload: SearchPropertiesToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    needle = payload.query.lower().strip()
    items = []
    query = db.query(Listing)
    if context.get("team_id") is not None:
        query = query.filter(Listing.team_id == context["team_id"])
    for listing in query.order_by(Listing.created_at.desc()).all():
        haystack = " ".join(filter(None, [listing.address, listing.city, listing.neighborhood, listing.description or ""])).lower()
        if needle in haystack:
            items.append({"id": listing.id, "address": listing.address, "route": f"/listings/{listing.id}"})
    return ToolExecutionResult(
        tool_name="searchProperties",
        title=f'Property search for "{payload.query}"',
        description=f"Found {len(items)} matching properties.",
        status="completed",
        route="/workspace",
        result_payload={"items": items},
    )


def _handle_calculate_mortgage(_: Session, payload: MortgageScenarioBatchToolInput, __: dict[str, Any]) -> ToolExecutionResult:
    def _calculate_variant(*, label: str, rate: float, term: int, scenario_type: str, arm_note: str | None) -> dict[str, Any]:
        variant_result = estimate_mortgage_scenario(
            home_price=payload.home_price,
            down_payment=payload.down_payment,
            annual_rate_percent=rate,
            term_years=term,
            annual_taxes=payload.annual_taxes,
            annual_insurance=payload.annual_insurance,
            monthly_pmi=payload.monthly_pmi,
            monthly_hoa=payload.monthly_hoa,
        )
        return {
            "label": label,
            "scenario_type": scenario_type,
            "annual_rate_percent": rate,
            "term_years": term,
            "loan_amount": variant_result["loan_amount"],
            "down_payment_percent": variant_result["down_payment_percent"],
            "total_monthly_payment": variant_result["total_monthly_payment"],
            "principal_and_interest": variant_result["principal_and_interest"],
            "taxes_and_insurance": float(variant_result.get("monthly_taxes", 0)) + float(variant_result.get("monthly_insurance", 0)),
            "monthly_taxes": variant_result.get("monthly_taxes", 0),
            "monthly_insurance": variant_result.get("monthly_insurance", 0),
            "monthly_pmi": float(payload.monthly_pmi),
            "monthly_hoa": float(payload.monthly_hoa),
            "arm_note": arm_note,
        }

    if payload.comparison_scenarios:
        scenarios = [
            _calculate_variant(
                label=item.label,
                rate=item.annual_rate_percent,
                term=item.term_years,
                scenario_type=item.scenario_type,
                arm_note=item.arm_note,
            )
            for item in payload.comparison_scenarios
        ]
        cheapest = min(scenarios, key=lambda item: float(item["total_monthly_payment"])) if scenarios else None
        description = "Compared multiple mortgage scenarios."
        if cheapest is not None:
            description = (
                f"Compared {len(scenarios)} scenarios. "
                f"Lowest estimated monthly payment is ${float(cheapest['total_monthly_payment']):,.0f} for {cheapest['label']}."
            )
        return ToolExecutionResult(
            tool_name="calculateMortgageScenario",
            title="Mortgage scenarios compared",
            description=description,
            status="completed",
            route="/finance",
            result_payload={
                "type": "finance_scenarios",
                "property_details": {
                    "home_price": payload.home_price,
                    "down_payment": payload.down_payment,
                    "down_payment_percent": ((payload.down_payment / payload.home_price) * 100) if payload.home_price else 0,
                },
                "scenarios": scenarios,
                "scenario_count": len(scenarios),
                "workflow": {
                    "type": "finance.mortgage",
                    "home_price": payload.home_price,
                    "down_payment": payload.down_payment,
                    "annual_rate_percent": payload.annual_rate_percent,
                    "term_years": payload.term_years,
                    "annual_taxes": payload.annual_taxes,
                    "annual_insurance": payload.annual_insurance,
                    "monthly_pmi": payload.monthly_pmi,
                    "monthly_hoa": payload.monthly_hoa,
                    "fixed30_rate": payload.annual_rate_percent,
                    "arm5_rate": max(payload.annual_rate_percent - 0.75, 0),
                    "arm7_rate": max(payload.annual_rate_percent - 0.55, 0),
                    "arm10_rate": max(payload.annual_rate_percent - 0.35, 0),
                },
            },
        )

    result = estimate_mortgage_scenario(
        home_price=payload.home_price,
        down_payment=payload.down_payment,
        annual_rate_percent=payload.annual_rate_percent,
        term_years=payload.term_years,
        annual_taxes=payload.annual_taxes,
        annual_insurance=payload.annual_insurance,
        monthly_pmi=payload.monthly_pmi,
        monthly_hoa=payload.monthly_hoa,
    )
    return ToolExecutionResult(
        tool_name="calculateMortgageScenario",
        title="Mortgage scenario calculated",
        description=f"Estimated total monthly payment is ${result['total_monthly_payment']:,.0f} on a ${result['loan_amount']:,.0f} loan.",
        status="completed",
        route="/finance",
        result_payload={
            **result,
            "scenario_label": payload.scenario_label or f"{payload.term_years}-Year Fixed",
            "scenario_type": payload.scenario_type or "fixed",
            "term_years": payload.term_years,
            "annual_rate_percent": payload.annual_rate_percent,
            "arm_note": payload.arm_note,
            "taxes_and_insurance": float(result.get("monthly_taxes", 0)) + float(result.get("monthly_insurance", 0)),
            "workflow": {
                "type": "finance.mortgage",
                "home_price": payload.home_price,
                "down_payment": payload.down_payment,
                "annual_rate_percent": payload.annual_rate_percent,
                "term_years": payload.term_years,
                "annual_taxes": payload.annual_taxes,
                "annual_insurance": payload.annual_insurance,
                "monthly_pmi": payload.monthly_pmi,
                "monthly_hoa": payload.monthly_hoa,
                "fixed30_rate": payload.annual_rate_percent,
                "arm5_rate": max(payload.annual_rate_percent - 0.75, 0),
                "arm7_rate": max(payload.annual_rate_percent - 0.55, 0),
                "arm10_rate": max(payload.annual_rate_percent - 0.35, 0),
            },
        },
    )


def _handle_calculate_affordability(_: Session, payload: AffordabilityToolInput, __: dict[str, Any]) -> ToolExecutionResult:
    result = calculate_dti(payload.gross_monthly_income, payload.monthly_debt_payments, payload.proposed_housing_payment)
    return ToolExecutionResult(
        tool_name="calculateAffordability",
        title="Affordability snapshot ready",
        description=f"Back-end DTI is {float(result['back_end_ratio']):.1f}% with a {float(result['front_end_ratio']):.1f}% housing ratio.",
        status="completed",
        route="/finance",
        result_payload={
            **result,
            "workflow": {
                "type": "finance.affordability",
                "gross_monthly_income": payload.gross_monthly_income,
                "monthly_debt_payments": payload.monthly_debt_payments,
                "proposed_housing_payment": payload.proposed_housing_payment,
            },
        },
    )


def _handle_calculate_ltv(_: Session, payload: LtvToolInput, __: dict[str, Any]) -> ToolExecutionResult:
    result = calculate_ltv(payload.property_value, payload.loan_amount)
    return ToolExecutionResult(
        tool_name="calculateLtv",
        title="LTV calculated",
        description=f"LTV is {float(result['ltv']):.1f}%. {result['band']}",
        status="completed",
        route="/finance",
        result_payload={
            **result,
            "workflow": {
                "type": "finance.ltv",
                "property_value": payload.property_value,
                "loan_amount": payload.loan_amount,
            },
        },
    )


def _handle_estimate_closing_costs(_: Session, payload: ClosingCostToolInput, __: dict[str, Any]) -> ToolExecutionResult:
    result = estimate_closing_costs(payload.loan_amount, payload.low_percent, payload.high_percent)
    return ToolExecutionResult(
        tool_name="estimateClosingCosts",
        title="Closing cost estimate ready",
        description=f"Estimated closing costs range from ${result['low']:,.0f} to ${result['high']:,.0f}.",
        status="completed",
        route="/finance",
        result_payload={
            **result,
            "workflow": {
                "type": "finance.closing",
                "loan_amount": payload.loan_amount,
                "low_percent": payload.low_percent,
                "high_percent": payload.high_percent,
            },
        },
    )


def _handle_create_proposal_spreadsheet(db: Session, payload: ProposalSpreadsheetToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    recipient_email = payload.to_email or _default_recipient_email(db, context)
    greeting_name = payload.client_name or "there"
    proposal = create_proposal_sheet(
        db,
        title=payload.title,
        client_name=payload.client_name,
        recipient_email=recipient_email,
        variant=payload.variant,
        home_price=payload.home_price,
        down_payment=payload.down_payment,
        annual_rate_percent=payload.annual_rate_percent,
        term_years=payload.term_years,
        annual_taxes=payload.annual_taxes,
        annual_insurance=payload.annual_insurance,
        monthly_pmi=payload.monthly_pmi,
        monthly_hoa=payload.monthly_hoa,
        fixed30_rate=payload.fixed30_rate,
        arm5_rate=payload.arm5_rate,
        arm7_rate=payload.arm7_rate,
        arm10_rate=payload.arm10_rate,
        current_loan_balance=payload.current_loan_balance,
        current_rate_percent=payload.current_rate_percent,
        current_term_years=payload.current_term_years,
        current_monthly_payment=payload.current_monthly_payment,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    draft = save_email_draft(
        db,
        draft_id=None,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        to_email=recipient_email,
        subject=f"{payload.title} proposal",
        body=(
            f"Hi {greeting_name},\n\n"
            f"I prepared a financing proposal for review. The proposal sheet is attached and includes the monthly payment snapshot plus 30-year fixed and ARM comparisons.\n\n"
            "Let me know if you want me to revise the structure or run a second scenario.\n"
        ).strip(),
        tone="professional and concise",
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    link_proposal_sheet_to_draft(db, proposal.proposal_id, draft["id"])
    if proposal.pdf_download_id:
        attach_download_to_draft(
            db,
            draft_id=draft["id"],
            download_id=proposal.pdf_download_id,
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
        )
    return ToolExecutionResult(
        tool_name="createProposalSpreadsheet",
        title="Proposal spreadsheet ready",
        description=proposal.summary,
        status="completed",
        route=_mail_route(draft["id"]),
        entity_type="email_draft",
        entity_id=draft["id"],
        result_payload={
            "draft_id": draft["id"],
            "proposal_sheet_id": proposal.proposal_id,
            "file_name": proposal.file_name,
            "download_url": _proposal_download_path(proposal.proposal_id),
            "managed_download_id": proposal.workbook_download_id,
            "pdf_download_id": proposal.pdf_download_id,
            "downloads_route": _downloads_route(proposal.workbook_download_id),
            "variant": payload.variant,
            "workflow": {"type": "mail.draft", "draft_id": draft["id"]},
        },
    )


def _handle_send_proposal_email(db: Session, payload: SendProposalEmailToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    recipient_email = payload.to_email or _default_recipient_email(db, context)
    greeting_name = payload.client_name or "there"
    proposal = create_proposal_sheet(
        db,
        title=payload.title,
        client_name=payload.client_name,
        recipient_email=recipient_email,
        variant=payload.variant,
        home_price=payload.home_price,
        down_payment=payload.down_payment,
        annual_rate_percent=payload.annual_rate_percent,
        term_years=payload.term_years,
        annual_taxes=payload.annual_taxes,
        annual_insurance=payload.annual_insurance,
        monthly_pmi=payload.monthly_pmi,
        monthly_hoa=payload.monthly_hoa,
        fixed30_rate=payload.fixed30_rate,
        arm5_rate=payload.arm5_rate,
        arm7_rate=payload.arm7_rate,
        arm10_rate=payload.arm10_rate,
        current_loan_balance=payload.current_loan_balance,
        current_rate_percent=payload.current_rate_percent,
        current_term_years=payload.current_term_years,
        current_monthly_payment=payload.current_monthly_payment,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    draft = save_email_draft(
        db,
        draft_id=None,
        user_id=context.get("user_id"),
        team_id=context.get("team_id"),
        to_email=recipient_email,
        subject=f"{payload.title} proposal",
        body=(
            f"Hi {greeting_name},\n\n"
            "Attached is the financing proposal we discussed. It includes the primary scenario plus a side-by-side fixed and ARM comparison so you can review the structure clearly.\n\n"
            "Let me know if you want me to revise the assumptions or add another option.\n"
        ).strip(),
        tone="professional and concise",
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    link_proposal_sheet_to_draft(db, proposal.proposal_id, draft["id"])
    if proposal.pdf_download_id:
        attach_download_to_draft(
            db,
            draft_id=draft["id"],
            download_id=proposal.pdf_download_id,
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
        )
    sent = send_email_draft(db, draft["id"], user_id=context.get("user_id"))
    return ToolExecutionResult(
        tool_name="sendProposalEmail",
        title="Proposal email sent",
        description=f"Sent the {payload.variant} proposal to {recipient_email}.",
        status="completed",
        route=_mail_route(draft["id"]),
        entity_type="email_draft",
        entity_id=draft["id"],
        result_payload={
            "draft_id": draft["id"],
            "proposal_sheet_id": proposal.proposal_id,
            "file_name": proposal.file_name,
            "download_url": _proposal_download_path(proposal.proposal_id),
            "managed_download_id": proposal.workbook_download_id,
            "pdf_download_id": proposal.pdf_download_id,
            "provider": sent["provider"],
            "variant": payload.variant,
            "workflow": {"type": "mail.draft", "draft_id": draft["id"]},
        },
    )


from app.services.booking_engine import (
    propose_appointment,
    confirm_appointment,
    cancel_appointment,
    list_upcoming_appointments
)
from app.models.lead import Lead

def _handle_propose_appointment_slots(db: Session, payload: ProposeAppointmentSlotsInput, context: dict[str, Any]) -> ToolExecutionResult:
    lead = None
    team_id = context.get("team_id")
    if context.get("entity_type") == "lead" and context.get("entity_id") is not None:
        lead = get_lead_by_id(db, int(context["entity_id"]), team_id=team_id)

    if payload.lead_reference:
        reference = payload.lead_reference.strip()
        if reference.isdigit():
            lead = get_lead_by_id(db, int(reference), team_id=team_id)
        if lead is None:
            query = db.query(Lead)
            if team_id is not None:
                query = query.filter(Lead.team_id == team_id)
            lead = query.filter(Lead.lead_name.ilike(f"%{reference}%")).order_by(Lead.created_at.desc()).first()

    if lead is None:
        return ToolExecutionResult(tool_name="proposeAppointmentSlots", title="Lead not found", description="Could not resolve lead for proposal.", status="failed")

    try:
        event = propose_appointment(
            db,
            lead_id=lead.id,
            team_id=team_id,
            user_id=context.get("user_id"),
            appointment_type=payload.appointment_type,
            title=payload.title,
            slots=payload.slots,
            description=payload.description,
        )
    except ValueError:
        return ToolExecutionResult(tool_name="proposeAppointmentSlots", title="Lead not found", description="Could not resolve lead for proposal.", status="failed")

    return ToolExecutionResult(
        tool_name="proposeAppointmentSlots",
        title="Appointment Proposed",
        description=f"Generated {len(payload.slots)} time options for {payload.title}.",
        status="completed",
        route=f"/leads/{lead.id}" if lead.id else "/calendar",
        entity_type="calendar_event",
        entity_id=event.id,
        result_payload={
            "event_id": event.id,
            "slots": payload.slots,
            "workflow": {
                "type": "appointment.propose",
                "event_id": event.id,
                "slots": payload.slots,
                "appointment_type": payload.appointment_type
            }
        }
    )

def _handle_confirm_appointment(db: Session, payload: ConfirmAppointmentInput, context: dict[str, Any]) -> ToolExecutionResult:
    event = confirm_appointment(
        db,
        event_id=payload.event_id,
        selected_slot_index=payload.selected_slot_index,
        team_id=context.get("team_id"),
    )
    if not event:
        return ToolExecutionResult(tool_name="confirmAppointment", title="Confirmation failed", description="Appointment not found or already confirmed.", status="failed")

    return ToolExecutionResult(
        tool_name="confirmAppointment",
        title="Appointment Booked",
        description=f"Confirmed {event.title} for {event.starts_at.strftime('%A, %B %d at %I:%M %p')}.",
        status="completed",
        route="/calendar",
        entity_type="calendar_event",
        entity_id=event.id,
        result_payload={
            "event_id": event.id,
            "status": "confirmed",
            "starts_at": event.starts_at.isoformat()
        }
    )


from app.db import create_listing

def _handle_create_listing(db: Session, payload: CreateListingToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    listing_payload = payload.model_dump(exclude={"related_entity_type", "related_entity_id"}, exclude_none=True)
    if context.get("team_id") is not None:
        listing_payload["team_id"] = context["team_id"]
    listing = create_listing(
        db,
        listing_payload,
    )
    return ToolExecutionResult(
        tool_name="createListing",
        title="Listing Created",
        description=f"Successfully created a new listing at {listing.address} for ${listing.price:,.0f}.",
        status="completed",
        route=f"/listings/{listing.id}",
        entity_type="listing",
        entity_id=str(listing.id),
        result_payload={"listing_id": listing.id, "address": listing.address}
    )


def _handle_create_reminder(db: Session, payload: CreateTaskToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = _handle_create_task(db, payload, context)
    return result.model_copy(update={"tool_name": "createReminder", "title": "Reminder created", "description": f"{payload.title} has been scheduled."})


from app.services.intelligence_brief import generate_daily_intelligence_brief

def _handle_get_daily_brief(db: Session, _: EmptyToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    brief = generate_daily_intelligence_brief(db, user_id=context.get("user_id"), team_id=context.get("team_id"))
    return ToolExecutionResult(
        tool_name="getDailyIntelligenceBrief",
        title="Daily Intelligence Brief",
        description="Here is your requested daily summary.",
        status="completed",
        route="/dashboard",
        result_payload={"summary": brief.summary, "priority_items": [p.model_dump() for p in brief.priority_items]},
    )

def _handle_get_document_content(db: Session, payload: GetDocumentContentToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    from app.models.document import Document
    from app.models.assistant_attachment import AssistantAttachment
    attachment = db.query(AssistantAttachment).filter(AssistantAttachment.id == payload.document_id).first()
    document = db.query(Document).filter(Document.id == payload.document_id).first()

    if document is None and attachment and attachment.document_id:
        document = db.query(Document).filter(Document.id == attachment.document_id).first()

    if document is None and attachment is None:
        return ToolExecutionResult(tool_name="getDocumentContent", title="Document not found", description="The requested document could not be found.", status="failed")

    resolved_document_id = document.id if document else payload.document_id
    resolved_filename = (document.filename if document else None) or (attachment.original_filename if attachment else "document")
    text = (document.extracted_text if document else None) or (attachment.extracted_text if attachment else "") or ""
    if not text.strip():
        return ToolExecutionResult(
            tool_name="getDocumentContent",
            title=f"Document Content: {resolved_filename}",
            description="This document appears to be scanned. OCR may be required.",
            status="completed",
            result_payload={
                "content": "",
                "document_id": resolved_document_id,
                "filename": resolved_filename,
                "total_pages": 0,
                "total_chunks": 0,
                "chunk_index": 0,
                "is_truncated": False,
                "ocr_required": True,
            },
        )

    if payload.page_number:
        import re
        pattern = rf"--- PAGE {payload.page_number} ---(.*?)(?=--- PAGE \d+ ---|$)"
        match = re.search(pattern, text, re.DOTALL)
        if match:
            display_text = match.group(1).strip()
            title = f"Document Content: {resolved_filename} (Page {payload.page_number})"
        else:
            return ToolExecutionResult(tool_name="getDocumentContent", title="Page not found", description=f"Page {payload.page_number} was not found in the document.", status="failed")
    else:
        total_pages = text.count("--- PAGE")
        total_chunks = max(1, (len(text) + payload.chunk_size - 1) // payload.chunk_size)
        chunk_index = min(payload.chunk_index, total_chunks - 1)
        start = chunk_index * payload.chunk_size
        end = start + payload.chunk_size
        display_text = text[start:end]
        if len(text) > payload.chunk_size:
            display_text += f"\n\n[Chunk {chunk_index + 1}/{total_chunks}. Use getDocumentContent with chunk_index {chunk_index + 1} for the next chunk.]"
        title = f"Document Content: {resolved_filename}"

    return ToolExecutionResult(
        tool_name="getDocumentContent",
        title=title,
        description=f"Extracted content from {resolved_filename}.",
        status="completed",
        result_payload={
            "content": display_text,
            "document_id": resolved_document_id,
            "filename": resolved_filename,
            "total_pages": max(1, text.count("--- PAGE")),
            "total_chunks": 1 if payload.page_number else max(1, (len(text) + payload.chunk_size - 1) // payload.chunk_size),
            "chunk_index": 0 if payload.page_number else min(payload.chunk_index, max(0, ((len(text) + payload.chunk_size - 1) // payload.chunk_size) - 1)),
            "is_truncated": (len(text) > payload.chunk_size) and not payload.page_number,
            "ocr_required": False,
        }
    )


def _handle_compare_document_to_knowledge_base(
    db: Session, payload: CompareDocumentToKnowledgeBaseToolInput, context: dict[str, Any]
) -> ToolExecutionResult:
    result = analyze_document_against_ca_real_estate_kb(
        db,
        document_id=payload.document_id,
        query=payload.query,
        top_k=payload.top_k,
        max_concepts=payload.max_concepts,
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    return ToolExecutionResult(
        tool_name="compareDocumentToKnowledgeBase",
        title=f"Document comparison: {result.filename}",
        description=result.summary,
        status="completed",
        result_payload=serialize_document_kb_comparison(result),
    )


def _handle_analyze_document_intelligence(
    db: Session, payload: AnalyzeDocumentIntelligenceToolInput, context: dict[str, Any]
) -> ToolExecutionResult:
    result = analyze_document_intelligence(
        db,
        document_id=payload.document_id,
        query=payload.query,
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    return ToolExecutionResult(
        tool_name="analyzeDocumentIntelligence",
        title=f"Document analysis: {result.filename}",
        description=result.summary,
        status="completed",
        result_payload=serialize_document_intelligence(result),
    )


def _handle_get_deal_timeline(
    db: Session, payload: GetDealTimelineToolInput, context: dict[str, Any]
) -> ToolExecutionResult:
    lead_id = payload.lead_id
    if lead_id is None and str(context.get("entity_type") or "") == "lead":
        raw_context_id = context.get("entity_id")
        if raw_context_id is not None:
            lead_id = int(raw_context_id)
    if lead_id is None:
        return ToolExecutionResult(
            tool_name="getDealTimeline",
            title="Deal timeline unavailable",
            description="I need an active lead or deal context to compute the timeline.",
            status="failed",
        )
    bundle = compute_deal_timeline(db, lead_id=lead_id, team_id=context.get("team_id"))
    payload_data = serialize_deal_timeline(bundle)
    if not payload.include_completed:
        payload_data["timeline"] = [
            item for item in payload_data["timeline"] if item.get("status") != "completed"
        ]
    return ToolExecutionResult(
        tool_name="getDealTimeline",
        title=f"Deal timeline: {bundle.summary.lead_name}",
        description=build_deal_timeline_answer(bundle, query="what is going on with this deal"),
        status="completed",
        route=f"/leads/{bundle.lead_id}",
        entity_type="lead",
        entity_id=str(bundle.lead_id),
        result_payload=payload_data,
    )


def _handle_get_transaction_coordinator_snapshot(
    db: Session, payload: GetTransactionCoordinatorSnapshotToolInput, context: dict[str, Any]
) -> ToolExecutionResult:
    lead_id = payload.lead_id
    if lead_id is None and str(context.get("entity_type") or "") == "lead":
        raw_context_id = context.get("entity_id")
        if raw_context_id is not None:
            lead_id = int(raw_context_id)
    if lead_id is None:
        return ToolExecutionResult(
            tool_name="getTransactionCoordinatorSnapshot",
            title="Transaction coordinator snapshot unavailable",
            description="I need an active lead or deal context to review the transaction.",
            status="failed",
        )
    snapshot = compute_transaction_coordinator_snapshot(db, lead_id=lead_id, team_id=context.get("team_id"))
    payload_data = serialize_transaction_coordinator_snapshot(snapshot)
    return ToolExecutionResult(
        tool_name="getTransactionCoordinatorSnapshot",
        title=f"Transaction coordinator: lead {snapshot.lead_id}",
        description=build_transaction_coordinator_answer(snapshot),
        status="completed",
        route=f"/leads/{snapshot.lead_id}",
        entity_type="lead",
        entity_id=str(snapshot.lead_id),
        result_payload=payload_data,
    )


def _download_category_options(category: str | None) -> list[str | None]:
    if not category:
        return [None]
    normalized = str(category).strip().lower()
    if normalized == "spreadsheet":
        return ["spreadsheet", "csv"]
    return [normalized]


def _download_matches_category(download: Any, category: str | None) -> bool:
    if not category:
        return True
    return str(getattr(download, "category", "") or "").lower() in {item for item in _download_category_options(category) if item}


def _list_downloads_by_requested_category(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    category: str | None,
    source_label: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
    created_since: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = 12,
    sort: str = "newest",
) -> list[Any]:
    rows: list[Any] = []
    for option in _download_category_options(category):
        rows.extend(
            list_managed_downloads(
                db,
                team_id=team_id,
                user_id=user_id,
                category=option,
                source_label=source_label,
                related_entity_type=related_entity_type,
                related_entity_id=related_entity_id,
                created_since=created_since,
                created_before=created_before,
                limit=limit,
                sort=sort,
            )
        )
    reverse = sort != "oldest"
    rows.sort(key=lambda item: (item.created_at or datetime.min.replace(tzinfo=timezone.utc), item.id), reverse=reverse)
    return rows[:limit]


def _search_downloads_by_requested_category(
    db: Session,
    *,
    query: str,
    team_id: int | None,
    user_id: int | None,
    category: str | None,
    source_label: str | None = None,
    limit: int = 12,
) -> list[Any]:
    rows: list[Any] = []
    for option in _download_category_options(category):
        rows.extend(
            search_managed_downloads(
                db,
                query=query,
                team_id=team_id,
                user_id=user_id,
                category=option,
                source_label=source_label,
                limit=limit,
            )
        )
    rows.sort(key=lambda item: (item.created_at or datetime.min.replace(tzinfo=timezone.utc), item.id), reverse=True)
    return rows[:limit]


def _latest_download_by_requested_category(
    db: Session,
    *,
    team_id: int | None,
    user_id: int | None,
    category: str | None,
    source_label: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> Any | None:
    rows = _list_downloads_by_requested_category(
        db,
        team_id=team_id,
        user_id=user_id,
        category=category,
        source_label=source_label,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        limit=1,
        sort="newest",
    )
    return rows[0] if rows else None


def _download_type_label(category: str | None) -> str:
    return str(category or "file").replace("_", " ")


def _handle_list_downloads(db: Session, payload: ListDownloadsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    rows = _list_downloads_by_requested_category(
        db,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        category=payload.category,
        source_label=payload.source_label,
        related_entity_type=payload.related_entity_type,
        related_entity_id=payload.related_entity_id,
        created_since=payload.created_since,
        created_before=payload.created_before,
        limit=payload.limit,
        sort=payload.sort,
    )
    items = [serialize_managed_download(row) for row in rows]
    return ToolExecutionResult(
        tool_name="listDownloads",
        title="Managed downloads",
        description=f"Found {len(items)} files in the downloads shelf.",
        status="completed",
        route="/downloads",
        result_payload={"items": items},
    )


def _handle_search_downloads(db: Session, payload: SearchDownloadsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    rows = _search_downloads_by_requested_category(
        db,
        query=payload.query,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        category=payload.category,
        source_label=payload.source_label,
        limit=payload.limit,
    )
    items = [serialize_managed_download(row) for row in rows]
    return ToolExecutionResult(
        tool_name="searchDownloads",
        title="Download search results",
        description=f"Found {len(items)} files matching '{payload.query}'.",
        status="completed",
        route="/downloads",
        result_payload={"items": items, "query": payload.query},
    )


def _handle_get_latest_download(db: Session, payload: GetLatestDownloadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    download = _latest_download_by_requested_category(
        db,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        category=payload.category,
        source_label=payload.source_label,
        related_entity_type=payload.related_entity_type,
        related_entity_id=payload.related_entity_id,
    )
    if download is None and (payload.related_entity_type or payload.related_entity_id is not None):
        download = _latest_download_by_requested_category(
            db,
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
            category=payload.category,
            source_label=payload.source_label,
        )
    if download is None:
        type_label = _download_type_label(payload.category)
        return ToolExecutionResult(
            tool_name="getLatestDownload",
            title="No download found",
            description=f"There are no matching {type_label} files in the downloads shelf yet.",
            status="failed",
            route="/downloads",
        )
    item = serialize_managed_download(download)
    return ToolExecutionResult(
        tool_name="getLatestDownload",
        title="Latest download found",
        description=f"Resolved the latest file: {download.filename}.",
        status="completed",
        route=_downloads_route(download.id),
        entity_type="download",
        entity_id=download.id,
        result_payload=item,
    )


def _handle_get_download_metadata(db: Session, payload: GetDownloadMetadataToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    download = get_managed_download(db, payload.download_id, team_id=context.get("team_id"), user_id=context.get("user_id"))
    if download is None:
        return ToolExecutionResult(
            tool_name="getDownloadMetadata",
            title="Download not found",
            description="The requested file could not be found.",
            status="failed",
            route="/downloads",
        )
    item = serialize_managed_download(download)
    return ToolExecutionResult(
        tool_name="getDownloadMetadata",
        title=f"File ready: {download.filename}",
        description=f"Retrieved metadata for {download.filename}.",
        status="completed",
        route=_downloads_route(download.id),
        entity_type="download",
        entity_id=download.id,
        result_payload=item,
    )


def _handle_review_managed_download(db: Session, payload: ReviewManagedDownloadToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = review_managed_download(
        db,
        query=payload.query,
        context=context,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        reference=payload.reference,
        download_id=payload.download_id,
        mode=payload.mode,
        category_hint=payload.category_hint,
    )
    return ToolExecutionResult(
        tool_name="reviewManagedDownload",
        title=str(result["title"]),
        description=str(result["description"]),
        status=result["status"],  # type: ignore[arg-type]
        route=result.get("route"),
        entity_type=result.get("entity_type"),
        entity_id=result.get("entity_id"),
        result_payload=result.get("result_payload") or {},
    )


def _handle_review_current_page(db: Session, payload: ReviewCurrentPageToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    result = review_current_page(context, query=payload.query)
    return ToolExecutionResult(
        tool_name="reviewCurrentPage",
        title=str(result["title"]),
        description=str(result["description"]),
        status=result["status"],  # type: ignore[arg-type]
        route=result.get("route"),
        entity_type=result.get("entity_type"),
        entity_id=result.get("entity_id"),
        result_payload=result.get("result_payload") or {},
    )


def _resolve_download_for_attachment(db: Session, payload: AttachDownloadToEmailToolInput, context: dict[str, Any]):
    if payload.download_id:
        download = get_managed_download(db, payload.download_id, team_id=context.get("team_id"), user_id=context.get("user_id"))
        if download is None or not _download_matches_category(download, payload.category):
            return None
        return download
    if payload.query:
        matches = _search_downloads_by_requested_category(
            db,
            query=payload.query,
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
            category=payload.category,
            source_label=payload.source_label,
            limit=1,
        )
        return matches[0] if matches else None
    if context.get("active_download_id"):
        active_download = get_managed_download(
            db,
            str(context.get("active_download_id")),
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
        )
        if active_download is not None and _download_matches_category(active_download, payload.category):
            return active_download
    download = _latest_download_by_requested_category(
        db,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        category=payload.category,
        source_label=payload.source_label,
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    if download is None:
        download = _latest_download_by_requested_category(
            db,
            team_id=context.get("team_id"),
            user_id=context.get("user_id"),
            category=payload.category,
            source_label=payload.source_label,
        )
    return download


def _handle_attach_download_to_email(db: Session, payload: AttachDownloadToEmailToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    download = _resolve_download_for_attachment(db, payload, context)
    if download is None:
        type_label = _download_type_label(payload.category)
        return ToolExecutionResult(
            tool_name="attachDownloadToEmail",
            title="No matching file found",
            description=f"I could not find a managed {type_label} download that matches that request.",
            status="failed",
            route="/downloads",
        )
    draft_id = payload.draft_id
    if not draft_id:
        draft = save_email_draft(
            db,
            draft_id=None,
            user_id=context.get("user_id"),
            team_id=context.get("team_id"),
            to_email=payload.to_email,
            subject=payload.subject or f"Sharing {download.filename}",
            body=payload.body or "Attached is the requested file from the downloads shelf.",
            tone="professional and warm",
            related_entity_type=context.get("entity_type"),
            related_entity_id=context.get("entity_id"),
        )
        draft_id = str(draft["id"])
    draft, managed_download = attach_download_to_draft(
        db,
        draft_id=draft_id,
        download_id=download.id,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
    )
    item = serialize_managed_download(managed_download)
    return ToolExecutionResult(
        tool_name="attachDownloadToEmail",
        title="File attached to email draft",
        description=f"Attached {managed_download.filename} to your draft email.",
        status="completed",
        route=_mail_route(draft.id),
        entity_type="email_draft",
        entity_id=draft.id,
        result_payload={
            "draft_id": draft.id,
            "download": item,
            "workflow": {"type": "mail.draft", "draft_id": draft.id},
        },
    )


def _walkthrough_route(walkthrough_id: str | None = None) -> str:
    return f"/workspace/studio?walkthrough={walkthrough_id}" if walkthrough_id else "/workspace/studio"


def _load_walkthrough_for_tool(db: Session, walkthrough_id: str, context: dict[str, Any]):
    walkthrough = get_walkthrough(
        db,
        walkthrough_id,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
    )
    if walkthrough is None:
        raise HTTPException(status_code=404, detail="Walkthrough not found")
    return walkthrough


def _handle_list_walkthroughs(db: Session, payload: ListWalkthroughsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    rows = list_property_walkthroughs(
        db,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        listing_id=payload.listing_id,
        lead_id=payload.lead_id,
        status=payload.status,
        limit=payload.limit,
    )
    items = [serialize_walkthrough(db, row) for row in rows]
    return ToolExecutionResult(
        tool_name="listWalkthroughs",
        title="Property walkthroughs",
        description=f"Found {len(items)} walkthroughs.",
        status="completed",
        route="/workspace/studio",
        result_payload={"items": items},
    )


def _handle_get_walkthrough_status(db: Session, payload: GetWalkthroughStatusToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    walkthrough = _load_walkthrough_for_tool(db, payload.walkthrough_id, context)
    item = serialize_walkthrough(db, walkthrough)
    job = item.get("processing_job") or {}
    assets = item.get("assets") or []
    viewer_asset_ready = any(asset.get("asset_type") == "gaussian_splat" for asset in assets)
    fallback_available = any(asset.get("asset_type") == "video" for asset in assets)
    metrics = job.get("metrics") or {}
    quality_estimate = job.get("quality_estimate") or "unknown"
    next_step = job.get("next_recommended_step")
    summary = {
        "processor_used": job.get("processor_type"),
        "job_status": job.get("status") or walkthrough.status,
        "quality_estimate": quality_estimate,
        "frame_count": job.get("frame_count") or metrics.get("extracted_frame_count"),
        "registered_image_count": metrics.get("colmap_registered_images"),
        "sparse_point_count": metrics.get("colmap_sparse_points"),
        "viewer_asset_ready": viewer_asset_ready,
        "fallback_video_available": fallback_available,
        "next_recommended_step": next_step,
    }
    description_bits = [
        f"{walkthrough.title} is {walkthrough.status}.",
        f"Quality estimate: {quality_estimate}.",
    ]
    if metrics.get("colmap_registered_images") is not None and metrics.get("colmap_sparse_points") is not None:
        description_bits.append(
            f"COLMAP registered {metrics.get('colmap_registered_images')} images and produced {metrics.get('colmap_sparse_points')} sparse points."
        )
    if viewer_asset_ready:
        description_bits.append("A managed viewer asset is ready.")
    elif fallback_available:
        description_bits.append("No splat asset is ready yet; source video fallback is available.")
    if next_step:
        description_bits.append(next_step)
    return ToolExecutionResult(
        tool_name="getWalkthroughStatus",
        title=f"Walkthrough status: {walkthrough.status}",
        description=" ".join(description_bits),
        status="completed",
        route=_walkthrough_route(walkthrough.id),
        entity_type="walkthrough",
        entity_id=walkthrough.id,
        result_payload={"walkthrough": item, "summary": summary},
    )


def _handle_get_walkthrough_assets(db: Session, payload: GetWalkthroughAssetsToolInput, context: dict[str, Any]) -> ToolExecutionResult:
    walkthrough = _load_walkthrough_for_tool(db, payload.walkthrough_id, context)
    from app.models.property_walkthrough import WalkthroughAsset

    rows = (
        db.query(WalkthroughAsset)
        .filter(WalkthroughAsset.walkthrough_id == walkthrough.id)
        .order_by(WalkthroughAsset.created_at.asc(), WalkthroughAsset.id.asc())
        .all()
    )
    items = [serialize_walkthrough_asset(db, row) for row in rows]
    return ToolExecutionResult(
        tool_name="getWalkthroughAssets",
        title="Walkthrough assets",
        description=f"Found {len(items)} managed assets for {walkthrough.title}.",
        status="completed",
        route=_walkthrough_route(walkthrough.id),
        entity_type="walkthrough",
        entity_id=walkthrough.id,
        result_payload={"items": items},
    )


def _handle_get_walkthrough_processor_health(
    db: Session,
    payload: GetWalkthroughProcessorHealthToolInput,
    context: dict[str, Any],
) -> ToolExecutionResult:
    health = get_walkthrough_processor_health().to_dict()
    return ToolExecutionResult(
        tool_name="getWalkthroughProcessorHealth",
        title=f"Walkthrough processor: {health['status']}",
        description=health["message"],
        status="completed",
        route="/workspace/studio",
        result_payload={"processor_health": health},
    )


def _handle_create_walkthrough_processing_job(
    db: Session,
    payload: CreateWalkthroughProcessingJobToolInput,
    context: dict[str, Any],
) -> ToolExecutionResult:
    walkthrough = _load_walkthrough_for_tool(db, payload.walkthrough_id, context)
    job = create_walkthrough_processing_job(db, walkthrough=walkthrough)
    db.refresh(walkthrough)
    return ToolExecutionResult(
        tool_name="createWalkthroughProcessingJob",
        title="Walkthrough processing job created",
        description=f"{walkthrough.title} is {walkthrough.status}.",
        status="completed",
        route=_walkthrough_route(walkthrough.id),
        entity_type="walkthrough",
        entity_id=walkthrough.id,
        result_payload={"walkthrough": serialize_walkthrough(db, walkthrough), "processing_job_id": job.id},
    )


def _handle_attach_walkthrough_to_listing(
    db: Session,
    payload: AttachWalkthroughToListingToolInput,
    context: dict[str, Any],
) -> ToolExecutionResult:
    walkthrough = _load_walkthrough_for_tool(db, payload.walkthrough_id, context)
    walkthrough = attach_walkthrough_to_listing_or_lead(
        db,
        walkthrough=walkthrough,
        listing_id=payload.listing_id,
        lead_id=payload.lead_id,
    )
    return ToolExecutionResult(
        tool_name="attachWalkthroughToListing",
        title="Walkthrough attached",
        description=f"Attached {walkthrough.title} to the selected listing or lead.",
        status="completed",
        route=f"/listings/{walkthrough.listing_id}" if walkthrough.listing_id else _walkthrough_route(walkthrough.id),
        entity_type="walkthrough",
        entity_id=walkthrough.id,
        result_payload={"walkthrough": serialize_walkthrough(db, walkthrough)},
    )


def _handle_generate_walkthrough_marketing_copy(
    db: Session,
    payload: GenerateWalkthroughMarketingCopyToolInput,
    context: dict[str, Any],
) -> ToolExecutionResult:
    walkthrough = _load_walkthrough_for_tool(db, payload.walkthrough_id, context)
    copy_payload = build_walkthrough_marketing_copy(db, walkthrough, channel=payload.channel)
    return ToolExecutionResult(
        tool_name="generateWalkthroughMarketingCopy",
        title="Walkthrough marketing copy",
        description=f"Generated {payload.channel} copy for {walkthrough.title}.",
        status="completed",
        route=_walkthrough_route(walkthrough.id),
        entity_type="walkthrough",
        entity_id=walkthrough.id,
        result_payload={"copy": copy_payload, "walkthrough": serialize_walkthrough(db, walkthrough, include_assets=False)},
    )


def _handle_create_walkthrough_share_link(
    db: Session,
    payload: CreateWalkthroughShareLinkToolInput,
    context: dict[str, Any],
) -> ToolExecutionResult:
    walkthrough = _load_walkthrough_for_tool(db, payload.walkthrough_id, context)
    token, expires_at = create_walkthrough_share_link(
        db,
        walkthrough=walkthrough,
        expires_in_hours=payload.expires_in_hours,
    )
    public_url = f"{settings.frontend_base_url}/walkthroughs/tour/{token}"
    return ToolExecutionResult(
        tool_name="createWalkthroughShareLink",
        title="Walkthrough share link",
        description=f"Created a controlled share link for {walkthrough.title}.",
        status="completed",
        route=_walkthrough_route(walkthrough.id),
        entity_type="walkthrough",
        entity_id=walkthrough.id,
        result_payload={
            "walkthrough_id": walkthrough.id,
            "public_url": public_url,
            "expires_at": expires_at.isoformat(),
        },
    )


TOOLS: dict[str, ToolDefinition] = {
    "getDocumentContent": ToolDefinition("getDocumentContent", GetDocumentContentToolInput, _handle_get_document_content, False),
    "getDealTimeline": ToolDefinition("getDealTimeline", GetDealTimelineToolInput, _handle_get_deal_timeline, False),
    "getTransactionCoordinatorSnapshot": ToolDefinition(
        "getTransactionCoordinatorSnapshot",
        GetTransactionCoordinatorSnapshotToolInput,
        _handle_get_transaction_coordinator_snapshot,
        False,
    ),
    "analyzeDocumentIntelligence": ToolDefinition(
        "analyzeDocumentIntelligence",
        AnalyzeDocumentIntelligenceToolInput,
        _handle_analyze_document_intelligence,
        False,
    ),
    "compareDocumentToKnowledgeBase": ToolDefinition(
        "compareDocumentToKnowledgeBase",
        CompareDocumentToKnowledgeBaseToolInput,
        _handle_compare_document_to_knowledge_base,
        False,
    ),
    "listDownloads": ToolDefinition("listDownloads", ListDownloadsToolInput, _handle_list_downloads, False),
    "searchDownloads": ToolDefinition("searchDownloads", SearchDownloadsToolInput, _handle_search_downloads, False),
    "getLatestDownload": ToolDefinition("getLatestDownload", GetLatestDownloadToolInput, _handle_get_latest_download, False),
    "getDownloadMetadata": ToolDefinition("getDownloadMetadata", GetDownloadMetadataToolInput, _handle_get_download_metadata, False),
    "reviewManagedDownload": ToolDefinition("reviewManagedDownload", ReviewManagedDownloadToolInput, _handle_review_managed_download, False),
    "reviewCurrentPage": ToolDefinition("reviewCurrentPage", ReviewCurrentPageToolInput, _handle_review_current_page, False),
    "attachDownloadToEmail": ToolDefinition("attachDownloadToEmail", AttachDownloadToEmailToolInput, _handle_attach_download_to_email, False),
    "listWalkthroughs": ToolDefinition("listWalkthroughs", ListWalkthroughsToolInput, _handle_list_walkthroughs, False),
    "getWalkthroughStatus": ToolDefinition("getWalkthroughStatus", GetWalkthroughStatusToolInput, _handle_get_walkthrough_status, False),
    "getWalkthroughAssets": ToolDefinition("getWalkthroughAssets", GetWalkthroughAssetsToolInput, _handle_get_walkthrough_assets, False),
    "getWalkthroughProcessorHealth": ToolDefinition("getWalkthroughProcessorHealth", GetWalkthroughProcessorHealthToolInput, _handle_get_walkthrough_processor_health, False),
    "createWalkthroughProcessingJob": ToolDefinition("createWalkthroughProcessingJob", CreateWalkthroughProcessingJobToolInput, _handle_create_walkthrough_processing_job, False),
    "attachWalkthroughToListing": ToolDefinition("attachWalkthroughToListing", AttachWalkthroughToListingToolInput, _handle_attach_walkthrough_to_listing, False),
    "generateWalkthroughMarketingCopy": ToolDefinition("generateWalkthroughMarketingCopy", GenerateWalkthroughMarketingCopyToolInput, _handle_generate_walkthrough_marketing_copy, False),
    "createWalkthroughShareLink": ToolDefinition("createWalkthroughShareLink", CreateWalkthroughShareLinkToolInput, _handle_create_walkthrough_share_link, False),
    "createListing": ToolDefinition("createListing", CreateListingToolInput, _handle_create_listing, False),
    "navigateToRoute": ToolDefinition("navigateToRoute", NavigationToolInput, _handle_navigate, False),
    "listTasks": ToolDefinition("listTasks", ListTasksToolInput, _handle_list_tasks, False),
    "createTask": ToolDefinition("createTask", CreateTaskToolInput, _handle_create_task, True),
    "updateTask": ToolDefinition("updateTask", UpdateTaskToolInput, _handle_update_task, True),
    "deleteTask": ToolDefinition("deleteTask", DeleteTaskToolInput, _handle_delete_task, True),
    "createCalendarEvent": ToolDefinition("createCalendarEvent", CalendarEventToolInput, _handle_create_calendar_event, True),
    "updateCalendarEvent": ToolDefinition("updateCalendarEvent", UpdateCalendarEventToolInput, _handle_update_calendar_event, True),
    "cancelCalendarEvent": ToolDefinition("cancelCalendarEvent", CancelCalendarEventToolInput, _handle_cancel_calendar_event, True),
    "confirmPendingAction": ToolDefinition("confirmPendingAction", ConfirmPendingActionInput, _handle_confirm_pending_action, False),
    "cancelPendingAction": ToolDefinition("cancelPendingAction", CancelPendingActionInput, _handle_cancel_pending_action, False),
    "updatePendingAction": ToolDefinition("updatePendingAction", UpdatePendingActionInput, _handle_update_pending_action, False),
    "listCalendarEvents": ToolDefinition("listCalendarEvents", EmptyToolInput, _handle_list_calendar_events, False),
    "draftEmail": ToolDefinition("draftEmail", DraftEmailToolInput, _handle_draft_email, False),
    "replyToEmail": ToolDefinition("replyToEmail", DraftEmailToolInput, _handle_reply_to_email, False),
    "sendEmail": ToolDefinition("sendEmail", SendEmailToolInput, _handle_send_email, True),
    "sendSms": ToolDefinition("sendSms", SendSmsToolInput, _handle_send_sms, True),
    "sendLeadMessage": ToolDefinition("sendLeadMessage", SendLeadMessageToolInput, _handle_send_lead_message, True),
    "completeLeadTask": ToolDefinition("completeLeadTask", CompleteLeadTaskToolInput, _handle_complete_lead_task, False),
    "rescheduleLeadEvent": ToolDefinition("rescheduleLeadEvent", RescheduleLeadEventToolInput, _handle_reschedule_lead_event, False),
    "createReminder": ToolDefinition("createReminder", CreateTaskToolInput, _handle_create_reminder, False),
    "summarizeLead": ToolDefinition("summarizeLead", SummarizeLeadToolInput, _handle_summarize_lead, False),
    "createLead": ToolDefinition("createLead", CreateLeadToolInput, _handle_create_lead, False),
    "updateLead": ToolDefinition("updateLead", UpdateLeadToolInput, _handle_update_lead, False),
    "appendLeadNote": ToolDefinition("appendLeadNote", AppendLeadNoteToolInput, _handle_append_lead_note, False),
    "assignLeadOwner": ToolDefinition("assignLeadOwner", AssignLeadOwnerToolInput, _handle_assign_lead_owner, False),
    "addLeadTags": ToolDefinition("addLeadTags", TagLeadToolInput, _handle_add_lead_tags, False),
    "removeLeadTags": ToolDefinition("removeLeadTags", TagLeadToolInput, _handle_remove_lead_tags, False),
    "updateLeadStage": ToolDefinition("updateLeadStage", UpdateLeadStageToolInput, _handle_update_lead_stage, False),
    "createLeadFollowup": ToolDefinition("createLeadFollowup", CreateLeadFollowupToolInput, _handle_create_lead_followup, False),
    "attachNoteToContact": ToolDefinition("attachNoteToContact", AttachNoteToContactToolInput, _handle_attach_note, True),
    "listRecentLeads": ToolDefinition("listRecentLeads", ListRecentLeadsToolInput, _handle_list_recent_leads, False),
    "searchCRMIntelligence": ToolDefinition("searchCRMIntelligence", SearchCRMIntelligenceToolInput, _handle_search_crm_intelligence, False),
    "searchInboxMessages": ToolDefinition("searchInboxMessages", SearchInboxMessagesToolInput, _handle_search_inbox_messages, False),
    "searchCalendarEvents": ToolDefinition("searchCalendarEvents", SearchCalendarEventsToolInput, _handle_search_calendar_events, False),
    "searchCaliforniaRealEstateKnowledgeBase": ToolDefinition(
        "searchCaliforniaRealEstateKnowledgeBase",
        SearchCaliforniaRealEstateKnowledgeBaseToolInput,
        _handle_search_california_real_estate_knowledge_base,
        False,
    ),
    "searchLeadNotes": ToolDefinition("searchLeadNotes", SearchLeadNotesToolInput, _handle_search_lead_notes, False),
    "searchProperties": ToolDefinition("searchProperties", SearchPropertiesToolInput, _handle_search_properties, False),
    "calculateMortgageScenario": ToolDefinition("calculateMortgageScenario", MortgageScenarioBatchToolInput, _handle_calculate_mortgage, False),
    "calculateAffordability": ToolDefinition("calculateAffordability", AffordabilityToolInput, _handle_calculate_affordability, False),
    "calculateLtv": ToolDefinition("calculateLtv", LtvToolInput, _handle_calculate_ltv, False),
    "estimateClosingCosts": ToolDefinition("estimateClosingCosts", ClosingCostToolInput, _handle_estimate_closing_costs, False),
    "createProposalSpreadsheet": ToolDefinition("createProposalSpreadsheet", ProposalSpreadsheetToolInput, _handle_create_proposal_spreadsheet, False),
    "sendProposalEmail": ToolDefinition("sendProposalEmail", SendProposalEmailToolInput, _handle_send_proposal_email, True),
    "proposeAppointmentSlots": ToolDefinition("proposeAppointmentSlots", ProposeAppointmentSlotsInput, _handle_propose_appointment_slots, False),
    "confirmAppointment": ToolDefinition("confirmAppointment", ConfirmAppointmentInput, _handle_confirm_appointment, False),
    "getDailyIntelligenceBrief": ToolDefinition("getDailyIntelligenceBrief", EmptyToolInput, _handle_get_daily_brief, False),
}


def execute_tool(db: Session, tool_name: str, raw_input: dict[str, Any], context: dict[str, Any], *, confirmed: bool = False) -> ToolExecutionResult:
    definition = TOOLS.get(tool_name)
    if definition is None:
        return ToolExecutionResult(tool_name=tool_name, title="Unknown action", description=f"Tool {tool_name} is not registered.", status="failed")
    runtime_policy = get_active_policy_runtime(db, context.get("team_id"))
    if policy_blocks_tool(runtime_policy, tool_name):
        return ToolExecutionResult(
            tool_name=tool_name,
            title=f"{tool_name} blocked by policy",
            description="The active policy bundle blocked this tool for safety. Use a safer internal step or a reviewed path instead.",
            status="failed",
            result_payload={
                "policy_blocked": True,
                "tool_name": tool_name,
                "bundle_id": runtime_policy.bundle.id if runtime_policy.bundle is not None else None,
            },
        )
    try:
        payload = definition.input_model(**raw_input)
    except ValidationError as exc:
        if db is not None:
            db.rollback()
        return ToolExecutionResult(
            tool_name=tool_name,
            title=f"{tool_name} failed",
            description="The action input was invalid.",
            status="failed",
            result_payload={"error": exc.errors()},
        )
    policy = get_action_policy(tool_name, raw_input)
    auto_mode = normalize_auto_mode(context.get("assistant_auto_mode"))
    document_internal_task = (
        tool_name in {"createTask", "createReminder"}
        and bool(raw_input.get("source_document_id"))
        and bool(raw_input.get("source_finding_type"))
        and bool(raw_input.get("source_finding_key"))
    )
    forced_confirmation = policy_requires_confirmation(runtime_policy, tool_name)
    base_auto_allowed = (should_auto_execute(tool_name, raw_input, auto_mode=auto_mode) and not forced_confirmation) or document_internal_task
    learning_decision = can_auto_execute_with_learning(
        db,
        team_id=context.get("team_id"),
        user_id=context.get("user_id"),
        action_type=tool_name,
        payload=raw_input,
        context=context,
        base_allowed=base_auto_allowed,
    )
    if not confirmed and (learning_decision.allowed or document_internal_task):
        try:
            result = definition.handler(db, payload, context)
        except Exception as e:
            if db is not None:
                db.rollback()
            error_detail = getattr(e, "detail", str(e))
            return ToolExecutionResult(
                tool_name=tool_name,
                title=f"{tool_name} failed",
                description=str(error_detail),
                status="failed",
                result_payload={
                    "error": str(error_detail),
                    "execution": {
                        "risk": policy.risk,
                        "auto_mode": auto_mode,
                        "auto_executed": bool(document_internal_task),
                        "label": execution_label(auto_mode=auto_mode, auto_executed=bool(document_internal_task), risk=policy.risk),
                        "learning_applied": learning_decision.explanation is not None,
                        "learning_explanation": learning_decision.explanation,
                        "learning_confidence": learning_decision.confidence,
                    },
                },
            )
        result.result_payload = {
            **(result.result_payload or {}),
            "execution": {
                "risk": policy.risk,
                "auto_mode": auto_mode,
                "auto_executed": bool(policy.is_mutation or document_internal_task),
                "label": execution_label(auto_mode=auto_mode, auto_executed=bool(policy.is_mutation or document_internal_task), risk=policy.risk),
                "learning_applied": learning_decision.explanation is not None,
                "learning_explanation": learning_decision.explanation,
                "learning_confidence": learning_decision.confidence,
            },
        }
        return result
    if policy.is_mutation and not confirmed and not document_internal_task:
        preview_execution = {
            "risk": policy.risk,
            "auto_mode": auto_mode,
            "auto_executed": False,
            "label": execution_label(auto_mode=auto_mode, auto_executed=False, risk=policy.risk),
            "learning_applied": learning_decision.explanation is not None,
            "learning_explanation": learning_decision.explanation,
            "learning_confidence": learning_decision.confidence,
            "policy_forced_confirmation": forced_confirmation,
        }
        preview_title = str(raw_input.get("title") or raw_input.get("subject") or tool_name)
        return ToolExecutionResult(
            tool_name=tool_name,
            title=f"Confirm {tool_name}",
            description=f"Review and confirm: {preview_title}",
            status="pending_confirmation",
            requires_confirmation=True,
            route=normalize_route(str(raw_input.get("route"))) if raw_input.get("route") else ("/tasks" if tool_name in {"createTask", "updateTask", "createReminder"} else "/mail" if tool_name in {"sendEmail", "sendProposalEmail"} else "/calendar" if tool_name == "createCalendarEvent" else "/leads" if tool_name == "attachNoteToContact" else None),
            result_payload={"preview": raw_input, "execution": preview_execution, **({
                "workflow": {
                    "type": "task.create",
                    "title": raw_input.get("title"),
                    "due_date": raw_input.get("due_date"),
                    "priority": raw_input.get("priority"),
                    "related_entity_type": raw_input.get("related_entity_type"),
                    "related_entity_id": raw_input.get("related_entity_id"),
                    "notes": raw_input.get("notes"),
                }
            } if tool_name in {"createTask", "createReminder"} else {
                "workflow": {"type": "task.edit", "task_id": raw_input.get("task_id")}
            } if tool_name == "updateTask" else {
                "workflow": {
                    "type": "calendar.compose",
                    "title": raw_input.get("title"),
                    "starts_at": raw_input.get("starts_at"),
                    "ends_at": raw_input.get("ends_at"),
                    "location": raw_input.get("location"),
                    "description": raw_input.get("description"),
                }
            } if tool_name == "createCalendarEvent" else {
                "workflow": {
                    "type": "lead.note",
                    "lead_id": raw_input.get("lead_id") or context.get("entity_id"),
                    "note": raw_input.get("note"),
                    "interaction_type": "note",
                }
            } if tool_name == "attachNoteToContact" else {
                "workflow": {
                    "type": "proposal.compose",
                    "client_name": raw_input.get("client_name"),
                    "to_email": raw_input.get("to_email"),
                    "title": raw_input.get("title"),
                    "variant": raw_input.get("variant"),
                    "home_price": raw_input.get("home_price"),
                    "down_payment": raw_input.get("down_payment"),
                    "annual_rate_percent": raw_input.get("annual_rate_percent"),
                    "term_years": raw_input.get("term_years"),
                    "annual_taxes": raw_input.get("annual_taxes"),
                    "annual_insurance": raw_input.get("annual_insurance"),
                    "monthly_pmi": raw_input.get("monthly_pmi"),
                    "monthly_hoa": raw_input.get("monthly_hoa"),
                    "fixed30_rate": raw_input.get("fixed30_rate"),
                    "arm5_rate": raw_input.get("arm5_rate"),
                    "arm7_rate": raw_input.get("arm7_rate"),
                    "arm10_rate": raw_input.get("arm10_rate"),
                    "current_loan_balance": raw_input.get("current_loan_balance"),
                    "current_rate_percent": raw_input.get("current_rate_percent"),
                    "current_term_years": raw_input.get("current_term_years"),
                    "current_monthly_payment": raw_input.get("current_monthly_payment"),
                }
            } if tool_name == "sendProposalEmail" else {
                "workflow": {
                    "type": "mail.compose",
                    "to_email": raw_input.get("to_email"),
                    "subject": raw_input.get("subject") or f"{raw_input.get('title', 'Proposal')} proposal",
                }
            } if tool_name == "sendEmail" else {
                "workflow": {
                    "type": "task.delete",
                    "task_id": raw_input.get("task_id")
                }
            } if tool_name == "deleteTask" else {
                "workflow": {
                    "type": "calendar.cancel",
                    "event_id": raw_input.get("event_id")
                }
            } if tool_name == "cancelCalendarEvent" else {})},
        )
    try:
        result = definition.handler(db, payload, context)
        result.result_payload = {
            **(result.result_payload or {}),
            "execution": {
                "risk": policy.risk,
                "auto_mode": auto_mode,
                "auto_executed": False,
                "label": execution_label(auto_mode=auto_mode, auto_executed=False, risk=policy.risk),
            },
        }
        return result
    except Exception as e:
        if db is not None:
            db.rollback()
        error_detail = getattr(e, "detail", str(e))
        return ToolExecutionResult(
            tool_name=tool_name,
            title=f"{tool_name} failed",
            description=str(error_detail),
            status="failed",
            result_payload={
                "error": str(error_detail),
                "execution": {
                    "risk": policy.risk,
                    "auto_mode": auto_mode,
                    "auto_executed": False,
                    "label": execution_label(auto_mode=auto_mode, auto_executed=False, risk=policy.risk),
                },
            },
        )


def tool_manifest() -> list[dict[str, Any]]:
    descriptions = {
        "navigateToRoute": "Navigate the app to a supported route.",
        "listTasks": "List tasks, optionally filtered to today or status.",
        "createTask": "Create a new task for a lead, listing, or pipeline item.",
        "updateTask": "Update title, due date, priority, notes, or status for a task.",
        "completeTask": "Mark a specific task as completed from the database.",
        "createCalendarEvent": "Schedule a calendar event or appointment.",
        "updateCalendarEvent": "Update a calendar event timing or notes.",
        "listCalendarEvents": "List assistant-managed upcoming calendar events.",
        "draftEmail": "Create an email draft without sending it.",
        "replyToEmail": "Draft a reply email without sending it.",
        "sendEmail": "Send an email through a connected provider after confirmation.",
        "sendSms": "Send an SMS message to a resolved CRM lead.",
        "sendLeadMessage": "Send an SMS or email message to a resolved CRM lead.",
        "completeLeadTask": "Mark a lead-linked task as complete.",
        "rescheduleLeadEvent": "Move a lead-linked calendar event to a new time.",
        "createReminder": "Create a reminder task.",
        "summarizeLead": "Summarize a lead using CRM data.",
        "createLead": "Create a CRM lead from structured contact details.",
        "updateLead": "Update CRM lead fields such as email, phone, budget, timeline, source, or lead type.",
        "appendLeadNote": "Append a note to a CRM lead timeline.",
        "assignLeadOwner": "Assign or reassign a CRM lead owner within the team.",
        "addLeadTags": "Add CRM tags to a lead.",
        "removeLeadTags": "Remove CRM tags from a lead.",
        "updateLeadStage": "Move a CRM lead to a new stage or status.",
        "createLeadFollowup": "Generate a follow-up draft for a lead.",
        "attachNoteToContact": "Attach a note to a lead record.",
        "listRecentLeads": "List newly created CRM leads from today or the recent period.",
        "searchContacts": "Search CRM contacts/leads.",
        "searchInboxMessages": "Search the connected Gmail or Outlook inbox for emails by sender, address, subject, or keywords.",
        "searchCalendarEvents": "Search the connected calendar for meetings, appointments, and events using dates, names, or keywords.",
        "searchCaliforniaRealEstateKnowledgeBase": "Search the California real estate knowledge base for grounded explanations on California agency, disclosures, contracts, title, escrow, financing, compliance, workflows, and related topics.",
        "createListing": "Create a new property listing with address, price, and basic facts.",
        "searchProperties": "Search listings and properties.",
        "calculateMortgageScenario": "Calculate monthly mortgage payment details for a loan scenario.",
        "calculateAffordability": "Calculate front-end and back-end DTI affordability ratios.",
        "calculateLtv": "Calculate loan-to-value and leverage banding.",
        "estimateClosingCosts": "Estimate low, mid, and high closing-cost ranges.",
        "createProposalSpreadsheet": "Create an Excel-compatible proposal sheet and attach it to an email draft.",
        "sendProposalEmail": "Send a proposal email with the finance comparison sheet attached after confirmation.",
        "getDailyIntelligenceBrief": "Fetch the user's daily intelligence brief, including priority actions and queue counts.",
        "getDocumentContent": "Fetch the full text content or specific pages from an uploaded PDF or document using its document_id.",
        "getDealTimeline": "Aggregate lead, task, calendar, document, and CRM signals into a unified deal timeline with risks, missing actions, milestones, and next-best actions.",
        "getTransactionCoordinatorSnapshot": "Aggregate deal timeline, document coverage, obligations, missing items, and transaction health into one transaction coordinator snapshot for the active lead.",
        "analyzeDocumentIntelligence": "Classify an uploaded real estate document, run a specialized extractor, and return structured fields, deadlines, action items, and risks.",
        "compareDocumentToKnowledgeBase": "Compare an uploaded document against relevant California real estate knowledge-base concepts and return grounded coverage findings with evidence snippets.",
        "listDownloads": "List recent files from the managed downloads shelf.",
        "searchDownloads": "Search managed downloads by filename, category, or source.",
        "getLatestDownload": "Resolve the newest managed file, optionally filtered by category, source, or related entity.",
        "getDownloadMetadata": "Fetch metadata for a managed download by id.",
        "reviewManagedDownload": "Resolve a managed download from the downloads shelf, read supported contents, and return a lightweight chat review or shortlist of likely matches.",
        "reviewCurrentPage": "Review the user's current visible app page using the captured page snapshot and return a concise summary, findings, and next best actions.",
        "attachDownloadToEmail": "Attach a managed download to an existing or new email draft without exposing raw storage paths.",
        "listWalkthroughs": "List property walkthrough jobs and assets by status, listing, or lead without exposing raw storage paths.",
        "getWalkthroughStatus": "Fetch the processing status and managed metadata for a property walkthrough.",
        "getWalkthroughAssets": "Fetch managed source video, frame, thumbnail, splat, and viewer assets for a property walkthrough.",
        "getWalkthroughProcessorHealth": "Check whether ffmpeg, COLMAP, and the configured local Gaussian Splat processor are available.",
        "createWalkthroughProcessingJob": "Create an asynchronous processing job for an uploaded walkthrough video.",
        "attachWalkthroughToListing": "Attach a walkthrough to a listing or lead for reuse in listing marketing workflows.",
        "generateWalkthroughMarketingCopy": "Generate listing, email, or social copy that references a property walkthrough.",
        "createWalkthroughShareLink": "Create a controlled public tour link for a walkthrough without exposing raw storage paths.",
    }
    return [
        {
            "name": name,
            "description": descriptions.get(name, name),
            "requires_confirmation": definition.requires_confirmation,
            "input_schema": definition.input_model.model_json_schema(),
        }
        for name, definition in TOOLS.items()
    ]
