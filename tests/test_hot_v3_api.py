"""
Unit tests for HOT Recharge v3 API endpoints and client
"""

import pytest
from fastapi.testclient import TestClient
from app.services.mock_hot_server import mock_app
from app.models.recharge import CarrierNetwork

client = TestClient(mock_app)

def test_stock_balance_query():
    resp = client.get("/api/v3/stock/balance", headers={"X-Account-Id": "HOT-123456789"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "usd_balance" in data
    assert "zwg_balance" in data
    assert data["usd_balance"] >= 0

def test_airtime_recharge():
    payload = {
        "phone_number": "0771234567",
        "amount": 1.00,
        "currency": "USD",
        "network": "ECONET",
        "recharge_type": "AIRTIME",
        "account_id": "HOT-123456789"
    }
    resp = client.post("/api/v3/recharge/airtime", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["amount"] == 1.00
    assert data["recipient"] == "0771234567"
    assert "pin" in data

def test_zesa_meter_lookup_and_purchase():
    # 1. Lookup
    lookup_resp = client.get("/api/v3/zesa/lookup/04123456789")
    assert lookup_resp.status_code == 200
    lookup_data = lookup_resp.json()
    assert lookup_data["success"] is True
    assert lookup_data["customer_name"] == "Tendai Moyo"

    # 2. Purchase
    purchase_payload = {
        "meter_number": "04123456789",
        "amount": 2.00,
        "currency": "USD",
        "customer_phone": "0771234567",
        "customer_name": "Tendai Moyo",
        "account_id": "HOT-123456789"
    }
    purchase_resp = client.post("/api/v3/zesa/purchase", json=purchase_payload)
    assert purchase_resp.status_code == 200
    pdata = purchase_resp.json()
    assert pdata["success"] is True
    assert len(pdata["token"].replace("-", "")) == 20
    assert pdata["kwh_units"] > 0
