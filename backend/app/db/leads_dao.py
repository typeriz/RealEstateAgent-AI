from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.models.lead import Lead


def get_lead_by_id(db: Session, lead_id: int, team_id: int | None = None) -> Lead | None:
    query = db.query(Lead).filter(Lead.id == lead_id)
    if team_id is not None:
        query = query.filter(Lead.team_id == team_id)
    return query.first()


def get_all_leads(
    db: Session,
    team_id: int | None = None,
    *,
    stage: str | None = None,
    search: str | None = None,
    assigned_agent_id: int | None = None,
    assigned_agent_email: str | None = None,
) -> list[Lead]:
    query = db.query(Lead)
    if team_id is not None:
        query = query.filter(Lead.team_id == team_id)
    if stage:
        query = query.filter(Lead.status == stage)
    if assigned_agent_id is not None or assigned_agent_email:
        assignment_filters = []
        if assigned_agent_id is not None:
            assignment_filters.append(Lead.assigned_agent_id == assigned_agent_id)
        if assigned_agent_email:
            assignment_filters.append(func.lower(Lead.assigned_agent_email) == assigned_agent_email.lower())
        query = query.filter(or_(*assignment_filters))
    if search:
        needle = search.strip()
        if needle:
            like_term = f"%{needle}%"
            query = query.filter(
                or_(
                    Lead.lead_name.ilike(like_term),
                    Lead.email.ilike(like_term),
                    Lead.property_address.ilike(like_term),
                    Lead.preferences.ilike(like_term),
                )
            )
    return query.order_by(Lead.created_at.desc()).all()


def create_lead(db: Session, lead_data: dict) -> Lead:
    lead = Lead(**lead_data)
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def update_lead(db: Session, lead_id: int, update_data: dict) -> Lead | None:
    lead = get_lead_by_id(db, lead_id)
    if lead is None:
        return None

    # Define allowed fields for updates
    allowed_fields = {
        'lead_name', 'lead_message', 'property_address', 'agent_name', 'reply',
        'email', 'status', 'source', 'budget', 'phone', 'preferences', 'notes',
        'last_contacted_at', 'next_follow_up_at', 'team_id', 'assigned_agent_id',
        'assigned_agent_email', 'tags', 'qualification_summary'
    }

    # Validate and sanitize input data
    for key, value in update_data.items():
        # Skip any field that's not in our allowed list to prevent arbitrary code execution
        if key in allowed_fields:
            # Basic sanitization - ensure we don't allow dangerous attributes
            if hasattr(lead, key):
                setattr(lead, key, value)

    db.commit()
    db.refresh(lead)
    return lead


def delete_lead(db: Session, lead_id: int) -> bool:
    lead = get_lead_by_id(db, lead_id)
    if lead is None:
        return False

    db.delete(lead)
    db.commit()
    return True
