"""
Recharge ViewModel (MVVM Architecture)
Coordinates Airtime & Bundle recharges, carrier auto-detection,
idempotency tracking, and offline fallback (queue & USSD/SMS).
"""

from typing import Optional, List, Dict, Any
import uuid

from app.models.recharge import (
    CarrierNetwork,
    RechargeType,
    BundleOption,
    RechargeRequest,
    RechargeResponse,
    CATALOG_BUNDLES,
    detect_carrier,
)
from app.models.transaction import TransactionRecord, TransactionCategory, TransactionStatus
from app.services.storage_service import StorageService, storage_service
from app.services.hot_v3_client import HotV3ApiClient, hot_api_client
from app.services.offline_queue_service import OfflineQueueService, offline_queue_service
from app.services.ussd_sms_bridge import UssdAndSmsBridge, ussd_sms_bridge

class RechargeViewModel:
    def __init__(
        self,
        storage: Optional[StorageService] = None,
        api_client: Optional[HotV3ApiClient] = None,
        queue_service: Optional[OfflineQueueService] = None,
        bridge: Optional[UssdAndSmsBridge] = None
    ):
        self.storage = storage or storage_service
        self.client = api_client or hot_api_client
        self.queue_service = queue_service or offline_queue_service
        self.bridge = bridge or ussd_sms_bridge

        # Form State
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

    def execute_airtime_recharge(self, is_online: bool = True) -> Dict[str, Any]:
        if not self.phone_number or len(self.phone_number.strip()) < 9:
            self.error_message = "Please enter a valid Zimbabwean mobile number"
            return {"success": False, "error": self.error_message}

        if self.selected_amount <= 0:
            self.error_message = "Amount must be greater than zero"
            return {"success": False, "error": self.error_message}

        network = self.detected_network
        if network == CarrierNetwork.UNKNOWN:
            network = CarrierNetwork.ECONET  # Default fallback

        self.is_processing = True
        self.error_message = None
        idempotency_key = str(uuid.uuid4())

        # Create Transaction Record
        tx = TransactionRecord(
            idempotency_key=idempotency_key,
            category=TransactionCategory.AIRTIME,
            target_identifier=self.phone_number,
            network=network.value,
            amount=self.selected_amount,
            currency=self.selected_currency
        )
        self.storage.save_transaction(tx)

        # Generate fallback strings in case user needs USSD/SMS
        self.ussd_fallback_code = self.bridge.generate_recharge_ussd(
            network, self.phone_number, self.selected_amount
        )
        self.sms_fallback_info = self.bridge.generate_recharge_sms(
            network, self.phone_number, self.selected_amount, self.selected_currency
        )

        req = RechargeRequest(
            phone_number=self.phone_number,
            amount=self.selected_amount,
            currency=self.selected_currency,
            network=network,
            recharge_type=RechargeType.AIRTIME,
            idempotency_key=idempotency_key
        )

        try:
            if not is_online:
                # Device is offline: Queue transaction with AES encryption
                self.queue_service.enqueue_recharge(req, tx)
                self.last_result = {
                    "success": True,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": "Offline: Transaction encrypted and queued. Will auto-sync when online.",
                    "ussd_code": self.ussd_fallback_code,
                    "sms_info": self.sms_fallback_info
                }
                return self.last_result

            # Online: Call HOT v3 API
            res = self.client.recharge_airtime(req)
            tx.mark_success(ref=res.reference, token_or_pin=res.pin)
            self.storage.save_transaction(tx)

            # Deduct balance locally
            stock = self.storage.get_stock_balance()
            stock.deduct(self.selected_amount, self.selected_currency)
            self.storage.update_stock_balance(stock)

            self.last_result = {
                "success": True,
                "offline_queued": False,
                "reference": res.reference,
                "message": res.message,
                "pin": res.pin,
                "amount": res.amount,
                "currency": res.currency
            }
            return self.last_result

        except Exception as e:
            # On unexpected network drop during call: queue safely
            self.queue_service.enqueue_recharge(req, tx)
            self.last_result = {
                "success": True,
                "offline_queued": True,
                "reference": tx.id,
                "message": f"Network drop: Encrypted & saved to offline queue ({str(e)})",
                "ussd_code": self.ussd_fallback_code,
                "sms_info": self.sms_fallback_info
            }
            return self.last_result
        finally:
            self.is_processing = False

    def execute_bundle_recharge(self, bundle: BundleOption, is_online: bool = True) -> Dict[str, Any]:
        self.selected_bundle = bundle
        amount = bundle.price_usd if self.selected_currency == "USD" else bundle.price_zwg
        self.selected_amount = amount

        idempotency_key = str(uuid.uuid4())
        tx = TransactionRecord(
            idempotency_key=idempotency_key,
            category=TransactionCategory.BUNDLE,
            target_identifier=self.phone_number,
            recipient_name=bundle.title,
            network=bundle.network.value,
            amount=amount,
            currency=self.selected_currency
        )
        self.storage.save_transaction(tx)

        req = RechargeRequest(
            phone_number=self.phone_number,
            amount=amount,
            currency=self.selected_currency,
            network=bundle.network,
            recharge_type=RechargeType.DATA_BUNDLE,
            bundle_id=bundle.id,
            idempotency_key=idempotency_key
        )

        try:
            if not is_online:
                self.queue_service.enqueue_recharge(req, tx)
                return {
                    "success": True,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": f"Offline: {bundle.title} queued for auto-sync"
                }

            res = self.client.recharge_bundle(req)
            tx.mark_success(ref=res.reference)
            self.storage.save_transaction(tx)

            stock = self.storage.get_stock_balance()
            stock.deduct(amount, self.selected_currency)
            self.storage.update_stock_balance(stock)

            return {
                "success": True,
                "offline_queued": False,
                "reference": res.reference,
                "message": res.message
            }
        except Exception as e:
            self.queue_service.enqueue_recharge(req, tx)
            return {
                "success": True,
                "offline_queued": True,
                "reference": tx.id,
                "message": f"Connection lost: Saved to offline queue ({str(e)})"
            }
