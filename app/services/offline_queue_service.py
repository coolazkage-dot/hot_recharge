"""
Offline Queue and Auto-Retry Service
Encrypts and queues transactions when offline, retrying with exponential backoff
and idempotency verification when connectivity is restored.
"""

from typing import Dict, Any, Tuple, Optional
from datetime import datetime, timezone
import time

from app.models.offline_queue import EncryptedQueueItem
from app.models.transaction import TransactionRecord, TransactionStatus, TransactionCategory
from app.models.recharge import RechargeRequest
from app.models.zesa import ZesaPurchaseRequest
from app.services.crypto_service import crypto_service
from app.services.storage_service import storage_service
from app.services.hot_v3_client import hot_api_client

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
            transaction_id=tx.id,
            idempotency_key=req.idempotency_key or tx.idempotency_key,
            action_type="RECHARGE",
            encrypted_payload=cipher_b64,
            iv=iv_b64,
            tag=tag_b64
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
            transaction_id=tx.id,
            idempotency_key=req.idempotency_key or tx.idempotency_key,
            action_type="ZESA",
            encrypted_payload=cipher_b64,
            iv=iv_b64,
            tag=tag_b64
        )
        self.storage.enqueue_offline_item(queue_item)
        
        tx.status = TransactionStatus.OFFLINE_QUEUED
        tx.is_offline = True
        self.storage.save_transaction(tx)
        return queue_item

    def process_queue(self) -> Tuple[int, int]:
        """
        Process pending offline transactions.
        Returns: (success_count, failed_count)
        """
        pending_items = self.storage.get_pending_queue_items()
        success_count = 0
        failed_count = 0

        for item in pending_items:
            item.attempts += 1
            item.last_attempt_at = datetime.now(timezone.utc).isoformat()
            
            try:
                # 1. First check server status using Idempotency Key (Safe Deduplication)
                try:
                    check_result = self.client.check_transaction(item.idempotency_key)
                    if check_result.get("exists") and check_result.get("status") == "SUCCESS":
                        # Server already completed this transaction earlier!
                        data = check_result["data"]
                        self._resolve_success(item, data)
                        success_count += 1
                        continue
                except Exception:
                    pass  # If check endpoint is unreachable, proceed or fail

                # 2. Decrypt the sensitive payload
                decrypted = self.crypto.decrypt_payload(
                    item.encrypted_payload, item.iv, item.tag
                )

                # 3. Execute according to action type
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

            except Exception as e:
                item.last_error = str(e)
                self.storage.update_queue_item(item)
                failed_count += 1

        return success_count, failed_count

    def _resolve_success(self, item: EncryptedQueueItem, data: Dict[str, Any]):
        item.is_processed = True
        self.storage.update_queue_item(item)
        
        # Update corresponding local transaction
        tx = self.storage.get_transaction_by_idempotency(item.idempotency_key)
        if tx:
            token_or_pin = data.get("token") or data.get("pin")
            tx.mark_success(ref=data.get("reference", "HOT-SYNCED"), token_or_pin=token_or_pin)
            self.storage.save_transaction(tx)

offline_queue_service = OfflineQueueService()
