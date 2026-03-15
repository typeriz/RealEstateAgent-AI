from fastapi import APIRouter

from app.schemas.leads import LeadReplyRequest, LeadReplyResponse
from app.services.generator import generate_lead_reply
from app.db.history import save_generation_history

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("/reply", response_model=LeadReplyResponse)
def reply_to_lead(request: LeadReplyRequest) -> LeadReplyResponse:
    reply = generate_lead_reply(request)
    response = LeadReplyResponse(reply=reply)
    
    # Save to history
    save_generation_history(
        kind="lead",
        input_data=request.dict(),
        output_data=response.dict()
    )
    
    return response
