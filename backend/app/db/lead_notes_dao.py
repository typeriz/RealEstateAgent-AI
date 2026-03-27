from typing import List, Optional, Any
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.lead_note import LeadNote


def create_lead_note(db: Session, lead_id: int, content: str, team_id: Optional[int] = None, author_id: Optional[int] = None, source: str = "manual", tags: List[str] = None):
    note = LeadNote(
        lead_id=lead_id,
        team_id=team_id,
        author_id=author_id,
        content=content,
        source=source,
        tags=tags or []
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def get_notes_for_lead(db: Session, lead_id: int, team_id: Optional[int] = None) -> List[LeadNote]:
    query = db.query(LeadNote).filter(LeadNote.lead_id == lead_id)
    if team_id is not None:
        query = query.filter(LeadNote.team_id == team_id)
    return query.order_by(LeadNote.created_at.desc()).all()


def update_lead_note(db: Session, note_id: int, updates: dict, team_id: Optional[int] = None) -> Optional[LeadNote]:
    query = db.query(LeadNote).filter(LeadNote.id == note_id)
    if team_id is not None:
        query = query.filter(LeadNote.team_id == team_id)
    note = query.first()
    if not note:
        return None
    for key, value in updates.items():
        if hasattr(note, key):
            setattr(note, key, value)
    db.commit()
    db.refresh(note)
    return note


def delete_lead_note(db: Session, note_id: int, team_id: Optional[int] = None) -> bool:
    query = db.query(LeadNote).filter(LeadNote.id == note_id)
    if team_id is not None:
        query = query.filter(LeadNote.team_id == team_id)
    note = query.first()
    if not note:
        return False
    db.delete(note)
    db.commit()
    return True


def search_lead_notes(db: Session, team_id: Optional[int], query: str) -> List[LeadNote]:
    search_query = db.query(LeadNote)
    if team_id is not None:
        search_query = search_query.filter(LeadNote.team_id == team_id)
    
    # Simple keyword search
    search_query = search_query.filter(LeadNote.content.ilike(f"%{query}%"))
    return search_query.order_by(LeadNote.created_at.desc()).all()
