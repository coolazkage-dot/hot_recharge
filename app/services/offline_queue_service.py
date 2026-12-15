"""
Offline Queue and Auto-Retry Service
Encrypts and queues transactions when offline, retrying with idempotency verification
and per-user ownership isolation when connectivity is restored.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from app.models.offline_queue import EncryptedQueueItem
from app.models.payment import PaymentRequest
from app.models.recharge import RechargeRequest
from app.models.transaction import TransactionRecord, TransactionStatus
from app.models.zesa import ZesaPurchaseRequest
from app.services.blockchain_service import blockchain_service
from app.services.crypto_service import crypto_service
from app.services.hot_v3_client import HotApiAmbiguousError, hot_api_client
from app.services.storage_service import storage_service


class OfflineQueueService:
    def __init__(self):
        self.crypto = crypto_service
        self.storage = storage_service
        self.client = hot_api_client

    def enqueue_recharge(self, req: RechargeRequest, tx: TransactionRecord) -> EncryptedQueueItem:
        """Encrypts and queues an airtime/bundle recharge transaction"""
        payload = req.model_dump()
        cipher_b64, iv_b64, tag_b64 = self.crypto.encrypt_payload(payload)

        queue_item = EncryptedQueueItem(
            user_id=tx.user_id,
            transaction_id=tx.id,
            idempotency_key=req.idempotency_key or tx.idempotency_key,
            action_type="RECHARGE",
            encrypted_payload=cipher_b64,
            iv=iv_b64,
            tag=tag_b64,
        )
        self.storage.enqueue_offline_item(queue_item)

        tx.status = TransactionStatus.OFFLINE_QUEUED
        tx.is_offline = True
        self.storage.save_transaction(tx)
        return queue_item

    def enqueue_payment(self, req: PaymentRequest, tx: TransactionRecord) -> EncryptedQueueItem:
        """Encrypts and queues a bill/merchant payment transaction"""
        payload = req.model_dump()
        cipher_b64, iv_b64, tag_b64 = self.crypto.encrypt_payload(payload)

        queue_item = EncryptedQueueItem(
            user_id=tx.user_id,
            transaction_id=tx.id,
            idempotency_key=req.idempotency_key or tx.idempotency_key,
            action_type="PAYMENT",
            encrypted_payload=cipher_b64,
            iv=iv_b64,
            tag=tag_b64,
        )
        self.storage.enqueue_offline_item(queue_item)

        tx.status = TransactionStatus.OFFLINE_QUEUED
        tx.is_offline = True
        self.storage.save_transaction(tx)
        return queue_item

    def enqueue_zesa(self, req: ZesaPurchaseRequest, tx: TransactionRecord) -> EncryptedQueueItem:
        """Encrypts and queues a ZESA electricity purchase transaction"""
        payload = req.model_dump()
        cipher_b64, iv_b64, tag_b64 = self.crypto.encrypt_payload(payload)

        queue_item = EncryptedQueueItem(
            user_id=tx.user_id,
            transaction_id=tx.id,
            idempotency_key=req.idempotency_key or tx.idempotency_key,
            action_type="ZESA",
            encrypted_payload=cipher_b64,
            iv=iv_b64,
            tag=tag_b64,
        )
        self.storage.enqueue_offline_item(queue_item)

        tx.status = TransactionStatus.OFFLINE_QUEUED
        tx.is_offline = True
        self.storage.save_transaction(tx)
        return queue_item

    def enqueue_payment(self, req: PaymentRequest, tx: TransactionRecord) -> EncryptedQueueItem:
        """Encrypts and queues a bill/merchant payment transaction"""
        payload = req.model_dump()
        cipher_b64, iv_b64, tag_b64 = self.crypto.encrypt_payload(payload)

        queue_item = EncryptedQueueItem(
            user_id=tx.user_id,
            transaction_id=tx.id,
            idempotency_key=req.idempotency_key or tx.idempotency_key,
            action_type="PAYMENT",
            encrypted_payload=cipher_b64,
            iv=iv_b64,
            tag=tag_b64,
        )
        self.storage.enqueue_offline_item(queue_item)

        tx.status = TransactionStatus.OFFLINE_QUEUED
        tx.is_offline = True
        self.storage.save_transaction(tx)
        return queue_item

    def process_queue(self, user_id: Optional[int] = None) -> Tuple[int, int]:
        """
        Process pending offline transactions (optionally scoped to a single user).
        Returns: (success_count, failed_count)
        """
        pending_items = self.storage.get_pending_queue_items(user_id=user_id)
        success_count = 0
        failed_count = 0

        for item in pending_items:
            item.attempts += 1
            item.last_attempt_at = datetime.now(timezone.utc).isoformat()

            try:
                # 1. Check server status using Idempotency Key (Safe Deduplication)
                try:
                    check_result = self.client.check_transaction(item.idempotency_key)
                    if check_result.get("exists") and check_result.get("status") == "SUCCESS":
                        data = check_result["data"]
                        self._resolve_success(item, data)
                        success_count += 1
                        continue
                except Exception:
                    pass

                # 2. Decrypt the sensitive payload
                decrypted = self.crypto.decrypt_payload(
                    item.encrypted_payload, item.iv, item.tag
                )

                # 3. Debit user wallet atomically if scoped to a user
                item_user_id = item.user_id
                amount = float(decrypted.get("amount", 0.0))
                currency = decrypted.get("currency", "USD")
                debited = False
                if item_user_id is not None:
                    ok, _ = self.storage.debit_wallet_atomic(item_user_id, amount, currency)
                    if not ok:
                        item.last_error = f"Insufficient {currency} wallet balance during sync"
                        self.storage.update_queue_item(item)
                        failed_count += 1
                        continue
                    debited = True

                try:
                    if item.action_type == "RECHARGE":
                        req = RechargeRequest(**decrypted)
                        if req.bundle_id:
                            res = self.client.recharge_bundle(req)
                        else:
                            res = self.client.recharge_airtime(req)
                        self._resolve_success(item, res.model_dump())
                        success_count += 1
                    elif item.action_type == "ZESA":
                        req = ZesaPurchaseRequest(**decrypted)
                        res = self.client.purchase_zesa_token(req)
                        self._resolve_success(item, res.model_dump())
                        success_count += 1
                    elif item.action_type == "PAYMENT":
                        req = PaymentRequest(**decrypted)
                        res = self.client.pay_bill(req)
                        self._resolve_success(item, res.model_dump())
                        success_count += 1
                except HotApiAmbiguousError as exc:
                    # Provider may have processed it: keep the debit, hand over to reconciliation.
                    # Replaying would debit the wallet a second time.
                    item.is_processed = True
                    item.last_error = f"Outcome unconfirmed: {exc.detail}"[:300]
                    self.storage.update_queue_item(item)
                    tx = self.storage.get_transaction_by_idempotency(item.idempotency_key)
                    if tx:
                        tx.status = TransactionStatus.UNCONFIRMED
                        tx.error_message = item.last_error
                        self.storage.save_transaction(tx)
                    failed_count += 1
                except Exception:
                    if debited and item_user_id is not None:
                        self.storage.credit_wallet_atomic(item_user_id, amount, currency)
                    raise

            except Exception as e:
                item.last_error = str(e)
                self.storage.update_queue_item(item)
                failed_count += 1

        return success_count, failed_count

    def _resolve_success(self, item: EncryptedQueueItem, data: Dict[str, Any]) -> None:
        item.is_processed = True
        self.storage.update_queue_item(item)

        tx = self.storage.get_transaction_by_idempotency(item.idempotency_key)
        if tx:
            token_or_pin = data.get("token") or data.get("pin") or data.get("receipt_code")
            ref = data.get("reference", "HOT-SYNCED")
            tx.mark_success(ref=ref, token_or_pin=token_or_pin)
            self.storage.save_transaction(tx)
            try:
                blockchain_service.add_transaction_block(
                    transaction_id=ref,
                    tx_type=tx.category.value,
                    recipient=tx.target_identifier,
                    amount=tx.amount,
                    currency=tx.currency,
                    user_id=tx.user_id,
                )
            except Exception:
                pass


offline_queue_service = OfflineQueueService()
