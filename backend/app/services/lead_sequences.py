from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.lead_sequence_template import LeadSequenceTemplate


DEFAULT_SEQUENCE_TEMPLATES = [
    {
        "id": "new-lead-speed-to-lead",
        "name": "New Lead Speed to Lead",
        "description": "Immediate response plus same-day and next-day touchpoints for fresh inbound leads.",
        "default_channel": "text",
        "default_tone": "friendly",
        "pause_on_reply": True,
        "stages": [
            {"label": "Immediate first response", "delay_hours": 0},
            {"label": "Same-day follow-up", "delay_hours": 4},
            {"label": "Next-day check-in", "delay_hours": 24},
            {"label": "Nurture touch", "delay_hours": 72},
        ],
    },
    {
        "id": "qualified-buyer-conversion",
        "name": "Qualified Buyer Conversion",
        "description": "Shorter cadence for qualified leads moving toward tours or consultation.",
        "default_channel": "email",
        "default_tone": "professional",
        "pause_on_reply": True,
        "stages": [
            {"label": "Qualification recap", "delay_hours": 0},
            {"label": "Book consultation", "delay_hours": 18},
            {"label": "Schedule showing", "delay_hours": 36},
        ],
    },
    {
        "id": "long-term-nurture",
        "name": "Long-Term Nurture",
        "description": "Lower-pressure nurture cadence for slower-moving or early-stage leads.",
        "default_channel": "email",
        "default_tone": "professional",
        "pause_on_reply": True,
        "stages": [
            {"label": "Market pulse", "delay_hours": 0},
            {"label": "Weekly check-in", "delay_hours": 168},
            {"label": "Monthly nurture", "delay_hours": 720},
        ],
    },
]


def ensure_sequence_templates(db: Session) -> None:
    if db.query(LeadSequenceTemplate).count():
        return
    for item in DEFAULT_SEQUENCE_TEMPLATES:
        db.add(LeadSequenceTemplate(**item))
    db.commit()


def list_sequence_templates(db: Session) -> list[LeadSequenceTemplate]:
    ensure_sequence_templates(db)
    return db.query(LeadSequenceTemplate).order_by(LeadSequenceTemplate.name.asc()).all()


def get_sequence_template(db: Session, template_id: str) -> LeadSequenceTemplate | None:
    ensure_sequence_templates(db)
    return db.query(LeadSequenceTemplate).filter(LeadSequenceTemplate.id == template_id).first()


def update_sequence_template(db: Session, template_id: str, payload: dict[str, Any]) -> LeadSequenceTemplate | None:
    template = get_sequence_template(db, template_id)
    if template is None:
        return None
    allowed = {"name", "description", "default_channel", "default_tone", "pause_on_reply", "stages"}
    for key, value in payload.items():
        if key in allowed:
            setattr(template, key, value)
    db.commit()
    db.refresh(template)
    return template


def serialize_sequence_template(template: LeadSequenceTemplate) -> dict[str, Any]:
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "default_channel": template.default_channel,
        "default_tone": template.default_tone,
        "pause_on_reply": bool(template.pause_on_reply),
        "stages": list(template.stages or []),
        "created_at": template.created_at.isoformat() if template.created_at else None,
        "updated_at": template.updated_at.isoformat() if template.updated_at else None,
    }


def build_sequence_state(
    template: LeadSequenceTemplate,
    *,
    scheduled_for: datetime | None = None,
) -> dict[str, Any]:
    stages = list(template.stages or [])
    first_step = stages[0] if stages else {"label": "Immediate first response", "delay_hours": 0}
    return {
        "template_id": template.id,
        "template": template.name,
        "enabled": True,
        "mode": None,
        "mode_override": None,
        "force_manual": False,
        "require_review": False,
        "status": "reply_needed",
        "current_step": first_step.get("label", "Immediate first response"),
        "current_step_index": 0,
        "scheduled_for": (scheduled_for or datetime.now(timezone.utc)).isoformat(),
        "touchpoints": [str(stage.get("label", "")) for stage in stages if stage.get("label")],
        "pause_on_reply": bool(template.pause_on_reply),
        "default_channel": template.default_channel,
        "default_tone": template.default_tone,
        "execution_status": "pending",
        "last_executed_at": None,
        "review_required": False,
        "review_reason": None,
        "pause_reason": None,
        "blocked_reason": None,
        "unanswered_outbound_count": 0,
        "last_guardrail_decision": None,
        "metrics": {
            "attempted": 0,
            "sent": 0,
            "delivery_failures": 0,
            "reply_detected": False,
            "last_outcome_summary": "Sequence initialized.",
        },
    }
