"""
ZESA Prepaid Electricity Models
Handles meter verification, customer lookup, 20-digit token generation & formatting
"""

from typing import Optional
from pydantic import BaseModel, Field

class ZesaCustomerLookup(BaseModel):
    meter_number: str = Field(..., pattern=r"^[0-9]{11}$", description="11-digit ZESA Meter Number")
    customer_name: str
    address: str
    debt_amount: float = 0.0
    meter_status: str = "ACTIVE"
    last_token_date: Optional[str] = None

class ZesaPurchaseRequest(BaseModel):
    meter_number: str = Field(..., min_length=11, max_length=11)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG)$")
    customer_phone: str = Field(..., min_length=10)
    customer_name: Optional[str] = None
    account_id: str = "HOT-123456789"
    idempotency_key: Optional[str] = None

class ZesaPurchaseResponse(BaseModel):
    success: bool
    reference: str
    meter_number: str
    customer_name: str
    token: str  # 20-digit token formatted as XXXX-XXXX-XXXX-XXXX-XXXX
    kwh_units: float
    amount_paid: float
    currency: str
    debt_deducted: float = 0.0
    rea_levy: float = 0.0
    vat: float = 0.0
    message: str
    timestamp: str

def format_20_digit_token(raw_token: str) -> str:
    """Format a 20-digit token into standard 4-digit readable groups"""
    digits = "".join(filter(str.isdigit, raw_token))
    if len(digits) != 20:
        return raw_token
    return f"{digits[0:4]}-{digits[4:8]}-{digits[8:12]}-{digits[12:16]}-{digits[16:20]}"
