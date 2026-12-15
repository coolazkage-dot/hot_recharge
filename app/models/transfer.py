"""
Peer-to-Peer Send Money & Receive Money (Payment Request) Models
"""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class PaymentRequestStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class SendMoneyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_query: str = Field(..., min_length=2, max_length=64, description="Phone number, HOT Account ID, or username")
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")
    description: Optional[str] = Field(default="", max_length=140)
    pin: Optional[str] = Field(default=None, pattern=r"^\d{4}$", description="4-digit App Security PIN")
    biometric_verified: bool = Field(default=False)
    idempotency_key: Optional[str] = Field(default=None, max_length=64)
    vault_challenge_id: Optional[str] = Field(default=None, max_length=64)
    payload_hash: Optional[str] = Field(default=None, max_length=128)
    auth_method: Optional[str] = Field(default="PIN", pattern="^(PIN|BIOMETRIC_KEY)$")
    biometric_signature: Optional[str] = Field(default=None, max_length=1024)
    key_id: Optional[str] = Field(default=None, max_length=128)


class CreatePaymentRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")
    description: Optional[str] = Field(default="", max_length=140)
    expires_in_minutes: int = Field(default=60, ge=5, le=10080)


class PayRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pin: Optional[str] = Field(default=None, pattern=r"^\d{4}$", description="4-digit App Security PIN")
    biometric_verified: bool = Field(default=False)
    idempotency_key: Optional[str] = Field(default=None, max_length=64)
    vault_challenge_id: Optional[str] = Field(default=None, max_length=64)
    payload_hash: Optional[str] = Field(default=None, max_length=128)
    auth_method: Optional[str] = Field(default="PIN", pattern="^(PIN|BIOMETRIC_KEY)$")
    biometric_signature: Optional[str] = Field(default=None, max_length=1024)
    key_id: Optional[str] = Field(default=None, max_length=128)
