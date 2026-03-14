from fastapi import APIRouter

from app.schemas.leads import LeadReplyRequest, LeadReplyResponse
from app.services.generator import generate_lead_reply

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("/reply", response_model=LeadReplyResponse)
def reply_to_lead(request: LeadReplyRequest) -> LeadReplyResponse:
    return LeadReplyResponse(reply=generate_lead_reply(request))
