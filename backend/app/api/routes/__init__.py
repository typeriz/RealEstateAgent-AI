from fastapi import APIRouter
from app.api.routes import assistant, auth, automation, billing, dashboard, downloads, health, history, integrations, investments, leads, listings, mls, notifications, pipeline, proactive, recommendations, saved_views, tasks, team, transactions

router = APIRouter()

# Include all route modules
router.include_router(assistant.router, prefix="/assistant")
router.include_router(auth.router, prefix="/auth")
router.include_router(billing.router, prefix="/billing")
router.include_router(automation.router, prefix="/automation")
router.include_router(dashboard.router, prefix="/dashboard")
router.include_router(downloads.router, prefix="/downloads")
router.include_router(health.router, prefix="/health")
router.include_router(history.router, prefix="/history")
router.include_router(integrations.router, prefix="/integrations")
router.include_router(investments.router, prefix="/investments")
router.include_router(leads.router, prefix="/leads")
router.include_router(listings.router, prefix="/listings")
router.include_router(mls.router, prefix="/mls")
router.include_router(notifications.router, prefix="/notifications")
router.include_router(pipeline.router, prefix="/pipeline")
router.include_router(proactive.router, prefix="/proactive")
router.include_router(recommendations.router, prefix="/recommendations")
router.include_router(saved_views.router, prefix="/workspace/views")
router.include_router(tasks.router, prefix="/tasks")
router.include_router(team.router, prefix="/team")
router.include_router(transactions.router, prefix="/transactions")
