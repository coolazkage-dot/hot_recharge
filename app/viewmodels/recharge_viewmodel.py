"""
Recharge ViewModel (MVVM Architecture)
Coordinates Airtime & Bundle recharges, carrier auto-detection,
idempotency tracking, atomic user wallet debits, and offline fallback (queue & USSD/SMS).
"""

import re
from typing import Any, Dict, List, Optional
import uuid

from app.config import config
from app.models.recharge import (
    CATALOG_BUNDLES,
    BundleOption,
    CarrierNetwork,
    RechargeRequest,
    RechargeType,
    detect_carrier,
)
from app.models.transaction import TransactionCategory, TransactionRecord, TransactionStatus
from app.services.hot_v3_client import HotApiError, HotV3ApiClient, hot_api_client
from app.services.offline_queue_service import OfflineQueueService, offline_queue_service
from app.services.storage_service import StorageService, storage_service, to_money_decimal
from app.services.ussd_sms_bridge import UssdAndSmsBridge, ussd_sms_bridge
from app.viewmodels.provider_outcome import existing_transaction_response, resolve_provider_failure

ZW_PHONE_RE = re.compile(
    r"^(07[1378]\d{7}|\+2637[1378]\d{7}|02[49]\d{6,8}|08677\d{5,7}|\+263(?:2[49]\d{6,8}|8677\d{5,7}))$"
)


class RechargeViewModel:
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

        self.phone_number: str = ""
        self.detected_network: CarrierNetwork = CarrierNetwork.UNKNOWN
        self.selected_amount: float = 1.00
        self.selected_currency: str = "USD"
        self.selected_bundle: Optional[BundleOption] = None
        self.is_processing: bool = False
        self.last_result: Optional[Dict[str, Any]] = None
        self.error_message: Optional[str] = None
        self.ussd_fallback_code: Optional[str] = None
        self.sms_fallback_info: Optional[Dict[str, str]] = None

    def on_phone_number_changed(self, phone: str) -> CarrierNetwork:
        self.phone_number = phone
        self.detected_network = detect_carrier(phone)
        self.error_message = None
        return self.detected_network

    def get_available_bundles(self) -> List[BundleOption]:
        if self.detected_network == CarrierNetwork.UNKNOWN:
            return CATALOG_BUNDLES
        return [b for b in CATALOG_BUNDLES if b.network == self.detected_network]

    def execute_airtime_recharge(
        self,
        is_online: bool = True,
        user_id: Optional[int] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_phone = self.phone_number.strip().replace(" ", "").replace("-", "")
        if not ZW_PHONE_RE.match(clean_phone):
            self.error_message = (
                "Enter a valid Zimbabwe number (077, 078, 071, 073, or TelOne 024/029/08677)."
            )
            return {"success": False, "error": self.error_message}

        currency = self.selected_currency.strip().upper()
        if currency not in ("USD", "ZWG"):
            self.error_message = "Unsupported currency. Select USD or ZWG."
            return {"success": False, "error": self.error_message}

        try:
            dec_amount = to_money_decimal(self.selected_amount)
        except ValueError as exc:
            self.error_message = str(exc)
            return {"success": False, "error": self.error_message}

        amount = float(dec_amount)
        network = self.detected_network
        if network == CarrierNetwork.UNKNOWN:
            network = detect_carrier(clean_phone)
        if network == CarrierNetwork.UNKNOWN:
            network = CarrierNetwork.ECONET

        idem_key = (idempotency_key or "").strip() or str(uuid.uuid4())

        # Prevent duplicate execution on retried idempotency keys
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
                "message": "Duplicate request detected; returning completed transaction.",
                "pin": existing_tx.token_or_pin,
                "amount": existing_tx.amount,
                "currency": existing_tx.currency,
            }

        self.is_processing = True
        self.error_message = None

        tx = TransactionRecord(
            user_id=user_id,
            idempotency_key=idem_key,
            category=TransactionCategory.AIRTIME,
            target_identifier=clean_phone,
            network=network.value,
            amount=amount,
            currency=currency,
            payment_source="WALLET" if user_id is not None else "STOCK_FLOAT",
            is_simulated=self.client.is_simulated,
        )
        self.storage.save_transaction(tx)

        self.ussd_fallback_code = self.bridge.generate_recharge_ussd(network, clean_phone, amount)
        self.sms_fallback_info = self.bridge.generate_recharge_sms(network, clean_phone, amount, currency)

        account_id = f"USER-{user_id}" if user_id is not None else config.ACCOUNT_ID
        req = RechargeRequest(
            phone_number=clean_phone,
            amount=amount,
            currency=currency,
            network=network,
            recharge_type=RechargeType.AIRTIME,
            account_id=account_id,
            idempotency_key=idem_key,
        )

        debited_wallet = False
        new_wallet_balance = None

        try:
            if not is_online:
                self.queue_service.enqueue_recharge(req, tx)
                self.last_result = {
                    "success": True,
                    "simulated": self.client.is_simulated,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": "Offline mode: Transaction encrypted (AES-256-GCM) and queued for sync.",
                    "ussd_code": self.ussd_fallback_code,
                    "sms_info": self.sms_fallback_info,
                }
                return self.last_result

            # Atomically debit personal wallet when executing for an authenticated user
            if user_id is not None:
                ok, new_wallet_balance = self.storage.debit_wallet_atomic(user_id, amount, currency)
                if not ok:
                    err = f"Insufficient {currency} wallet balance (Available: {new_wallet_balance:.2f})."
                    tx.mark_failed(err)
                    self.storage.save_transaction(tx)
                    return {"success": False, "error": err}
                debited_wallet = True

            res = self.client.recharge_airtime(req)
            tx.mark_success(ref=res.reference, token_or_pin=res.pin)
            self.storage.save_transaction(tx)

            if user_id is None:
                stock = self.storage.get_stock_balance()
                stock.deduct(amount, currency)
                self.storage.update_stock_balance(stock)

            self.last_result = {
                "success": True,
                "simulated": self.client.is_simulated,
                "offline_queued": False,
                "reference": res.reference,
                "message": res.message,
                "pin": res.pin,
                "amount": res.amount,
                "currency": res.currency,
                "new_balance": new_wallet_balance if new_wallet_balance is not None else res.new_balance,
                "ussd_code": self.ussd_fallback_code,
                "sms_info": self.sms_fallback_info,
            }
            return self.last_result

        except (HotApiError, OSError) as e:
            result = resolve_provider_failure(
                storage=self.storage, exc=e, tx=tx, user_id=user_id, amount=amount, currency=currency,
                debited=debited_wallet, enqueue=lambda: self.queue_service.enqueue_recharge(req, tx),
                queued_message="Network unreachable: encrypted & saved to offline queue",
                simulated=self.client.is_simulated,
                extras={"ussd_code": self.ussd_fallback_code, "sms_info": self.sms_fallback_info},
            )
            self.last_result = result
            return result
        finally:
            self.is_processing = False

    def execute_bundle_recharge(
        self,
        bundle: BundleOption,
        is_online: bool = True,
        user_id: Optional[int] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_phone = self.phone_number.strip().replace(" ", "").replace("-", "")
        if not ZW_PHONE_RE.match(clean_phone):
            return {"success": False, "error": "Enter a valid Zimbabwe mobile number."}

        currency = self.selected_currency.strip().upper()
        if currency not in ("USD", "ZWG"):
            return {"success": False, "error": "Unsupported currency."}

        self.selected_bundle = bundle
        amount = bundle.price_usd if currency == "USD" else bundle.price_zwg
        self.selected_amount = amount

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
                "message": "Duplicate request detected; bundle already activated.",
            }

        tx = TransactionRecord(
            user_id=user_id,
            idempotency_key=idem_key,
            category=TransactionCategory.BUNDLE,
            target_identifier=clean_phone,
            recipient_name=bundle.title,
            network=bundle.network.value,
            amount=amount,
            currency=currency,
            payment_source="WALLET" if user_id is not None else "STOCK_FLOAT",
            is_simulated=self.client.is_simulated,
        )
        self.storage.save_transaction(tx)

        ussd_code = self.bridge.generate_recharge_ussd(bundle.network, clean_phone, amount)
        sms_info = self.bridge.generate_recharge_sms(bundle.network, clean_phone, amount, currency)

        account_id = f"USER-{user_id}" if user_id is not None else config.ACCOUNT_ID
        req = RechargeRequest(
            phone_number=clean_phone,
            amount=amount,
            currency=currency,
            network=bundle.network,
            recharge_type=RechargeType.DATA_BUNDLE,
            bundle_id=bundle.id,
            account_id=account_id,
            idempotency_key=idem_key,
        )

        debited_wallet = False
        new_wallet_balance = None

        try:
            if not is_online:
                self.queue_service.enqueue_recharge(req, tx)
                return {
                    "success": True,
                    "simulated": self.client.is_simulated,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": f"Offline: {bundle.title} encrypted & queued for sync.",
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

            res = self.client.recharge_bundle(req)
            tx.mark_success(ref=res.reference)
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
                "message": res.message,
                "bundle_title": bundle.title,
                "amount": amount,
                "currency": currency,
                "new_balance": new_wallet_balance if new_wallet_balance is not None else res.new_balance,
                "ussd_code": ussd_code,
                "sms_info": sms_info,
            }
        except (HotApiError, OSError) as e:
            return resolve_provider_failure(
                storage=self.storage, exc=e, tx=tx, user_id=user_id, amount=amount, currency=currency,
                debited=debited_wallet, enqueue=lambda: self.queue_service.enqueue_recharge(req, tx),
                queued_message=f"Connection lost: {bundle.title} saved to offline queue",
                simulated=self.client.is_simulated,
                extras={"ussd_code": ussd_code, "sms_info": sms_info},
            )
