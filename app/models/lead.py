from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, EmailStr

class LeadCaptureData(BaseModel):
    name: Optional[str] = Field(default=None, description="User's full name")
    email: Optional[EmailStr] = Field(default=None, description="User's email address")
    phone: Optional[str] = Field(default=None, description="User's phone number")
    products_interested: Optional[List[str]] = Field(default=None, description="Product(s) the user is interested in buying")
    purchase_reason: Optional[str] = Field(default=None, description="Reason for their purchase interest")
    budget: Optional[str] = Field(default=None, description="Budget or price expectations")

class Lead(BaseModel):
    id: Optional[str] = Field(default=None, alias="_id")
    org_id: str = Field(..., description="Organization identifier")
    branch_id: str = Field(..., description="Branch identifier")
    session_id: str = Field(..., description="Chat session identifier")
    data: LeadCaptureData = Field(default_factory=LeadCaptureData)
    captured_at: datetime = Field(default_factory=datetime.utcnow)
    is_complete: bool = Field(default=False)
