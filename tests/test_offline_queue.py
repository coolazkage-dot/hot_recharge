"""
Unit tests for Encrypted Offline Queue and Auto-Sync
"""

import uuid
from app.models.recharge import RechargeRequest, CarrierNetwork, RechargeType
from app.models.transaction import TransactionRecord, TransactionCategory, TransactionStatus
from app.services.offline_queue_service import OfflineQueueService
from app.services.storage_service import storage_service

def test_offline_queuing_and_encryption():
    queue_service = OfflineQueueService()
    idempotency = str(uuid.uuid4())
    
    tx = TransactionRecord(
        idempotency_key=idempotency,
        category=TransactionCategory.AIRTIME,
        target_identifier="0771234567",
        amount=1.50,
        currency="USD"
    )
    storage_service.save_transaction(tx)

    req = RechargeRequest(
        phone_number="0771234567",
        amount=1.50,
        currency="USD",
        network=CarrierNetwork.ECONET,
        recharge_type=RechargeType.AIRTIME,
        idempotency_key=idempotency
    )

    item = queue_service.enqueue_recharge(req, tx)
    assert item is not None
    assert item.encrypted_payload is not None
    assert tx.status == TransactionStatus.OFFLINE_QUEUED
    assert tx.is_offline is True

    # Check pending list
    pending = storage_service.get_pending_queue_items()
    assert any(p.idempotency_key == idempotency for p in pending)
