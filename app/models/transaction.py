"""
Transaction Record Models
Tracks status (PENDING, SUCCESS, FAILED, OFFLINE_QUEUED) and Idempotency
"""

from enum import Enum
from typing import Optional
from datetime import datetime, timezone
import uuid
from pydantic import BaseModel, Field

class TransactionStatus(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    OFFLINE_QUEUED = "OFFLINE_QUEUED"
    RETRYING = "RETRYING"

class TransactionCategory(str, Enum):
    AIRTIME = "AIRTIME"
    BUNDLE = "BUNDLE"
    ZESA = "ZESA"
    PAYMENT = "PAYMENT"

class TransactionRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"TX-{uuid.uuid4().hex[:12].upper()}")
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()))
    category: TransactionCategory
    target_identifier: str  # Phone number or Meter number
    recipient_name: Optional[str] = None
    network: Optional[str] = None  # ECONET, NETONE, TELECEL, or ZESA
    amount: float
    currency: str = "USD"
    status: TransactionStatus = TransactionStatus.PENDING
    token_or_pin: Optional[str] = None
    external_reference: Optional[str] = None
    error_message: Optional[str] = None
    is_offline: bool = False
    retry_count: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None

    def mark_success(self, ref: str, token_or_pin: Optional[str] = None) -> None:
        self.status = TransactionStatus.SUCCESS
        self.external_reference = ref
        self.token_or_pin = token_or_pin
        self.completed_at = datetime.now(timezone.utc).isoformat()

    def mark_failed(self, error: str) -> None:
        self.status = TransactionStatus.FAILED
        self.error_message = error
        self.completed_at = datetime.now(timezone.utc).isoformat()
