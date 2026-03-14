from pydantic import BaseModel, Field


class LeadReplyRequest(BaseModel):
    lead_name: str
    lead_message: str = Field(..., min_length=4)
    property_address: str
    agent_name: str


class LeadReplyResponse(BaseModel):
    reply: str
