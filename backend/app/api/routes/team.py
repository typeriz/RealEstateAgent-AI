from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.auth import require_current_user, require_roles
from app.core.database import get_db
from app.core.product_mode import ensure_multi_user_enabled
from app.db.leads_dao import get_lead_by_id
from app.models.lead import Lead
from app.models.lead_sequence_template import LeadSequenceTemplate
from app.models.team_sequence import TeamSequence
from app.schemas.team import (
    AgentUserCreateRequest,
    AgentUserResponse,
    AgentUserUpdateRequest,
    ApprovalQueueDecisionRequest,
    ApprovalQueueItemResponse,
    AuditLogEntryResponse,
    LeadAssignRequest,
    LeadOwnershipResponse,
    TeamControlCenterResponse,
    TeamPolicyResponse,
    TeamPolicyUpdateRequest,
    TeamSequenceResponse,
    TeamSequenceUpdateRequest,
)
from app.services.lead_autosend import resolve_review_queue_item
from app.services.billing import require_billing_feature
from app.services.team_control import (
    append_audit_log,
    assign_lead_to_agent,
    build_team_control_center,
    create_agent_user,
    get_default_policy,
    get_team,
    list_audit_entries,
    list_team_agents,
    resolve_approval_queue_item,
    serialize_agent,
    serialize_policy,
    serialize_sequence,
    update_agent_user,
    update_team_policy,
    update_team_sequence,
)


router = APIRouter(
    prefix="/team",
    tags=["team"],
    dependencies=[Depends(ensure_multi_user_enabled)],
)


@router.get("/control-center", response_model=TeamControlCenterResponse)
def get_team_control_center(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    try:
        return TeamControlCenterResponse(**build_team_control_center(db, current_user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/agents", response_model=list[AgentUserResponse])
def get_team_agents(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    leads = db.query(Lead).filter(Lead.team_id == team.id).all()
    return [AgentUserResponse(**serialize_agent(db, team.id, agent, leads)) for agent in list_team_agents(db, team.id)]


@router.post("/agents", response_model=AgentUserResponse)
def create_team_agent(request: AgentUserCreateRequest, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    ensure_multi_user_enabled()
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    leads = db.query(Lead).filter(Lead.team_id == team.id).all()
    agent = create_agent_user(db, team.id, name=request.name, email=request.email, role=request.role)
    return AgentUserResponse(**serialize_agent(db, team.id, agent, leads))


@router.put("/agents/{agent_id}", response_model=AgentUserResponse)
def update_team_agent(agent_id: int, request: AgentUserUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    leads = db.query(Lead).filter(Lead.team_id == team.id).all()
    try:
        agent = update_agent_user(db, team.id, agent_id, request.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AgentUserResponse(**serialize_agent(db, team.id, agent, leads))


@router.get("/policy", response_model=TeamPolicyResponse)
def get_team_policy(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    return TeamPolicyResponse(**serialize_policy(get_default_policy(db, team.id)))


@router.put("/policy", response_model=TeamPolicyResponse)
def update_team_policy_route(request: TeamPolicyUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    policy = update_team_policy(db, team.id, request.model_dump(exclude_none=True))
    return TeamPolicyResponse(**serialize_policy(policy))


@router.get("/sequences", response_model=list[TeamSequenceResponse])
def get_team_sequences(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    templates = {item.id: item for item in db.query(LeadSequenceTemplate).all()}
    items = db.query(TeamSequence).filter(TeamSequence.team_id == team.id).order_by(TeamSequence.name.asc()).all()
    return [TeamSequenceResponse(**serialize_sequence(item, templates.get(item.template_id))) for item in items]


@router.put("/sequences/{sequence_id}", response_model=TeamSequenceResponse)
def update_team_sequence_route(sequence_id: str, request: TeamSequenceUpdateRequest, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    try:
        item = update_team_sequence(db, team.id, sequence_id, request.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    template = db.query(LeadSequenceTemplate).filter(LeadSequenceTemplate.id == item.template_id).first()
    return TeamSequenceResponse(**serialize_sequence(item, template))


@router.get("/approval-queue", response_model=list[ApprovalQueueItemResponse])
def get_team_approval_queue(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "approvals")
    center = build_team_control_center(db, current_user)
    return [ApprovalQueueItemResponse(**item) for item in center["approval_queue"]]


@router.post("/approval-queue/{lead_id}/{draft_id}", response_model=list[ApprovalQueueItemResponse])
def resolve_team_approval_queue(
    lead_id: int,
    draft_id: str,
    request: ApprovalQueueDecisionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead")),
):
    action_map = {"approve": "approve_send", "reject": "discard", "edit": "approve_send", "pause": "pause_automation"}
    lead = get_lead_by_id(db, lead_id, team_id=current_user.team_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    require_billing_feature(db, current_user, "approvals")
    if request.edited_body:
        drafts = list(lead.followup_drafts or [])
        for draft in drafts:
            if str(draft.get("id")) == draft_id:
                draft["body"] = request.edited_body
        lead.followup_drafts = drafts
        db.commit()
    try:
        resolve_review_queue_item(db, lead_id=lead_id, draft_id=draft_id, action=action_map[request.action], provider=None)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    resolve_approval_queue_item(db, lead_id, draft_id, action=request.action, resolver_name=request.resolver_name)
    team = get_team(db, current_user.team_id)
    append_audit_log(
        db,
        team_id=team.id,
        lead_id=lead.id,
        assigned_agent_id=lead.assigned_agent_id,
        event_type="approval_decision",
        decision=request.action,
        summary=f"{request.action.title()} review item for {lead.lead_name}.",
        payload={"draft_id": draft_id, "resolver_name": request.resolver_name, "edited_body": bool(request.edited_body)},
    )
    center = build_team_control_center(db, current_user)
    return [ApprovalQueueItemResponse(**item) for item in center["approval_queue"]]


@router.get("/lead-ownership", response_model=list[LeadOwnershipResponse])
def get_lead_ownership(db: Session = Depends(get_db), current_user=Depends(require_current_user)):
    require_billing_feature(db, current_user, "team_control")
    center = build_team_control_center(db, current_user)
    return [LeadOwnershipResponse(**item) for item in center["lead_ownership"]]


@router.post("/leads/{lead_id}/assign", response_model=LeadOwnershipResponse)
def assign_team_lead(lead_id: int, request: LeadAssignRequest, db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    try:
        lead = assign_lead_to_agent(db, team.id, lead_id, request.agent_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    agent = next((item for item in list_team_agents(db, team.id) if item.id == lead.assigned_agent_id), None)
    return LeadOwnershipResponse(
        lead_id=lead.id,
        lead_name=lead.lead_name,
        stage=lead.status,
        heat_score=str((lead.score_details or {}).get("category", "cold")) if isinstance(lead.score_details, dict) else "cold",
        assigned_agent_id=lead.assigned_agent_id,
        assigned_agent_name=agent.name if agent else lead.agent_name,
        assigned_agent_email=lead.assigned_agent_email,
        broker_visibility="read_write",
        action_path=f"/leads/{lead.id}",
    )


@router.get("/audit-log", response_model=list[AuditLogEntryResponse])
def get_team_audit_log(db: Session = Depends(get_db), current_user=Depends(require_roles("broker", "team_lead"))):
    require_billing_feature(db, current_user, "team_control")
    team = get_team(db, current_user.team_id)
    return [
        AuditLogEntryResponse(
            id=item.id,
            team_id=item.team_id,
            lead_id=item.lead_id,
            assigned_agent_id=item.assigned_agent_id,
            event_type=item.event_type,
            decision=item.decision,
            summary=item.summary,
            payload=item.payload or {},
            created_at=item.created_at.isoformat() if item.created_at else "",
        )
        for item in list_audit_entries(db, team.id)
    ]
