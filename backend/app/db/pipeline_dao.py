from sqlalchemy.orm import Session

from app.models.pipeline import PipelineItem


def get_pipeline_item_by_id(db: Session, item_id: int, *, team_id: int | None = None) -> PipelineItem | None:
    query = db.query(PipelineItem).filter(PipelineItem.id == item_id)
    if team_id is not None:
        query = query.filter(PipelineItem.team_id == team_id)
    return query.first()


def get_all_pipeline_items(db: Session, *, team_id: int | None = None) -> list[PipelineItem]:
    query = db.query(PipelineItem)
    if team_id is not None:
        query = query.filter(PipelineItem.team_id == team_id)
    return query.order_by(PipelineItem.updated_at.desc()).all()


def create_pipeline_item(db: Session, item_data: dict) -> PipelineItem:
    item = PipelineItem(**item_data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_pipeline_item(db: Session, item_id: int, update_data: dict, *, team_id: int | None = None) -> PipelineItem | None:
    item = get_pipeline_item_by_id(db, item_id, team_id=team_id)
    if item is None:
        return None

    allowed_fields = {"title", "team_id", "stage", "deal_value", "probability", "lead_id", "listing_id", "client_name", "next_action", "stage_updated_at"}
    for key, value in update_data.items():
        if key in allowed_fields and hasattr(item, key):
            setattr(item, key, value)

    db.commit()
    db.refresh(item)
    return item


def delete_pipeline_item(db: Session, item_id: int, *, team_id: int | None = None) -> bool:
    item = get_pipeline_item_by_id(db, item_id, team_id=team_id)
    if item is None:
        return False

    db.delete(item)
    db.commit()
    return True
