from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, EmailStr

class BookingDetails(BaseModel):
    name: str = Field(..., description="Name of the person booking")
    email: EmailStr = Field(..., description="Email for confirmation")
    phone: Optional[str] = Field(default=None, description="Phone number")
    start_time: datetime = Field(..., description="Scheduled appointment start time (ISO format)")
    duration_minutes: int = Field(default=30, description="Duration of the appointment in minutes")
    description: Optional[str] = Field(default="Sales Discussion", description="Meeting details / description")

class Booking(BaseModel):
    id: Optional[str] = Field(default=None, alias="_id")
    org_id: str
    branch_id: str
    session_id: str
    calendar_event_id: Optional[str] = None
    details: BookingDetails
    status: str = Field(default="scheduled", description="scheduled | rescheduled | cancelled")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
