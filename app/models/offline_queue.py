"""
Offline Queue Models
Represents encrypted payloads stored when mobile connectivity is unavailable
"""

from datetime import datetime, timezone
from typing import Optional
import uuid
from pydantic import BaseModel, Field


class EncryptedQueueItem(BaseModel):
    queue_id: str = Field(default_factory=lambda: f"Q-{uuid.uuid4().hex[:10].upper()}")
    user_id: Optional[int] = None
    transaction_id: str
    idempotency_key: str
    action_type: str  # "RECHARGE" | "ZESA" | "PAYMENT"
    encrypted_payload: str  # Base64 encoded AES-256-GCM ciphertext
    iv: str  # Base64 initialization vector
    tag: str  # Base64 authentication tag
    attempts: int = 0
    max_attempts: int = 5
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_attempt_at: Optional[str] = None
    last_error: Optional[str] = None
    is_processed: bool = False
