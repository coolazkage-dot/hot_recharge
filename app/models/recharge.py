"""
Recharge and Bundle Models
Networks: Econet, NetOne, Telecel
Recharge Types: Direct Airtime, Data Bundles, Voice Bundles, SMS Bundles
"""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field

class CarrierNetwork(str, Enum):
    ECONET = "ECONET"
    NETONE = "NETONE"
    TELECEL = "TELECEL"
    TELONE = "TELONE"
    UNKNOWN = "UNKNOWN"

class RechargeType(str, Enum):
    AIRTIME = "AIRTIME"
    DATA_BUNDLE = "DATA_BUNDLE"
    VOICE_BUNDLE = "VOICE_BUNDLE"
    SMS_BUNDLE = "SMS_BUNDLE"

class BundleOption(BaseModel):
    id: str
    network: CarrierNetwork
    title: str
    description: str
    price_usd: float
    price_zwg: float
    validity: str
    data_allowance: str

class RechargeRequest(BaseModel):
    phone_number: str = Field(..., description="Target mobile number (e.g., 0771234567)")
    amount: float = Field(..., gt=0, description="Amount in selected currency")
    currency: str = Field(default="USD", pattern="^(USD|ZWG)$")
    network: CarrierNetwork = CarrierNetwork.UNKNOWN
    recharge_type: RechargeType = RechargeType.AIRTIME
    bundle_id: Optional[str] = None
    account_id: str = "HOT-123456789"
    idempotency_key: Optional[str] = None

class RechargeResponse(BaseModel):
    success: bool
    reference: str
    network: CarrierNetwork
    recipient: str
    amount: float
    currency: str
    new_balance: float
    discount_applied: float = 0.0
    pin: Optional[str] = None  # Voucher PIN if PIN-based recharge
    message: str
    timestamp: str

# Standard bundle catalog for Zimbabwe MNOs
CATALOG_BUNDLES: list[BundleOption] = [
    # Econet Bundles
    BundleOption(
        id="eco-daily-1gb",
        network=CarrierNetwork.ECONET,
        title="Econet 1GB Daily",
        description="1024 MB valid for 24 hours",
        price_usd=2.00,
        price_zwg=40.00,
        validity="24 Hours",
        data_allowance="1 GB"
    ),
    BundleOption(
        id="eco-weekly-2gb",
        network=CarrierNetwork.ECONET,
        title="Econet 2.5GB Weekly",
        description="2560 MB anytime data valid for 7 days",
        price_usd=5.00,
        price_zwg=100.00,
        validity="7 Days",
        data_allowance="2.5 GB"
    ),
    BundleOption(
        id="eco-monthly-10gb",
        network=CarrierNetwork.ECONET,
        title="Econet 10GB Monthly",
        description="10 GB anytime browsing data",
        price_usd=15.00,
        price_zwg=300.00,
        validity="30 Days",
        data_allowance="10 GB"
    ),

    # NetOne Bundles
    BundleOption(
        id="net-onefusion-1",
        network=CarrierNetwork.NETONE,
        title="NetOne OneFusion Lite",
        description="800MB Data + 30 Mins On-Net + 15 SMS",
        price_usd=3.00,
        price_zwg=60.00,
        validity="7 Days",
        data_allowance="800 MB + Voice"
    ),
    BundleOption(
        id="net-weekly-5gb",
        network=CarrierNetwork.NETONE,
        title="NetOne 5GB Mega Weekly",
        description="5120 MB high speed internet",
        price_usd=7.00,
        price_zwg=140.00,
        validity="7 Days",
        data_allowance="5 GB"
    ),

    # Telecel Bundles
    BundleOption(
        id="tel-megaboost-2",
        network=CarrierNetwork.TELECEL,
        title="Telecel MegaBoost Combo",
        description="1.5GB Data + 40 mins talk time",
        price_usd=2.50,
        price_zwg=50.00,
        validity="7 Days",
        data_allowance="1.5 GB + Voice"
    ),

    # TelOne Bundles
    BundleOption(
        id="telone-blaze-5gb",
        network=CarrierNetwork.TELONE,
        title="TelOne Blaze LTE 5GB",
        description="5GB high-speed Blaze LTE broadband",
        price_usd=5.00,
        price_zwg=100.00,
        validity="30 Days",
        data_allowance="5 GB"
    ),
    BundleOption(
        id="telone-adsl-10gb",
        network=CarrierNetwork.TELONE,
        title="TelOne ADSL/Fibre 10GB",
        description="10GB fixed broadband recharge",
        price_usd=10.00,
        price_zwg=200.00,
        validity="30 Days",
        data_allowance="10 GB"
    ),
]

def detect_carrier(phone_number: str) -> CarrierNetwork:
    """Auto-detect carrier based on Zimbabwean phone prefix"""
    clean_num = phone_number.strip().replace(" ", "").replace("-", "")
    if clean_num.startswith("+263"):
        clean_num = "0" + clean_num[4:]
    
    if clean_num.startswith("077") or clean_num.startswith("078"):
        return CarrierNetwork.ECONET
    elif clean_num.startswith("071"):
        return CarrierNetwork.NETONE
    elif clean_num.startswith("073"):
        return CarrierNetwork.TELECEL
    elif (
        clean_num.startswith("024")
        or clean_num.startswith("029")
        or clean_num.startswith("08677")
    ):
        return CarrierNetwork.TELONE
    return CarrierNetwork.UNKNOWN
