from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.core.auth import require_current_user, require_roles
from app.core.config import settings
from app.db.automation_preferences import DEFAULT_AGENT_KEY, get_automation_preferences, update_automation_preferences
from app.schemas.automation import (
    AutomationMode,
    AutomationPreferencesResponse,
    AutomationPreferencesUpdateRequest,
    AutomationProviderSetupResponse,
    AutomationReviewQueueItemResponse,
    AutomationWorkerUpdateRequest,
    LeadAutomationPerformanceResponse,
)
from app.schemas.policy_lab import (
    ActivePolicyBundleResponse,
    PolicyCandidateListResponse,
    PolicyEvalRunResponse,
    RunPolicyEvaluationRequest,
)
from app.db.automation_log import build_automation_analytics, list_automation_events
from app.schemas.automation_events import AutomationAnalyticsResponse, AutomationEventResponse, AutomationWorkerStatusResponse
from app.services.automation_reporting import build_lead_automation_performance
from app.services.billing import require_billing_feature
from app.services.lead_autosend import build_review_queue
from app.services.automation_worker import get_worker_status, run_automation_cycle, update_worker_status
from app.services.policy_lab import (
    get_active_policy_bundle_view,
    list_candidate_bundles,
    promote_policy_bundle,
    rollback_policy_bundle,
    run_policy_evaluation,
)
from app.core.database import get_db
from sqlalchemy.orm import Session


router = APIRouter(prefix="/automation", tags=["automation"])


@router.get("/preferences", response_model=AutomationPreferencesResponse)
def get_automation_preferences_route(
    agent_key: str = Query(default=DEFAULT_AGENT_KEY),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "automation_center")
    return AutomationPreferencesResponse(**get_automation_preferences(agent_key))


@router.put("/preferences", response_model=AutomationPreferencesResponse)
def update_automation_preferences_route(
    request: AutomationPreferencesUpdateRequest,
    agent_key: str = Query(default=DEFAULT_AGENT_KEY),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead")),
):
    require_billing_feature(db, current_user, "automation_center")
    return AutomationPreferencesResponse(**update_automation_preferences(agent_key, request.model_dump(exclude_none=True)))


@router.get("/analytics", response_model=AutomationAnalyticsResponse)
def get_automation_analytics_route(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    return AutomationAnalyticsResponse(**build_automation_analytics())


@router.get("/logs", response_model=list[AutomationEventResponse])
def list_automation_logs_route(limit: int = Query(default=40, ge=1, le=200), event_type: str | None = Query(default=None), db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    return [AutomationEventResponse(**item) for item in list_automation_events(limit=limit, event_type=event_type)]


@router.get("/worker-status", response_model=AutomationWorkerStatusResponse)
def get_automation_worker_status_route(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    return AutomationWorkerStatusResponse(**get_worker_status())


@router.put("/worker-status", response_model=AutomationWorkerStatusResponse)
def update_automation_worker_status_route(request: AutomationWorkerUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_execution")
    try:
        return AutomationWorkerStatusResponse(**update_worker_status(enabled=request.enabled, interval_seconds=request.interval_seconds))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/run")
def run_automation_cycle_route(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_execution")
    run_automation_cycle()
    return {"ok": True, "worker": get_worker_status()}


@router.get("/provider-status", response_model=AutomationProviderSetupResponse)
def get_provider_status_route(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "automation_center")
    preferences = get_automation_preferences(DEFAULT_AGENT_KEY)
    return AutomationProviderSetupResponse(
        shared_webhook_secret_configured=bool(settings.lead_webhook_secret),
        facebook_signature_ready=bool(settings.facebook_app_secret),
        twilio_signature_ready=bool(settings.twilio_auth_token),
        twilio_send_ready=bool(settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number),
        auto_send_enabled=preferences.get("automation_mode") == "safe_auto_send" and bool(preferences.get("safe_auto_send_enabled")),
        docs_path="/docs/lead-webhook-examples.md",
        endpoints={
            "website": f"{settings.backend_base_url}/api/leads/webhooks/website",
            "zillow": f"{settings.backend_base_url}/api/leads/webhooks/zillow",
            "facebook": f"{settings.backend_base_url}/api/leads/webhooks/facebook",
            "twilio_sms": f"{settings.backend_base_url}/api/integrations/sms/twilio/webhook",
        },
        cards=[
            {
                "id": "shared",
                "label": "Shared webhook",
                "status": "configured" if settings.lead_webhook_secret else "missing",
                "checklist": [
                    {"label": "LEAD_WEBHOOK_SECRET", "configured": bool(settings.lead_webhook_secret)},
                    {"label": "BACKEND_BASE_URL", "configured": bool(settings.backend_base_url)},
                ],
            },
            {
                "id": "facebook",
                "label": "Facebook",
                "status": "configured" if settings.facebook_app_secret else "missing",
                "checklist": [
                    {"label": "FACEBOOK_APP_SECRET", "configured": bool(settings.facebook_app_secret)},
                    {"label": "BACKEND_BASE_URL", "configured": bool(settings.backend_base_url)},
                ],
            },
            {
                "id": "twilio",
                "label": "Twilio",
                "status": "configured" if settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number else "partial",
                "checklist": [
                    {"label": "TWILIO_ACCOUNT_SID", "configured": bool(settings.twilio_account_sid)},
                    {"label": "TWILIO_AUTH_TOKEN", "configured": bool(settings.twilio_auth_token)},
                    {"label": "TWILIO_PHONE_NUMBER", "configured": bool(settings.twilio_phone_number)},
                    {"label": "BACKEND_BASE_URL", "configured": bool(settings.backend_base_url)},
                ],
            },
        ],
    )


@router.get("/performance", response_model=list[LeadAutomationPerformanceResponse])
def get_automation_performance_route(
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user=Depends(require_current_user),
):
    require_billing_feature(db, current_user, "automation_center")
    return [
        LeadAutomationPerformanceResponse(**item)
        for item in build_lead_automation_performance(
            db,
            search=search,
            status=status,
            limit=limit,
            team_id=current_user.team_id,
        )
    ]


@router.get("/review-queue", response_model=list[AutomationReviewQueueItemResponse])
def get_review_queue_route(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "approvals")
    return [AutomationReviewQueueItemResponse(**item) for item in build_review_queue(db, team_id=current_user.team_id)]


@router.get("/policy/active", response_model=ActivePolicyBundleResponse)
def get_active_policy_bundle_route(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    return get_active_policy_bundle_view(db, current_user.team_id)


@router.get("/policy/candidates", response_model=PolicyCandidateListResponse)
def list_policy_candidates_route(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    return list_candidate_bundles(db, current_user.team_id)


@router.post("/policy/evaluations/run", response_model=PolicyEvalRunResponse)
def run_policy_evaluation_route(
    request: RunPolicyEvaluationRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead")),
):
    require_billing_feature(db, current_user, "automation_center")
    try:
        return run_policy_evaluation(
            db,
            team_id=current_user.team_id,
            initiated_by_user_id=current_user.id,
            bundle_id=request.bundle_id if request is not None else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/policy/{bundle_id}/promote", response_model=ActivePolicyBundleResponse)
def promote_policy_bundle_route(bundle_id: str, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    try:
        return promote_policy_bundle(db, team_id=current_user.team_id, bundle_id=bundle_id, activated_by_user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/policy/{bundle_id}/rollback", response_model=ActivePolicyBundleResponse)
def rollback_policy_bundle_route(bundle_id: str, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "automation_center")
    try:
        return rollback_policy_bundle(
            db,
            team_id=current_user.team_id,
            activated_by_user_id=current_user.id,
            expected_current_bundle_id=bundle_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
