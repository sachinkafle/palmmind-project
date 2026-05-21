from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    session_id: str = Field(..., description="Unique ID to track conversation session memory")
    org_id: str = Field(..., description="Organization Tenant ID")
    branch_id: str = Field(..., description="Branch Tenant ID")
    message: str = Field(..., description="User prompt or input message")

class ChatResponse(BaseModel):
    reply: str = Field(..., description="The assistant's spoken response")
    intent: str = Field(..., description="Detected user intent in this turn")
    lead_complete: bool = Field(default=False, description="Whether conversational lead capture is complete")
    booking_id: Optional[str] = Field(default=None, description="Google Calendar event ID if a booking occurred/updated")
    session_state: Optional[Dict[str, Any]] = Field(default=None, description="Metadata / partial entities stored in graph state")
