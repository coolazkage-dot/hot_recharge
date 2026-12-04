"""
ZESA ViewModel (MVVM Architecture)
Manates meter lookup, token purchase, 20-digit token formatting,
saved meter bookmarks, and offline backup.
"""

from typing import Optional, List, Dict, Any
import uuid

from app.models.zesa import (
    ZesaCustomerLookup,
    ZesaPurchaseRequest,
    ZesaPurchaseResponse,
    format_20_digit_token,
)
from app.models.transaction import TransactionRecord, TransactionCategory, TransactionStatus
from app.services.storage_service import StorageService, storage_service
from app.services.hot_v3_client import HotV3ApiClient, hot_api_client
from app.services.offline_queue_service import OfflineQueueService, offline_queue_service
from app.services.ussd_sms_bridge import UssdAndSmsBridge, ussd_sms_bridge

class ZesaViewModel:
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
        except Exception as e:
            self.error_message = f"Meter verification failed: {str(e)}"
            self.verified_customer = None
            return None
        finally:
            self.is_looking_up = False

    def purchase_token(self, is_online: bool = True) -> Dict[str, Any]:
        if not self.meter_number or len(self.meter_number) != 11:
            self.error_message = "Valid 11-digit meter required"
            return {"success": False, "error": self.error_message}

        if self.amount <= 0:
            self.error_message = "Purchase amount must be positive"
            return {"success": False, "error": self.error_message}

        self.is_purchasing = True
        self.error_message = None
        idempotency_key = str(uuid.uuid4())

        cust_name = self.verified_customer.customer_name if self.verified_customer else "ZESA Consumer"

        tx = TransactionRecord(
            idempotency_key=idempotency_key,
            category=TransactionCategory.ZESA,
            target_identifier=self.meter_number,
            recipient_name=cust_name,
            network="ZESA",
            amount=self.amount,
            currency=self.currency
        )
        self.storage.save_transaction(tx)

        req = ZesaPurchaseRequest(
            meter_number=self.meter_number,
            amount=self.amount,
            currency=self.currency,
            customer_phone=self.customer_phone,
            customer_name=cust_name,
            idempotency_key=idempotency_key
        )

        try:
            if not is_online:
                self.queue_service.enqueue_zesa(req, tx)
                ussd = self.bridge.generate_zesa_ussd(self.meter_number, self.amount)
                sms = self.bridge.generate_zesa_sms(self.meter_number, self.amount, self.currency)
                return {
                    "success": True,
                    "offline_queued": True,
                    "reference": tx.id,
                    "message": "Offline: ZESA request encrypted & queued. Auto-syncing when online.",
                    "ussd_code": ussd,
                    "sms_info": sms
                }

            res = self.client.purchase_zesa_token(req)
            self.latest_purchase = res
            
            # Format 20 digits: XXXX-XXXX-XXXX-XXXX-XXXX
            formatted_token = format_20_digit_token(res.token)
            tx.mark_success(ref=res.reference, token_or_pin=formatted_token)
            self.storage.save_transaction(tx)

            # Auto-save meter to bookmarks
            self.storage.save_meter(self.meter_number, nickname=cust_name[:15], customer_name=cust_name)

            # Deduct balance
            stock = self.storage.get_stock_balance()
            stock.deduct(self.amount, self.currency)
            self.storage.update_stock_balance(stock)

            return {
                "success": True,
                "offline_queued": False,
                "reference": res.reference,
                "token": formatted_token,
                "kwh_units": res.kwh_units,
                "customer_name": res.customer_name,
                "amount": res.amount_paid,
                "currency": res.currency,
                "message": res.message
            }
        except Exception as e:
            self.queue_service.enqueue_zesa(req, tx)
            return {
                "success": True,
                "offline_queued": True,
                "reference": tx.id,
                "message": f"Network error: ZESA token queued offline ({str(e)})"
            }
        finally:
            self.is_purchasing = False

    def get_saved_meters(self) -> List[Dict[str, str]]:
        return self.storage.get_saved_meters()

    def save_meter_bookmark(self, meter: str, nickname: str):
        self.storage.save_meter(meter, nickname, self.verified_customer.customer_name if self.verified_customer else "")
