"""
Transaction Reconciliation

A purchase whose provider outcome is unknown (timeout after send, 5xx, unparseable reply)
is stored as UNCONFIRMED with the wallet already debited. This service asks the provider
(GET /transactions/check/{idempotency_key}) what really happened and settles it exactly once:

  provider says SUCCESS          -> mark SUCCESS (user keeps the airtime/token, no refund)
  provider says FAILED           -> refund wallet, mark FAILED
  provider has no record         -> refund only after RECONCILE_GRACE_SECONDS, else keep waiting
  provider unreachable           -> leave UNCONFIRMED, try again next run

Status changes use an atomic compare-and-set so a refund can never be paid twice,
even if two reconcilers (background loop + user request) race.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.config import config
from app.models.transaction import TransactionRecord, TransactionStatus
from app.services.hot_v3_client import HotApiError, HotV3ApiClient, hot_api_client
from app.services.storage_service import StorageService, storage_service

logger = logging.getLogger(__name__)


def _age_seconds(created_at: str) -> float:
    try:
        created = datetime.fromisoformat(created_at)
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - created).total_seconds()
    except ValueError:
        return 0.0


class ReconciliationService:
    def __init__(
        self,
        storage: Optional[StorageService] = None,
        client: Optional[HotV3ApiClient] = None,
    ):
        self.storage = storage or storage_service
        self.client = client or hot_api_client

    def reconcile_one(self, tx: TransactionRecord) -> str:
        """Returns the outcome: SUCCESS, FAILED, WAITING or UNREACHABLE."""
        try:
            result = self.client.check_transaction(tx.idempotency_key)
        except HotApiError as exc:
            logger.warning("Reconcile %s: provider check failed (%s)", tx.id, type(exc).__name__)
            return "UNREACHABLE"

        exists = bool(result.get("exists"))
        status = str(result.get("status", "")).upper()
        data: Dict[str, Any] = result.get("data") or {}

        if exists and status == "SUCCESS":
            ok = self.storage.transition_transaction_status(
                tx.id,
                TransactionStatus.UNCONFIRMED,
                TransactionStatus.SUCCESS,
                external_reference=data.get("reference"),
                token_or_pin=data.get("token") or data.get("pin"),
            )
            if ok:
                logger.info("Reconcile %s: provider confirmed SUCCESS", tx.id)
            return "SUCCESS"

        definitely_failed = exists and status in ("FAILED", "REJECTED", "REVERSED")
        not_found_and_old = (not exists) and _age_seconds(tx.created_at) >= config.RECONCILE_GRACE_SECONDS
        if definitely_failed or not_found_and_old:
            reason = "Provider reported failure" if definitely_failed else "Provider has no record after grace period"
            won = self.storage.transition_transaction_status(
                tx.id, TransactionStatus.UNCONFIRMED, TransactionStatus.FAILED, error_message=reason
            )
            if won and tx.user_id is not None and tx.payment_source == "WALLET":
                self.storage.credit_wallet_atomic(tx.user_id, tx.amount, tx.currency)
                logger.info("Reconcile %s: refunded wallet (%s)", tx.id, reason)
            return "FAILED"

        return "WAITING"

    def reconcile_unconfirmed(self, user_id: Optional[int] = None, limit: int = 100) -> Dict[str, int]:
        summary = {"checked": 0, "SUCCESS": 0, "FAILED": 0, "WAITING": 0, "UNREACHABLE": 0}
        for tx in self.storage.get_transactions_by_status(TransactionStatus.UNCONFIRMED, limit=limit):
            if user_id is not None and tx.user_id != user_id:
                continue
            outcome = self.reconcile_one(tx)
            summary["checked"] += 1
            summary[outcome] += 1
        return summary


reconciliation_service = ReconciliationService()
