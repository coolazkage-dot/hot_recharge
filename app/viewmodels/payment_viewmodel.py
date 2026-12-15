"""
Payment ViewModel (MVVM Architecture)
Coordinates biller/merchant payments, idempotency deduplication, atomic wallet debits,
provider reconciliation, and offline fallback (encrypted queue + USSD/SMS).
"""

from typing import Any, Dict, List, Optional
import uuid

from app.config import config
from app.models.payment import BillerOption, CATALOG_BILLERS, PaymentRequest
from app.models.transaction import TransactionCategory, TransactionRecord, TransactionStatus
from app.services.hot_v3_client import HotApiError, HotV3ApiClient, hot_api_client
from app.services.offline_queue_service import OfflineQueueService, offline_queue_service
from app.services.storage_service import StorageService, storage_service, to_money_decimal
from app.services.ussd_sms_bridge import UssdAndSmsBridge, ussd_sms_bridge
from app.viewmodels.provider_outcome import existing_transaction_response, resolve_provider_failure


class PaymentViewModel:
    def __init__(
        self,
        storage: Optional[StorageService] = None,
        api_client: Optional[HotV3ApiClient] = None,
        queue_service: Optional[OfflineQueueService] = None,
        bridge: Optional[UssdAndSmsBridge] = None,
    ):
        self.storage = storage or storage_service
        self.client = api_client or hot_api_client
        self.queue_service = queue_service or offline_queue_service
        self.bridge = bridge or ussd_sms_bridge

        self.biller_id: str = ""
        self.account_reference: str = ""
        self.amount: float = 5.00
        self.currency: str = "USD"
        self.customer_phone: str = "0771234567"
        self.error_message: Optional[str] = None

    def get_billers(self) -> List[BillerOption]:
        return CATALOG_BILLERS

    def execute_payment(
        self,
        is_online: bool = True,
        user_id: Optional[int] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        biller = next((b for b in CATALOG_BILLERS if b.id == self.biller_id.strip()), None)
        if not biller:
            self.error_message = "Please select a valid biller or merchant."
            return {"success": False, "error": self.error_message}

        acct_ref = self.account_reference.strip()
        if len(acct_ref) < 3 or len(acct_ref) > 64:
            self.error_message = f"Enter a valid {biller.account_label}."
            return {"success": False, "error": self.error_message}

        currency = self.currency.strip().upper()
        if currency not in ("USD", "ZWG"):
            self.error_message = "Unsupported currency. Select USD or ZWG."
            return {"success": False, "error": self.error_message}

        try:
            dec_amount = to_money_decimal(self.amount)
        except ValueError as exc:
            self.error_message = str(exc)
            return {"success": False, "error": self.error_message}

        amount = float(dec_amount)
        idem_key = (idempotency_key or "").strip() or str(uuid.uuid4())

        existing_tx = self.storage.get_transaction_by_idempotency(idem_key, user_id=user_id)
        if existing_tx and existing_tx.status != TransactionStatus.SUCCESS:
            dup = existing_transaction_response(existing_tx, self.client.is_simulated)
            if dup is not None:
                return dup
        if existing_tx and existing_tx.status == TransactionStatus.SUCCESS:
            return {
                "success": True,
                "simulated": existing_tx.is_simulated,
                "offline_queued": False,
                "duplicate_prevented": True,
                "reference": existing_tx.external_reference or existing_tx.id,
                "receipt_code": existing_tx.token_or_pin,
                "biller_name": existing_tx.recipient_name,
                "account_reference": existing_tx.target_identifier,
                "amount": existing_tx.amount,
                "currency": existing_tx.currency,
                "message": "Duplicate request detected; returning completed payment.",
            }

        tx = TransactionRecord(
            user_id=user_id,
            idempotency_key=idem_key,
            category=TransactionCategory.PAYMENT,
            target_identifier=acct_ref,
            recipient_name=biller.name,
            network=biller.category,
            amount=amount,
            currency=currency,
            payment_source="WALLET" if user_id is not None else "STOCK_FLOAT",
            is_simulated=self.client.is_simulated,
        )
        self.storage.save_transaction(tx)

        ussd_code = self.bridge.generate_payment_ussd(biller.id, acct_ref, amount)
        sms_info = self.bridge.generate_payment_sms(biller.id, acct_ref, amount, currency)

        account_id = f"USER-{user_id}" if user_id is not None else config.ACCOUNT_ID
        req = PaymentRequest(
            biller_id=biller.id,
            account_reference=acct_ref,
            amount=amount,
            currency=currency,
            customer_phone=self.customer_phone,
            account_id=account_id,
            idempotency_key=idem_key,
        )

        debited_wallet = False
        new_wallet_balance = None

        try:
            if not is_online:
                self.queue_service.enqueue_payment(req, tx)
                return {
                    "success": True,
                    "simulated": self.client.is_simulated,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": f"Offline mode: Payment to {biller.name} encrypted (AES-256-GCM) and queued.",
                    "ussd_code": ussd_code,
                    "sms_info": sms_info,
                }

            if user_id is not None:
                ok, new_wallet_balance = self.storage.debit_wallet_atomic(user_id, amount, currency)
                if not ok:
                    err = f"Insufficient {currency} wallet balance (Available: {new_wallet_balance:.2f})."
                    tx.mark_failed(err)
                    self.storage.save_transaction(tx)
                    return {"success": False, "error": err}
                debited_wallet = True

            res = self.client.pay_bill(req, biller_name=biller.name)
            tx.mark_success(ref=res.reference, token_or_pin=res.receipt_code)
            self.storage.save_transaction(tx)

            if user_id is None:
                stock = self.storage.get_stock_balance()
                stock.deduct(amount, currency)
                self.storage.update_stock_balance(stock)

            return {
                "success": True,
                "simulated": self.client.is_simulated,
                "offline_queued": False,
                "reference": res.reference,
                "receipt_code": res.receipt_code,
                "biller_id": res.biller_id,
                "biller_name": res.biller_name,
                "account_reference": res.account_reference,
                "amount": res.amount,
                "currency": res.currency,
                "new_balance": new_wallet_balance,
                "message": res.message,
                "ussd_code": ussd_code,
                "sms_info": sms_info,
            }
        except (HotApiError, OSError) as exc:
            return resolve_provider_failure(
                storage=self.storage,
                exc=exc,
                tx=tx,
                user_id=user_id,
                amount=amount,
                currency=currency,
                debited=debited_wallet,
                enqueue=lambda: self.queue_service.enqueue_payment(req, tx),
                queued_message="Network unreachable: payment encrypted & saved to offline queue",
                simulated=self.client.is_simulated,
                extras={"ussd_code": ussd_code, "sms_info": sms_info},
            )
