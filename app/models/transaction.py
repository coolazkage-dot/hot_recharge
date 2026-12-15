"""
Transaction Record Models
Tracks status (PENDING, SUCCESS, FAILED, OFFLINE_QUEUED, UNCONFIRMED), user ownership, and Idempotency
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import uuid
from pydantic import BaseModel, Field


class TransactionStatus(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    OFFLINE_QUEUED = "OFFLINE_QUEUED"
    RETRYING = "RETRYING"
    UNCONFIRMED = "UNCONFIRMED"  # wallet debited, provider outcome unknown; awaiting reconciliation


class TransactionCategory(str, Enum):
    AIRTIME = "AIRTIME"
    BUNDLE = "BUNDLE"
    ZESA = "ZESA"
    PAYMENT = "PAYMENT"
    VOUCHER = "VOUCHER"
    DEPOSIT = "DEPOSIT"
    TRANSFER_OUT = "TRANSFER_OUT"
    TRANSFER_IN = "TRANSFER_IN"


class TransactionRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"TX-{uuid.uuid4().hex[:12].upper()}")
    user_id: Optional[int] = None
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()))
    category: TransactionCategory
    target_identifier: str  # Phone number, Meter number, or Voucher/Wallet
    recipient_name: Optional[str] = None
    network: Optional[str] = None  # ECONET, NETONE, TELECEL, ZESA, or WALLET
    amount: float
    currency: str = "USD"
    status: TransactionStatus = TransactionStatus.PENDING
    token_or_pin: Optional[str] = None
    external_reference: Optional[str] = None
    error_message: Optional[str] = None
    payment_source: str = "WALLET"
    is_offline: bool = False
    is_simulated: bool = True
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
