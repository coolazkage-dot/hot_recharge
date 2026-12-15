"""
Bill & Merchant Payment Models
Supports utility bills, municipal rates, broadband, insurance, and merchant till payments.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class BillerOption(BaseModel):
    id: str
    name: str
    category: str
    account_label: str
    sample_account: str
    description: str


class PaymentRequest(BaseModel):
    biller_id: str = Field(..., min_length=2, max_length=64)
    account_reference: str = Field(..., min_length=3, max_length=64)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG)$")
    customer_phone: Optional[str] = "0771234567"
    account_id: str = "HOT-123456789"
    idempotency_key: Optional[str] = None


class PaymentResponse(BaseModel):
    success: bool
    reference: str
    biller_id: str
    biller_name: str
    account_reference: str
    amount: float
    currency: str
    receipt_code: Optional[str] = None
    message: str
    timestamp: str


CATALOG_BILLERS: List[BillerOption] = [
    BillerOption(
        id="city-harare",
        name="City of Harare Water & Rates",
        category="MUNICIPAL",
        account_label="Account Number",
        sample_account="104829301",
        description="Pay municipal water, refuse, and property rates.",
    ),
    BillerOption(
        id="zinwa-water",
        name="ZINWA Prepaid / Postpaid Water",
        category="WATER",
        account_label="ZINWA Account / Meter",
        sample_account="ZW-902184",
        description="National water utility bill settlement.",
    ),
    BillerOption(
        id="telone-bill",
        name="TelOne Landline & Fibre Bill",
        category="INTERNET",
        account_label="TelOne Account / Phone",
        sample_account="0242123456",
        description="Settle TelOne ADSL, Fibre, or landline invoice.",
    ),
    BillerOption(
        id="nyaradzo-life",
        name="Nyaradzo Funeral Policy",
        category="INSURANCE",
        account_label="Policy Number",
        sample_account="NYR-448291",
        description="Monthly policy premium payment.",
    ),
    BillerOption(
        id="dstv-zw",
        name="DStv Zimbabwe Subscription",
        category="TV",
        account_label="Smartcard / IUC Number",
        sample_account="7028491023",
        description="Instant DStv bouquet renewal.",
    ),
    BillerOption(
        id="hot-merchant",
        name="HOT Merchant Till Payment",
        category="MERCHANT",
        account_label="Merchant Till Code",
        sample_account="TILL-88412",
        description="Direct merchant till / retail checkout payment.",
    ),
]
