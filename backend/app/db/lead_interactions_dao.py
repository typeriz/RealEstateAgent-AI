from sqlalchemy.orm import Session

from app.models.lead_interaction import LeadInteraction


def get_interactions_for_lead(db: Session, lead_id: int) -> list[LeadInteraction]:
    return db.query(LeadInteraction).filter(LeadInteraction.lead_id == lead_id).order_by(LeadInteraction.created_at.desc()).all()


def create_lead_interaction(db: Session, interaction_data: dict) -> LeadInteraction:
    interaction = LeadInteraction(**interaction_data)
    db.add(interaction)
    db.commit()
    db.refresh(interaction)
    return interaction


def get_interaction_by_external_id(db: Session, external_id: str) -> LeadInteraction | None:
    return (
        db.query(LeadInteraction)
        .filter(LeadInteraction.interaction_metadata["external_id"].as_string() == external_id)
        .order_by(LeadInteraction.created_at.desc())
        .first()
    )


def update_interaction_metadata(db: Session, interaction_id: int, metadata: dict) -> LeadInteraction | None:
    interaction = db.query(LeadInteraction).filter(LeadInteraction.id == interaction_id).first()
    if interaction is None:
        return None
    current = dict(interaction.interaction_metadata or {})
    current.update(metadata)
    interaction.interaction_metadata = current
    db.commit()
    db.refresh(interaction)
    return interaction
