from sqlalchemy.orm import Session

from app.models.mls_opportunity import MlsOpportunity


def get_mls_opportunity_by_id(db: Session, opportunity_id: int, *, team_id: int | None = None) -> MlsOpportunity | None:
    query = db.query(MlsOpportunity).filter(MlsOpportunity.id == opportunity_id)
    if team_id is not None:
        query = query.filter(MlsOpportunity.team_id == team_id)
    return query.first()


def get_mls_opportunity_by_mls_id(db: Session, mls_id: str, *, team_id: int | None = None) -> MlsOpportunity | None:
    query = db.query(MlsOpportunity).filter(MlsOpportunity.mls_id == mls_id)
    if team_id is not None:
        query = query.filter(MlsOpportunity.team_id == team_id)
    return query.first()


def get_all_mls_opportunities(db: Session, *, team_id: int | None = None) -> list[MlsOpportunity]:
    query = db.query(MlsOpportunity)
    if team_id is not None:
        query = query.filter(MlsOpportunity.team_id == team_id)
    return query.order_by(MlsOpportunity.score.desc(), MlsOpportunity.created_at.desc()).all()


def create_mls_opportunity(db: Session, payload: dict) -> MlsOpportunity:
    opportunity = MlsOpportunity(**payload)
    db.add(opportunity)
    db.commit()
    db.refresh(opportunity)
    return opportunity


def update_mls_opportunity(db: Session, opportunity_id: int, payload: dict, *, team_id: int | None = None) -> MlsOpportunity | None:
    opportunity = get_mls_opportunity_by_id(db, opportunity_id, team_id=team_id)
    if opportunity is None:
        return None

    allowed_fields = {
        "address",
        "team_id",
        "city",
        "state",
        "status",
        "property_type",
        "list_price",
        "bedrooms",
        "bathrooms",
        "sqft",
        "photo",
        "source_url",
        "score",
        "score_label",
        "priority",
        "summary",
        "source_payload",
        "attached_lead_ids",
    }

    for key, value in payload.items():
        if key in allowed_fields and hasattr(opportunity, key):
            setattr(opportunity, key, value)

    db.commit()
    db.refresh(opportunity)
    return opportunity
