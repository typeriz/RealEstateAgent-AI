from __future__ import annotations

from datetime import datetime, timezone
from statistics import mean
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.models.agent_user import AgentUser
from app.models.approval_queue_item import ApprovalQueueItem
from app.models.audit_log_entry import AuditLogEntry
from app.models.automation_policy import AutomationPolicy
from app.models.lead import Lead
from app.models.lead_sequence_template import LeadSequenceTemplate
from app.models.pipeline import PipelineItem
from app.models.team import Team
from app.models.team_sequence import TeamSequence

DEFAULT_TEAM_SLUG = "local-workspace"


def default_policy_rules() -> dict[str, object]:
    return {
        "allowed_automation_mode": "review_before_send",
        "max_unanswered_messages": 2,
        "allowed_auto_send_message_types": ["first_response", "follow_up", "nurture", "appointment_booking", "check_in", "reactivation"],
        "require_approval_for_all_auto_send": False,
        "require_approval_for_risky_messages": True,
        "allowed_send_window_start": "08:00",
        "allowed_send_window_end": "19:30",
        "frequency_limit_per_day": 6,
        "sequence_limit_per_lead": 3,
        "enforce_opt_out_handling": True,
        "restricted_keywords": ["lawsuit", "guarantee", "discrimination", "steering"],
        "allow_agent_override": True,
        "safe_auto_send_enabled": False,
    }


def ensure_team_control_seed(db: Session, *, seed_default_agents: bool = False) -> Team:
    team = db.query(Team).filter(Team.slug == DEFAULT_TEAM_SLUG).first()
    if team is None:
        team = Team(name="Local Workspace", slug=DEFAULT_TEAM_SLUG, brand_label="Personal Workspace")
        db.add(team)
        db.commit()
        db.refresh(team)

    if seed_default_agents and not db.query(AgentUser).filter(AgentUser.team_id == team.id).count():
        seed_agents = [
            AgentUser(team_id=team.id, name="Demo Owner", email="demo.owner@example.test", role="admin", inherited_automation=False),
        ] if settings.single_user_mode else [
            AgentUser(team_id=team.id, name="Demo Owner", email="demo.owner@example.test", role="admin", inherited_automation=False),
            AgentUser(team_id=team.id, name="Demo Team Lead", email="demo.lead@example.test", role="team_lead", inherited_automation=False, policy_override={"allowed_automation_mode": "safe_auto_send", "safe_auto_send_enabled": True}),
            AgentUser(team_id=team.id, name="Demo Agent", email="demo.agent@example.test", role="agent"),
            AgentUser(team_id=team.id, name="Demo Associate", email="demo.associate@example.test", role="agent"),
        ]
        db.add_all(seed_agents)
        db.commit()

    if not db.query(AutomationPolicy).filter(AutomationPolicy.team_id == team.id, AutomationPolicy.scope_type == "team", AutomationPolicy.is_default.is_(True)).count():
        db.add(AutomationPolicy(team_id=team.id, scope_type="team", scope_ref=str(team.id), name="Broker Default Policy", is_default=True, rules=default_policy_rules()))
        db.commit()

    agents = list_team_agents(db, team.id)
    for lead in db.query(Lead).filter(Lead.team_id == team.id).all():
        changed = False
        if lead.assigned_agent_id is None and agents:
            agent = agents[(lead.id - 1) % len(agents)]
            lead.assigned_agent_id = agent.id
            lead.assigned_agent_email = agent.email
            lead.agent_name = agent.name
            changed = True
        if changed:
            db.add(lead)

    templates = db.query(LeadSequenceTemplate).all()
    existing_ids = {item.id for item in db.query(TeamSequence).filter(TeamSequence.team_id == team.id).all()}
    for template in templates:
        sequence_id = f"team-{template.id}"
        if sequence_id in existing_ids:
            continue
        db.add(
            TeamSequence(
                id=sequence_id,
                team_id=team.id,
                template_id=template.id,
                name=template.name,
                description=template.description,
                enforced=template.id == "new-lead-speed-to-lead",
                assignment_rule="all_inbound" if template.id == "new-lead-speed-to-lead" else "optional",
                config={
                    "default_channel": template.default_channel,
                    "default_tone": template.default_tone,
                    "pause_on_reply": bool(template.pause_on_reply),
                    "stages": list(template.stages or []),
                },
            )
        )
    db.commit()
    return team


def get_team(db: Session, team_id: int | None = None) -> Team:
    if team_id is not None:
        team = db.query(Team).filter(Team.id == team_id).first()
        if team is not None:
            return team
    seeded_team = ensure_team_control_seed(db)
    if team_id is not None and seeded_team.id != team_id:
        team = Team(id=team_id, name=f"Team {team_id}", slug=f"team-{team_id}", brand_label="Broker Control Center")
        db.add(team)
        db.commit()
        db.refresh(team)
        return team
    return seeded_team


def list_team_agents(db: Session, team_id: int) -> list[AgentUser]:
    return db.query(AgentUser).filter(AgentUser.team_id == team_id).order_by(AgentUser.name.asc()).all()


def get_default_policy(db: Session, team_id: int) -> AutomationPolicy:
    policy = db.query(AutomationPolicy).filter(AutomationPolicy.team_id == team_id, AutomationPolicy.scope_type == "team", AutomationPolicy.is_default.is_(True)).first()
    if policy is None:
        policy = AutomationPolicy(team_id=team_id, scope_type="team", scope_ref=str(team_id), name="Broker Default Policy", is_default=True, rules=default_policy_rules())
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return policy


def resolve_policy_rules(db: Session, *, team_id: int, agent_id: int | None = None, lead: Lead | None = None) -> dict[str, object]:
    rules = dict(default_policy_rules())
    rules.update(get_default_policy(db, team_id).rules or {})
    if agent_id is not None:
        agent = db.query(AgentUser).filter(AgentUser.id == agent_id, AgentUser.team_id == team_id).first()
        if agent and not bool(agent.inherited_automation) and bool(rules.get("allow_agent_override", True)):
            rules.update(agent.policy_override or {})
    if lead is not None and dict(lead.follow_up_sequence or {}).get("mode_override"):
        rules["allowed_automation_mode"] = dict(lead.follow_up_sequence or {})["mode_override"]
    return rules


def rules_to_automation_preferences(rules: dict[str, object], *, agent_key: str) -> dict[str, object]:
    return {
        "agent_key": agent_key,
        "quiet_hours_enabled": True,
        "quiet_hours_start": str(rules.get("allowed_send_window_end", "19:30")),
        "quiet_hours_end": str(rules.get("allowed_send_window_start", "08:00")),
        "escalation_delay_hours": 24,
        "sla_enabled": True,
        "recurring_task_generation_enabled": True,
        "allow_weekend_automation": True,
        "automation_aggressiveness": "balanced",
        "automation_mode": rules.get("allowed_automation_mode", "review_before_send"),
        "safe_auto_send_enabled": bool(rules.get("safe_auto_send_enabled", False)),
        "max_unanswered_outbound": int(rules.get("max_unanswered_messages", 2)),
        "human_review_on_financing": bool(rules.get("require_approval_for_risky_messages", True)),
        "human_review_on_negative_sentiment": bool(rules.get("require_approval_for_risky_messages", True)),
        "stage_sla_hours": {"new": 4, "contacted": 24, "touring": 12, "offer": 8, "pending": 24},
        "allowed_auto_send_message_types": list(rules.get("allowed_auto_send_message_types", [])),
        "require_approval_for_all_auto_send": bool(rules.get("require_approval_for_all_auto_send", False)),
        "frequency_limit_per_day": int(rules.get("frequency_limit_per_day", 6)),
        "sequence_limit_per_lead": int(rules.get("sequence_limit_per_lead", 3)),
        "restricted_keywords": list(rules.get("restricted_keywords", [])),
    }


def resolve_automation_preferences_for_lead(db: Session, lead: Lead) -> dict[str, object]:
    team = get_team(db, lead.team_id)
    return rules_to_automation_preferences(
        resolve_policy_rules(db, team_id=team.id, agent_id=lead.assigned_agent_id, lead=lead),
        agent_key=lead.assigned_agent_email or f"agent-{lead.assigned_agent_id or 'unassigned'}",
    )


def create_agent_user(db: Session, team_id: int, *, name: str, email: str, role: str) -> AgentUser:
    agent = AgentUser(team_id=team_id, name=name, email=email, role=role, inherited_automation=role == "agent")
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def update_agent_user(db: Session, team_id: int, agent_id: int, payload: dict[str, object]) -> AgentUser:
    agent = db.query(AgentUser).filter(AgentUser.team_id == team_id, AgentUser.id == agent_id).first()
    if agent is None:
        raise ValueError("Agent not found")
    for key in {"name", "email", "role", "is_active", "inherited_automation", "policy_override"}:
        if key in payload and payload[key] is not None:
            setattr(agent, key, payload[key])
    db.commit()
    db.refresh(agent)
    return agent


def update_team_policy(db: Session, team_id: int, payload: dict[str, object]) -> AutomationPolicy:
    policy = get_default_policy(db, team_id)
    rules = dict(default_policy_rules())
    rules.update(policy.rules or {})
    rules.update(payload)
    policy.rules = rules
    db.commit()
    db.refresh(policy)
    return policy


def update_team_sequence(db: Session, team_id: int, sequence_id: str, payload: dict[str, object]) -> TeamSequence:
    item = db.query(TeamSequence).filter(TeamSequence.team_id == team_id, TeamSequence.id == sequence_id).first()
    if item is None:
        raise ValueError("Sequence not found")
    for key in {"name", "description", "enforced", "assignment_rule"}:
        if key in payload:
            setattr(item, key, payload[key])
    config = dict(item.config or {})
    for key in {"default_channel", "default_tone", "pause_on_reply", "stages"}:
        if key in payload:
            config[key] = payload[key]
    item.config = config
    template = db.query(LeadSequenceTemplate).filter(LeadSequenceTemplate.id == item.template_id).first()
    if template is not None:
        template.name = item.name
        template.description = item.description
        template.default_channel = str(config.get("default_channel", template.default_channel))
        template.default_tone = str(config.get("default_tone", template.default_tone))
        template.pause_on_reply = bool(config.get("pause_on_reply", template.pause_on_reply))
        template.stages = list(config.get("stages", template.stages or []))
    db.commit()
    db.refresh(item)
    return item


def assign_lead_to_agent(db: Session, team_id: int, lead_id: int, agent_id: int) -> Lead:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.team_id == team_id).first()
    agent = db.query(AgentUser).filter(AgentUser.id == agent_id, AgentUser.team_id == team_id).first()
    if lead is None or agent is None:
        raise ValueError("Lead or agent not found")
    lead.team_id = team_id
    lead.assigned_agent_id = agent.id
    lead.assigned_agent_email = agent.email
    lead.agent_name = agent.name
    db.commit()
    db.refresh(lead)
    return lead


def upsert_approval_queue_item(db: Session, *, team_id: int, lead: Lead, draft_id: str, review_reason: str, message_preview: str, priority: str = "medium") -> ApprovalQueueItem:
    queue_id = f"approval-{lead.id}-{draft_id}"
    item = db.query(ApprovalQueueItem).filter(ApprovalQueueItem.id == queue_id).first()
    if item is None:
        item = ApprovalQueueItem(id=queue_id, team_id=team_id, lead_id=lead.id, draft_id=draft_id, assigned_agent_id=lead.assigned_agent_id, status="pending", priority=priority, review_reason=review_reason, message_preview=message_preview[:280])
        db.add(item)
    else:
        item.assigned_agent_id = lead.assigned_agent_id
        item.status = "pending"
        item.priority = priority
        item.review_reason = review_reason
        item.message_preview = message_preview[:280]
    db.commit()
    db.refresh(item)
    return item


def resolve_approval_queue_item(db: Session, lead_id: int, draft_id: str, *, action: str, resolver_name: str | None = None) -> None:
    item = db.query(ApprovalQueueItem).filter(ApprovalQueueItem.id == f"approval-{lead_id}-{draft_id}").first()
    if item is None:
        return
    item.status = {"approve": "approved", "edit": "approved", "reject": "rejected", "pause": "paused", "manual": "manual_only"}.get(action, action)
    item.resolver_name = resolver_name
    item.resolved_at = datetime.now(timezone.utc)
    db.commit()


def append_audit_log(db: Session, *, team_id: int, lead_id: int | None, assigned_agent_id: int | None, event_type: str, summary: str, decision: str | None = None, payload: dict[str, object] | None = None) -> AuditLogEntry:
    entry = AuditLogEntry(id=f"audit-{uuid4().hex[:12]}", team_id=team_id, lead_id=lead_id, assigned_agent_id=assigned_agent_id, event_type=event_type, decision=decision, summary=summary, payload=payload or {})
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def list_audit_entries(db: Session, team_id: int, *, limit: int = 40) -> list[AuditLogEntry]:
    return db.query(AuditLogEntry).filter(AuditLogEntry.team_id == team_id).order_by(AuditLogEntry.created_at.desc()).limit(limit).all()


def serialize_policy(policy: AutomationPolicy) -> dict[str, object]:
    rules = dict(default_policy_rules())
    rules.update(policy.rules or {})
    rules["team_id"] = policy.team_id
    rules["name"] = policy.name
    rules["updated_at"] = policy.updated_at.isoformat() if policy.updated_at else None
    return rules


def serialize_sequence(item: TeamSequence, template: LeadSequenceTemplate | None) -> dict[str, object]:
    config = dict(item.config or {})
    return {
        "id": item.id,
        "template_id": item.template_id,
        "name": item.name,
        "description": item.description,
        "enforced": bool(item.enforced),
        "assignment_rule": item.assignment_rule,
        "default_channel": config.get("default_channel") or (template.default_channel if template else "email"),
        "default_tone": config.get("default_tone") or (template.default_tone if template else "professional"),
        "pause_on_reply": bool(config.get("pause_on_reply", template.pause_on_reply if template else True)),
        "stages": list(config.get("stages") or (template.stages if template else [])),
    }


def serialize_agent(db: Session, team_id: int, agent: AgentUser, leads: list[Lead]) -> dict[str, object]:
    agent_leads = [lead for lead in leads if lead.assigned_agent_id == agent.id]
    contacted = [lead for lead in agent_leads if lead.last_contacted_at]
    converted = [lead for lead in agent_leads if lead.status in {"appointment_set", "touring", "offer", "closed"}]
    appointments = [lead for lead in agent_leads if lead.status in {"appointment_set", "touring"}]
    response_gaps = [max((lead.last_contacted_at - lead.created_at).total_seconds() / 3600, 0) for lead in contacted if lead.created_at and lead.last_contacted_at]
    pipeline_value = float(
        sum(
            item.deal_value or 0
            for item in db.query(PipelineItem)
            .filter(PipelineItem.team_id == team_id, PipelineItem.lead_id.in_([lead.id for lead in agent_leads] or [-1]))
            .all()
        )
    )
    rules = resolve_policy_rules(db, team_id=team_id, agent_id=agent.id)
    return {
        "id": agent.id,
        "team_id": team_id,
        "name": agent.name,
        "email": agent.email,
        "role": agent.role,
        "is_active": bool(agent.is_active),
        "leads_assigned": len(agent_leads),
        "response_time_hours": round(mean(response_gaps), 1) if response_gaps else 0.0,
        "reply_rate": round((len(contacted) / len(agent_leads)) * 100, 1) if agent_leads else 0.0,
        "conversion_rate": round((len(converted) / len(agent_leads)) * 100, 1) if agent_leads else 0.0,
        "appointments_booked": len(appointments),
        "pipeline_value": pipeline_value,
        "automation_settings": {"inherited": bool(agent.inherited_automation), "effective_mode": str(rules.get("allowed_automation_mode", "review_before_send")), "policy_override": agent.policy_override or {}},
    }


def build_team_control_center(db: Session, current_user: AuthenticatedUser) -> dict[str, object]:
    if current_user.role not in {"broker", "admin", "team_lead"}:
        raise PermissionError("Insufficient permissions")
    team = get_team(db, current_user.team_id)
    leads = db.query(Lead).filter(Lead.team_id == team.id).order_by(Lead.created_at.desc()).all()
    agents = list_team_agents(db, team.id)
    actor = next((item for item in agents if item.email.lower() == current_user.email.lower()), None)
    if actor is None:
        actor = AgentUser(
            id=current_user.id,
            team_id=team.id,
            name=current_user.full_name or current_user.username,
            email=current_user.email,
            role="admin" if current_user.role == "broker" else current_user.role,
            inherited_automation=current_user.role == "agent",
            is_active=current_user.is_active,
        )
    if current_user.role == "agent":
        leads = [lead for lead in leads if lead.assigned_agent_id == current_user.id or lead.assigned_agent_email == current_user.email]
    leaderboard = [serialize_agent(db, team.id, agent, leads) for agent in agents]
    leaderboard.sort(key=lambda item: (item["conversion_rate"], item["pipeline_value"]), reverse=True)
    queue = db.query(ApprovalQueueItem).filter(ApprovalQueueItem.team_id == team.id, ApprovalQueueItem.status == "pending").order_by(ApprovalQueueItem.created_at.desc()).all()
    approval_queue = [{
        "id": item.id,
        "lead_id": item.lead_id,
        "lead_name": next((lead.lead_name for lead in leads if lead.id == item.lead_id), f"Lead {item.lead_id}"),
        "assigned_agent_name": next((agent.name for agent in agents if agent.id == item.assigned_agent_id), None),
        "assigned_agent_id": item.assigned_agent_id,
        "draft_id": item.draft_id,
        "status": item.status,
        "priority": item.priority,
        "review_reason": item.review_reason,
        "message_preview": item.message_preview,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "action_path": f"/leads/{item.lead_id}",
    } for item in queue]
    sequences = [serialize_sequence(item, db.query(LeadSequenceTemplate).filter(LeadSequenceTemplate.id == item.template_id).first()) for item in db.query(TeamSequence).filter(TeamSequence.team_id == team.id).order_by(TeamSequence.name.asc()).all()]
    audits = [{
        "id": entry.id,
        "team_id": entry.team_id,
        "lead_id": entry.lead_id,
        "assigned_agent_id": entry.assigned_agent_id,
        "event_type": entry.event_type,
        "decision": entry.decision,
        "summary": entry.summary,
        "payload": entry.payload or {},
        "created_at": entry.created_at.isoformat() if entry.created_at else datetime.now(timezone.utc).isoformat(),
    } for entry in list_audit_entries(db, team.id)]
    contacted = [lead for lead in leads if lead.last_contacted_at]
    converted = [lead for lead in leads if lead.status in {"appointment_set", "touring", "offer", "closed"}]
    appointments = [lead for lead in leads if lead.status in {"appointment_set", "touring"}]
    response_times = [max((lead.last_contacted_at - lead.created_at).total_seconds() / 3600, 0) for lead in contacted if lead.created_at and lead.last_contacted_at]
    ownership = [{
        "lead_id": lead.id,
        "lead_name": lead.lead_name,
        "stage": lead.status,
        "heat_score": str((lead.score_details or {}).get("category", "cold")) if isinstance(lead.score_details, dict) else "cold",
        "assigned_agent_id": lead.assigned_agent_id,
        "assigned_agent_name": next((agent.name for agent in agents if agent.id == lead.assigned_agent_id), lead.agent_name),
        "assigned_agent_email": lead.assigned_agent_email,
        "broker_visibility": "read_write" if actor.role in {"admin", "team_lead"} else "assigned_only",
        "action_path": f"/leads/{lead.id}",
    } for lead in leads[:18]]
    return {
        "team_id": team.id,
        "team_name": team.name,
        "acting_as": serialize_agent(db, team.id, actor, leads),
        "can_manage_team": actor.role in {"admin", "team_lead"},
        "performance": {
            "total_leads": len(leads),
            "hot_leads": len([lead for lead in leads if isinstance(lead.score_details, dict) and lead.score_details.get("category") == "hot"]),
            "pending_review": len(approval_queue),
            "avg_response_time_hours": round(mean(response_times), 1) if response_times else 0.0,
            "team_reply_rate": round((len(contacted) / len(leads)) * 100, 1) if leads else 0.0,
            "team_conversion_rate": round((len(converted) / len(leads)) * 100, 1) if leads else 0.0,
            "appointments_booked": len(appointments),
            "pipeline_value": float(
                sum(
                    item.deal_value or 0
                    for item in db.query(PipelineItem)
                    .filter(PipelineItem.team_id == team.id, PipelineItem.lead_id.in_([lead.id for lead in leads] or [-1]))
                    .all()
                )
            ),
            "automation_sent": len([entry for entry in audits if entry["decision"] == "auto_send"]),
            "automation_reviewed": len([entry for entry in audits if entry["event_type"] == "approval_decision"]),
        },
        "leaderboard": leaderboard,
        "policy": serialize_policy(get_default_policy(db, team.id)),
        "approval_queue": approval_queue,
        "lead_ownership": ownership,
        "sequences": sequences,
        "audit_log": audits,
        "team_trends": [
            {"label": "Reply Rate", "value": round((len(contacted) / len(leads)) * 100, 1) if leads else 0.0},
            {"label": "Conversion Rate", "value": round((len(converted) / len(leads)) * 100, 1) if leads else 0.0},
            {"label": "Approval Queue", "value": float(len(approval_queue))},
            {"label": "Appointments", "value": float(len(appointments))},
        ],
    }
