"""
Tests for Mobile Bearer Token Auth, Capacitor CORS Origins, Bill/Merchant Payments,
Encrypted Virtual Card PAN storage, and Rate Limiting Hardening.
"""

import uuid
import pytest
from starlette.testclient import TestClient

from app.services.auth_service import signer
from app.services.rate_limiter import rate_limiter
from app.services.storage_service import storage_service
from run_app import create_app


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def client():
    return TestClient(create_app(), follow_redirects=False)


def _register_mobile(client, prefix="mob"):
    uid = uuid.uuid4().hex[:6]
    username = f"{prefix}_{uid}"
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Mobile {uid}",
            "username": username,
            "email": f"{username}@hot.co.zw",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
        headers={"Origin": "https://localhost"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("token"), "Mobile registration must return Bearer token"
    return username, body["token"]


def test_bearer_token_auth_revocation_and_no_legacy_int_bypass(client):
    username, token = _register_mobile(client, "bearer")

    # Separate client with NO cookies, using Authorization: Bearer
    mob_client = TestClient(create_app(), follow_redirects=False)
    r_me = mob_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r_me.status_code == 200
    assert r_me.json()["username"] == username

    # Bare integer signed token must be rejected (no unrevocable legacy branch)
    legacy_token = signer.sign("1").decode("utf-8")
    r_legacy = mob_client.get("/api/auth/me", headers={"Authorization": f"Bearer {legacy_token}"})
    assert r_legacy.status_code == 401

    # Logout via Bearer header revokes session server-side
    r_logout = mob_client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {token}", "Origin": "capacitor://localhost"},
    )
    assert r_logout.status_code == 200
    r_after = mob_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r_after.status_code == 401


def test_bill_and_merchant_payments_flow_and_idempotency(client):
    _, token = _register_mobile(client, "pay")
    headers = {"Authorization": f"Bearer {token}", "Origin": "https://localhost"}

    # List billers
    r_billers = client.get("/api/app/payments/billers", headers=headers)
    assert r_billers.status_code == 200
    billers = r_billers.json()
    assert any(b["id"] == "city-harare" for b in billers)

    bal0 = client.get("/api/app/wallet/balance", headers=headers).json()["usd_balance"]
    idem_key = str(uuid.uuid4())

    r_pay1 = client.post(
        "/api/app/payments/pay",
        json={
            "biller_id": "city-harare",
            "account_reference": "104829301",
            "amount": 5.0,
            "currency": "USD",
            "idempotency_key": idem_key,
        },
        headers=headers,
    )
    assert r_pay1.status_code == 200, r_pay1.text
    p1 = r_pay1.json()
    assert p1["success"] is True
    assert p1["receipt_code"]

    bal1 = client.get("/api/app/wallet/balance", headers=headers).json()["usd_balance"]
    assert bal1 == pytest.approx(bal0 - 5.0, abs=0.01)

    # Duplicate idempotency key does not double-charge
    r_pay2 = client.post(
        "/api/app/payments/pay",
        json={
            "biller_id": "city-harare",
            "account_reference": "104829301",
            "amount": 5.0,
            "currency": "USD",
            "idempotency_key": idem_key,
        },
        headers=headers,
    )
    assert r_pay2.status_code == 200
    assert r_pay2.json().get("duplicate_prevented") is True
    assert client.get("/api/app/wallet/balance", headers=headers).json()["usd_balance"] == bal1


def test_virtual_card_pan_encrypted_at_rest_in_sqlite(client):
    _, token = _register_mobile(client, "cardenc")
    headers = {"Authorization": f"Bearer {token}"}

    cards = client.get("/api/app/cards", headers=headers).json()
    assert len(cards) >= 1
    card_id = cards[0]["id"]

    with storage_service._get_connection() as conn:
        row = conn.execute("SELECT card_number, encrypted_pan, encrypted_cvv FROM virtual_cards WHERE id = ?", (card_id,)).fetchone()
        assert row is not None
        assert "•" in row["card_number"], "Plaintext PAN must not be stored in card_number column"
        assert row["encrypted_pan"]
        assert row["encrypted_cvv"]

    unlocked = client.post(f"/api/app/cards/{card_id}/verify-pin", json={"pin": "1234"}, headers=headers).json()
    assert unlocked["success"] is True
    assert len(unlocked["card_number"]) == 16
    assert unlocked["card_number"].isdigit()


def test_xff_spoofing_cannot_bypass_login_rate_limit(client):
    username, _ = _register_mobile(client, "xff")
    for i in range(10):
        client.post(
            "/api/auth/login",
            json={"username": username, "password": "WrongPassword!"},
            headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
        )
    r_blocked = client.post(
        "/api/auth/login",
        json={"username": username, "password": "WrongPassword!"},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert r_blocked.status_code == 429
