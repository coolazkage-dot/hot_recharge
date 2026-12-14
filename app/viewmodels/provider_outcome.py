"""
Shared handling for provider failures during a purchase.

Rule of thumb (money safety):
  rejected     -> provider said no            -> refund wallet, mark FAILED
  unavailable  -> request never processed     -> refund wallet, queue encrypted for later
  ambiguous    -> may have been processed     -> KEEP the debit, mark UNCONFIRMED, reconcile later
"""

import logging
from typing import Any, Callable, Dict, Optional

from app.models.transaction import TransactionRecord, TransactionStatus
from app.services.hot_v3_client import (
    HotApiAmbiguousError,
    HotApiError,
    HotApiRejectedError,
)
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)


def resolve_provider_failure(
    *,
    storage: StorageService,
    exc: Exception,
    tx: TransactionRecord,
    user_id: Optional[int],
    amount: float,
    currency: str,
    debited: bool,
    enqueue: Callable[[], Any],
    queued_message: str,
    simulated: bool,
    extras: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    extras = extras or {}

    if isinstance(exc, HotApiAmbiguousError):
        tx.status = TransactionStatus.UNCONFIRMED
        tx.error_message = f"Provider outcome unconfirmed: {exc.detail}"[:300]
        storage.save_transaction(tx)
        logger.warning("Transaction %s UNCONFIRMED (%s); wallet debit retained pending reconciliation", tx.id, type(exc).__name__)
        return {
            "success": True,
            "pending": True,
            "status": TransactionStatus.UNCONFIRMED.value,
            "simulated": simulated,
            "offline_queued": False,
            "reference": tx.id,
            "message": "The provider did not confirm this purchase yet. Your payment is held and will be "
                       "completed or automatically refunded once we verify it. Do not pay again.",
            **extras,
        }

    if debited and user_id is not None:
        storage.credit_wallet_atomic(user_id, amount, currency)

    if isinstance(exc, HotApiRejectedError):
        tx.mark_failed(exc.detail)
        storage.save_transaction(tx)
        return {"success": False, "error": exc.detail}

    # Unavailable / network failure: nothing was processed, queue for later.
    detail = exc.detail if isinstance(exc, HotApiError) else type(exc).__name__
    enqueue()
    return {
        "success": True,
        "simulated": simulated,
        "offline_queued": True,
        "reference": tx.id,
        "message": f"{queued_message} ({detail})",
        **extras,
    }


def existing_transaction_response(existing: TransactionRecord, simulated: bool) -> Optional[Dict[str, Any]]:
    """Response for a retried idempotency key whose earlier attempt is not SUCCESS.
    Prevents duplicate rows / double charges when a client resubmits."""
    if existing.status == TransactionStatus.UNCONFIRMED:
        return {
            "success": True, "pending": True, "status": existing.status.value, "simulated": simulated,
            "duplicate_prevented": True, "offline_queued": False, "reference": existing.id,
            "message": "This purchase is still being verified with the provider. Do not pay again.",
        }
    if existing.status in (TransactionStatus.OFFLINE_QUEUED, TransactionStatus.RETRYING, TransactionStatus.PENDING):
        return {
            "success": True, "pending": True, "status": existing.status.value, "simulated": simulated,
            "duplicate_prevented": True, "offline_queued": existing.status == TransactionStatus.OFFLINE_QUEUED,
            "reference": existing.id, "message": "This request is already in progress.",
        }
    if existing.status == TransactionStatus.FAILED:
        return {
            "success": False, "duplicate_prevented": True,
            "error": existing.error_message or "This request already failed. Please submit a new request.",
        }
    return None
