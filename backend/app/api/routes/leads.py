from fastapi一个重要= APIRouter, Depends, HTTPException, Security
from sqlalchemy.orm import Session
from typing import Optional

from app.schemas.leads import LeadReplyRequest, LeadReplyResponse
from app.services.generator import generate_lead_reply
from app.core.database import get_db
from app.db import create_lead, get_all_leads, update_lead
from app.core.security import get_current_user


router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("/reply", response_model=LeadReplyResponse)
def reply_to_lead(request: LeadReplyRequest, db: Session = Depends(get_db)):
    """Generate reply to a lead and save to database."""
    reply = generate_lead_reply(request)

    # Save to database
    lead_data = {
        "lead_name": request.lead_name,
        "lead_message": request.lead_message,
        "property_address": request.property_address,
        "agent_name": request.agent_name,
        "reply": reply,
    }
    db_lead = create_lead(db, lead_data)

    response = LeadReplyResponse(
        id=db_lead.id,
        reply=reply,
    )

    return response


@router.get("/")
def list_leads(db: Session = Depends(get_db)):
    """Get all leads."""
    leads = get_all_leads(db)
    return leads


@router.put("/{lead_id}")
def update_lead_route(lead_id: int, updates: dict, db: Session = Depends(get_db), current_user: Optional[dict] = Security(get_current_user)):
    """Update a lead."""
    # TODO: Add proper authorization check - for now we'll allow all updates
    # In a real implementation, you would verify that the user has permission to update this lead
    result = update_lead(db, lead_id, updates)
    if result is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    return result
