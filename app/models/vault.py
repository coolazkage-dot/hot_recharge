"""
HOT Vault Authorization & Biometric App Lock Models
"""

from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class VaultChallengePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action_type: str = Field(..., pattern="^(P2P_SEND|PAY_REQUEST)$")
    recipient_query: Optional[str] = Field(default=None, min_length=2, max_length=64)
    amount: Optional[float] = Field(default=None, gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")
    description: Optional[str] = Field(default="", max_length=140)
    request_id: Optional[str] = Field(default=None, max_length=64)


class VaultEnrollBiometricKeyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(..., min_length=4, max_length=128)
    device_label: Optional[str] = Field(default="Mobile Device", max_length=64)
    key_type: str = Field(default="ANDROID_KEYSTORE_ECDSA", pattern="^(ANDROID_KEYSTORE_ECDSA|WEBAUTHN_ES256)$")
    public_key_pem: str = Field(..., min_length=32, max_length=2048)
    pin: str = Field(..., pattern=r"^\d{4}$", description="Current 4-digit App Security PIN required to enroll")


class AppLockSettingsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_lock_enabled: bool
    app_lock_timeout_seconds: int = Field(default=60, ge=0, le=3600)
