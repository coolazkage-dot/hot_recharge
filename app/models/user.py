"""
User and Authentication Models
"""

from typing import Optional
from pydantic import BaseModel, Field

class UserRegistration(BaseModel):
    account_id: str = Field(default="HOT-123456789", description="HOT Recharge Assigned Account ID")
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., pattern=r"^[^@]+@[^@]+\.[^@]+$", description="Valid email address")
    phone_number: str = Field(..., pattern=r"^(07[1378][0-9]{7}|\+2637[1378][0-9]{7})$")
    password: str = Field(..., min_length=6)
    institution: Optional[str] = "University Partner"

class UserLogin(BaseModel):
    account_id: str
    password: str

class UserProfile(BaseModel):
    account_id: str
    full_name: str
    email: str
    phone_number: str
    is_active: bool = True
    token: Optional[str] = None
    created_at: str = ""
