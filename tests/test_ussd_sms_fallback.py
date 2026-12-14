"""
Unit tests for USSD and SMS Zero-Data Bridge
"""

from app.services.ussd_sms_bridge import UssdAndSmsBridge
from app.models.recharge import CarrierNetwork

def test_ussd_dial_string_generation():
    bridge = UssdAndSmsBridge()
    ussd = bridge.generate_recharge_ussd(CarrierNetwork.ECONET, "0771234567", 5.0)
    assert "*188*" in ussd
    assert "0771234567" in ussd
    assert ussd.endswith("#")

def test_zesa_ussd_and_sms():
    bridge = UssdAndSmsBridge()
    ussd = bridge.generate_zesa_ussd("04123456789", 10.0)
    assert "*188*2*04123456789*10#" in ussd or "*188*2*04123456789*10.0#" in ussd

    sms = bridge.generate_zesa_sms("04123456789", 10.0, "USD")
    assert sms["recipient"] == "30303"
    assert "HOT ZESA 04123456789 10.00 USD" in sms["body"]
