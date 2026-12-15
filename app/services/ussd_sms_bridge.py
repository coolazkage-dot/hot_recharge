"""
USSD and SMS Fallback Bridge
Solves the "Zero-Data Paradox" in Zimbabwe.
Enables instant USSD dialing and encrypted/formatted SMS backup when internet is unavailable.
"""

from typing import Dict, Any, Optional
from app.models.recharge import CarrierNetwork, RechargeType

class UssdAndSmsBridge:
    HOT_USSD_CODE = "*188#"
    HOT_SMS_GATEWAY = "30303"

    # USSD Dialing string templates
    USSD_TEMPLATES = {
        CarrierNetwork.ECONET: {
            "airtime_self": "*140*{amount}#",
            "airtime_other": "*140*{amount}*{phone}#",
            "ecocash_merchant": "*151*2*2*HOTCODE*{amount}#",
            "direct_bundle": "*143#"
        },
        CarrierNetwork.NETONE: {
            "airtime_self": "*171*{amount}#",
            "airtime_other": "*171*{amount}*{phone}#",
            "onemoney_merchant": "*111*2*2*HOTCODE*{amount}#"
        },
        CarrierNetwork.TELECEL: {
            "airtime_self": "*144*{amount}#",
            "airtime_other": "*144*{amount}*{phone}#",
            "telecash_merchant": "*888*2*2*HOTCODE*{amount}#"
        }
    }

    def generate_recharge_ussd(self, network: CarrierNetwork, phone: str, amount: float) -> str:
        """
        Generates standard USSD string for direct dial on device.
        Format tel:*188*1*phone*amount#
        """
        amt_str = f"{amount:.2f}".rstrip("0").rstrip(".")
        clean_phone = phone.strip().replace("+263", "0").replace(" ", "")
        
        # HOT Recharge USSD gateway format
        return f"*188*1*{clean_phone}*{amt_str}#"

    def generate_zesa_ussd(self, meter_number: str, amount: float) -> str:
        """
        Generates USSD string for direct ZESA electricity token purchase.
        Format tel:*188*2*meter*amount#
        """
        amt_str = f"{amount:.2f}".rstrip("0").rstrip(".")
        return f"*188*2*{meter_number}*{amt_str}#"

    def generate_recharge_sms(self, network: CarrierNetwork, phone: str, amount: float, currency: str = "USD") -> Dict[str, str]:
        """
        Generates standard SMS payload for HOT Recharge SMS Gateway.
        """
        clean_phone = phone.strip().replace("+263", "0").replace(" ", "")
        body = f"HOT AIRTIME {network.value} {clean_phone} {amount:.2f} {currency}"
        return {
            "recipient": self.HOT_SMS_GATEWAY,
            "body": body,
            "sms_uri": f"sms:{self.HOT_SMS_GATEWAY}?body={body.replace(' ', '%20')}"
        }

    def generate_zesa_sms(self, meter_number: str, amount: float, currency: str = "USD") -> Dict[str, str]:
        """
        Generates SMS payload for ZESA token purchase via SMS gateway.
        """
        body = f"HOT ZESA {meter_number} {amount:.2f} {currency}"
        return {
            "recipient": self.HOT_SMS_GATEWAY,
            "body": body,
            "sms_uri": f"sms:{self.HOT_SMS_GATEWAY}?body={body.replace(' ', '%20')}"
        }

    def generate_payment_ussd(self, biller_id: str, account_reference: str, amount: float) -> str:
        """
        Generates USSD string for bill or merchant payment.
        Format *188*3*biller*account*amount#
        """
        amt_str = f"{amount:.2f}".rstrip("0").rstrip(".")
        clean_ref = account_reference.strip().replace(" ", "")
        return f"*188*3*{biller_id}*{clean_ref}*{amt_str}#"

    def generate_payment_sms(
        self, biller_id: str, account_reference: str, amount: float, currency: str = "USD"
    ) -> Dict[str, str]:
        """
        Generates SMS payload for bill or merchant payment via SMS gateway.
        """
        clean_ref = account_reference.strip().replace(" ", "")
        body = f"HOT PAY {biller_id.upper()} {clean_ref} {amount:.2f} {currency}"
        return {
            "recipient": self.HOT_SMS_GATEWAY,
            "body": body,
            "sms_uri": f"sms:{self.HOT_SMS_GATEWAY}?body={body.replace(' ', '%20')}"
        }

ussd_sms_bridge = UssdAndSmsBridge()
