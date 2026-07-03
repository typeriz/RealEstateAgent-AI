from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import assistant, auth, automation, billing, dashboard, downloads, health, history, integrations, investments, leads, listings, mls, notifications, pipeline, proactive, recommendations, saved_views, tasks, team, transactions
from app.core.config import PRIVATE_DEV_CORS_ORIGIN_REGEX, settings
from app.core.database import SessionLocal, initialize_database
from app.db.seed import seed_core_data, seed_demo_data
from app.middleware.auth_context import AuthContextMiddleware
from app.middleware.security import RateLimitMiddleware
from app.models import (
    ActionConfidenceScore,
    ActionFeedbackEvent,
    AgentActionOutcome,
    AgentLearningProfile,
    AssistantAction,
    AssistantAttachment,
    AssistantCalendarEvent,
    AssistantEmailDraft,
    AssistantEmailDraftAttachment,
    AssistantMessage,
    AssistantPreference,
    AssistantProposalSheet,
    AssistantSession,
    AgentRun,
    AgentRunStep,
    Investment,
    Lead,
    MailSignatureSettings,
    LeadInteractionProfile,
    LeadInteraction,
    LeadSequenceTemplate,
    MessagePatternStats,
    Team,
    AgentUser,
    AutomationPolicy,
    TeamSequence,
    ApprovalQueueItem,
    AuditLogEntry,
    BillingCustomer,
    Subscription,
    UsageRecord,
    Listing,
    MlsOpportunity,
    PipelineItem,
    Task,
    Document,
    ManagedDownload,
    PolicyBundle,
    PolicyBundleActivation,
    PolicyEvalRun,
    PolicyEvalCaseResult,
    PolicyLesson,
)
from app.db.models import User
from app.db.models import AuthSession, InviteToken
from app.services.listing_media import STATIC_DIR, ensure_upload_dir
from app.services.automation_worker import start_automation_worker, stop_automation_worker
from app.services.downloads import ensure_downloads_dir

ensure_upload_dir()
ensure_downloads_dir()


class PublicUploadStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        normalized = path.replace("\\", "/")
        if normalized == "assistant" or normalized.startswith("assistant/"):
            raise StarletteHTTPException(status_code=404)
        return await super().get_response(path, scope)


def initialize_schema() -> None:
    initialize_database()

@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_schema()
    with SessionLocal() as db:
        if settings.seed_demo_data:
            seed_demo_data(db)
        else:
            seed_core_data(db)
    start_automation_worker()
    yield
    stop_automation_worker()

app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Premium real-estate productivity dashboard for listings, leads, and investment workflow.",
    lifespan=lifespan,
)

app.add_middleware(AuthContextMiddleware)
app.add_middleware(RateLimitMiddleware, max_requests=400, window_seconds=60)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=PRIVATE_DEV_CORS_ORIGIN_REGEX if settings.app_env.lower() != "production" else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", PublicUploadStaticFiles(directory=STATIC_DIR / "uploads"), name="uploads")

app.include_router(health.router, prefix="/api")
app.include_router(assistant.router, prefix="/api")
app.include_router(listings.router, prefix="/api")
app.include_router(mls.router, prefix="/api")
app.include_router(leads.router, prefix="/api")
app.include_router(investments.router, prefix="/api")
app.include_router(history.router, prefix="/api")
app.include_router(integrations.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(billing.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(downloads.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(pipeline.router, prefix="/api")
app.include_router(proactive.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(saved_views.router, prefix="/api")
app.include_router(automation.router, prefix="/api")
app.include_router(team.router, prefix="/api")
app.include_router(transactions.router, prefix="/api")


@app.get("/")
def root() -> dict[str, str]:
    return {"name": settings.app_name, "status": "ok"}
