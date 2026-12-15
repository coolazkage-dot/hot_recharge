"""
ZESA ViewModel (MVVM Architecture)
Manages meter lookup, token purchase, 20-digit token formatting,
atomic wallet debits, saved meter bookmarks, and offline backup.
"""

from typing import Any, Dict, List, Optional
import uuid


from app.config import config
from app.models.transaction import TransactionCategory, TransactionRecord, TransactionStatus
from app.models.zesa import (
    ZesaCustomerLookup,
    ZesaPurchaseRequest,
    ZesaPurchaseResponse,
    format_20_digit_token,
)
from app.services.hot_v3_client import HotApiError, HotV3ApiClient, hot_api_client
from app.viewmodels.provider_outcome import existing_transaction_response, resolve_provider_failure
from app.services.offline_queue_service import OfflineQueueService, offline_queue_service
from app.services.storage_service import StorageService, storage_service, to_money_decimal
from app.services.ussd_sms_bridge import UssdAndSmsBridge, ussd_sms_bridge


class ZesaViewModel:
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

        self.meter_number: str = ""
        self.amount: float = 10.00
        self.currency: str = "USD"
        self.customer_phone: str = "0771234567"
        self.verified_customer: Optional[ZesaCustomerLookup] = None
        self.is_looking_up: bool = False
        self.is_purchasing: bool = False
        self.error_message: Optional[str] = None
        self.latest_purchase: Optional[ZesaPurchaseResponse] = None

    def lookup_meter(self, meter_number: str) -> Optional[ZesaCustomerLookup]:
        meter_clean = "".join(filter(str.isdigit, meter_number))
        self.meter_number = meter_clean
        self.error_message = None

        if len(meter_clean) != 11:
            self.error_message = "ZESA meter must be exactly 11 digits"
            self.verified_customer = None
            return None

        self.is_looking_up = True
        try:
            lookup = self.client.lookup_zesa_meter(meter_clean)
            self.verified_customer = lookup
            return lookup
        except Exception:
            self.error_message = "Meter verification failed. Please check the 11-digit meter number."
            self.verified_customer = None
            return None
        finally:
            self.is_looking_up = False

    def purchase_token(
        self,
        is_online: bool = True,
        user_id: Optional[int] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        meter_clean = "".join(filter(str.isdigit, self.meter_number))
        if len(meter_clean) != 11:
            self.error_message = "Valid 11-digit meter required"
            return {"success": False, "error": self.error_message}

        currency = self.currency.strip().upper()
        if currency not in ("USD", "ZWG"):
            self.error_message = "Unsupported currency. Use USD or ZWG."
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
                "token": existing_tx.token_or_pin,
                "customer_name": existing_tx.recipient_name,
                "amount": existing_tx.amount,
                "currency": existing_tx.currency,
                "message": "Duplicate request detected; returning issued token.",
            }

        self.is_purchasing = True
        self.error_message = None

        if self.verified_customer and self.verified_customer.meter_number == meter_clean:
            cust_name = self.verified_customer.customer_name
        else:
            cust_name = "ZESA Consumer"

        tx = TransactionRecord(
            user_id=user_id,
            idempotency_key=idem_key,
            category=TransactionCategory.ZESA,
            target_identifier=meter_clean,
            recipient_name=cust_name,
            network="ZESA",
            amount=amount,
            currency=currency,
            payment_source="WALLET" if user_id is not None else "STOCK_FLOAT",
            is_simulated=self.client.is_simulated,
        )
        self.storage.save_transaction(tx)

        ussd = self.bridge.generate_zesa_ussd(meter_clean, amount)
        sms = self.bridge.generate_zesa_sms(meter_clean, amount, currency)

        account_id = f"USER-{user_id}" if user_id is not None else config.ACCOUNT_ID
        req = ZesaPurchaseRequest(
            meter_number=meter_clean,
            amount=amount,
            currency=currency,
            customer_phone=self.customer_phone,
            customer_name=cust_name,
            account_id=account_id,
            idempotency_key=idem_key,
        )

        debited_wallet = False
        new_wallet_balance = None

        try:
            if not is_online:
                self.queue_service.enqueue_zesa(req, tx)
                return {
                    "success": True,
                    "simulated": self.client.is_simulated,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": "Offline mode: ZESA request encrypted (AES-256-GCM) and queued.",
                    "ussd_code": ussd,
                    "sms_info": sms,
                }

            if user_id is not None:
                ok, new_wallet_balance = self.storage.debit_wallet_atomic(user_id, amount, currency)
                if not ok:
                    err = f"Insufficient {currency} wallet balance (Available: {new_wallet_balance:.2f})."
                    tx.mark_failed(err)
                    self.storage.save_transaction(tx)
                    return {"success": False, "error": err}
                debited_wallet = True

            res = self.client.purchase_zesa_token(req)
            self.latest_purchase = res

            formatted_token = format_20_digit_token(res.token)
            tx.mark_success(ref=res.reference, token_or_pin=formatted_token)
            self.storage.save_transaction(tx)

            self.storage.save_meter(
                meter_clean,
                nickname=cust_name[:15],
                customer_name=cust_name,
                user_id=user_id,
            )

            if user_id is None:
                stock = self.storage.get_stock_balance()
                stock.deduct(amount, currency)
                self.storage.update_stock_balance(stock)

            return {
                "success": True,
                "simulated": self.client.is_simulated,
                "offline_queued": False,
                "reference": res.reference,
                "token": formatted_token,
                "kwh_units": res.kwh_units,
                "customer_name": res.customer_name,
                "amount": res.amount_paid,
                "currency": res.currency,
                "new_balance": new_wallet_balance,
                "message": res.message,
                "ussd_code": ussd,
                "sms_info": sms,
            }
        except (HotApiError, OSError) as e:
            return resolve_provider_failure(
                storage=self.storage, exc=e, tx=tx, user_id=user_id, amount=amount, currency=currency,
                debited=debited_wallet, enqueue=lambda: self.queue_service.enqueue_zesa(req, tx),
                queued_message="Network unreachable: ZESA purchase queued offline",
                simulated=self.client.is_simulated,
                extras={"ussd_code": ussd, "sms_info": sms},
            )
        finally:
            self.is_purchasing = False

    def get_saved_meters(self, user_id: Optional[int] = None) -> List[Dict[str, str]]:
        return self.storage.get_saved_meters(user_id=user_id)

    def save_meter_bookmark(self, meter: str, nickname: str, user_id: Optional[int] = None) -> None:
        self.storage.save_meter(
            meter,
            nickname,
            self.verified_customer.customer_name if self.verified_customer else "",
            user_id=user_id,
        )
