"""
Automated Security, Authentication, Virtual Cards, and Blockchain Integration Tests
Verifies all requirements for HOT Recharge access control and cryptographic ledger.
"""

import uuid
import pytest
from starlette.testclient import TestClient
from run_app import create_app
from app.services.storage_service import storage_service
from app.services.blockchain_service import blockchain_service

@pytest.fixture
def get_client():
    def _factory():
        app = create_app()
        return TestClient(app, follow_redirects=False)
    return _factory

def test_unauthenticated_access_redirects_to_login(get_client):
    """Visiting '/' without a session cookie must redirect to /login (302)."""
    client = get_client()
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login"

def test_unauthenticated_api_returns_401(get_client):
    """Protected API endpoints must reject unauthenticated requests with HTTP 401."""
    client = get_client()
    endpoints = [
        ("GET", "/api/app/balances"),
        ("GET", "/api/app/transactions"),
        ("GET", "/api/app/cards"),
        ("GET", "/api/app/wallet/balance"),
        ("POST", "/api/app/recharge/airtime"),
        ("POST", "/api/app/zesa/purchase"),
        ("GET", "/api/auth/me"),
    ]
    for method, path in endpoints:
        if method == "GET":
            r = client.get(path)
        else:
            r = client.post(path, json={})
        assert r.status_code == 401, f"{method} {path} should return 401, got {r.status_code}"

def test_separate_login_and_register_pages_accessible(get_client):
    """Login and Register pages are standalone and publicly accessible."""
    client = get_client()
    r_login = client.get("/login")
    assert r_login.status_code == 200
    assert "Welcome Back" in r_login.text
    assert "Sign in to your HOT Recharge account" in r_login.text

    r_reg = client.get("/register")
    assert r_reg.status_code == 200
    assert "Create Account" in r_reg.text
    assert "Join HOT Recharge today" in r_reg.text

def test_registration_and_login_flow(get_client):
    """Test user registration with validation, duplicate checks, and password hashing."""
    client = get_client()
    uid = uuid.uuid4().hex[:6]
    username = f"user_{uid}"
    email = f"user_{uid}@hot.co.zw"
    user_payload = {
        "full_name": "Tatenda Chitepo",
        "username": username,
        "email": email,
        "password": "SecurePassword123!",
        "confirm_password": "SecurePassword123!"
    }

    # 1. Successful registration
    r = client.post("/api/auth/register", json=user_payload)
    assert r.status_code == 200
    assert r.json()["success"] is True
    assert "hot_session" in client.cookies

    # 2. Prevent duplicate username
    client2 = get_client()
    r_dup_user = client2.post("/api/auth/register", json={**user_payload, "email": f"diff_{uid}@hot.co.zw"})
    assert r_dup_user.status_code == 409
    assert "Username is already taken" in r_dup_user.json()["detail"]

    # 3. Prevent duplicate email
    r_dup_email = client2.post("/api/auth/register", json={**user_payload, "username": f"diff_{uid}"})
    assert r_dup_email.status_code == 409
    assert "email already exists" in r_dup_email.json()["detail"]

    # 4. Login with invalid password fails
    r_fail = client2.post("/api/auth/login", json={"username": username, "password": "WrongPassword"})
    assert r_fail.status_code == 401

    # 5. Login with valid credentials succeeds and sets cookie
    r_login = client2.post("/api/auth/login", json={"username": username, "password": "SecurePassword123!"})
    assert r_login.status_code == 200
    assert "hot_session" in client2.cookies

    # 6. Authenticated user can access dashboard and protected APIs
    r_home = client2.get("/")
    assert r_home.status_code == 200
    assert "Tatenda Chitepo" in r_home.text

    r_me = client2.get("/api/auth/me")
    assert r_me.status_code == 200
    assert r_me.json()["username"] == username

    # 7. Logout revokes session
    r_logout = client2.post("/api/auth/logout")
    assert r_logout.status_code == 200

    # 8. Access after logout must redirect / return 401
    r_after = client2.get("/")
    assert r_after.status_code == 302
    assert r_after.headers["location"] == "/login"

def test_user_wallet_isolation_and_recharge_voucher(get_client):
    """Each user has their own isolated wallet, and vouchers prevent duplicate redemption."""
    client_a = get_client()
    uid_a = uuid.uuid4().hex[:6]
    r_a = client_a.post("/api/auth/register", json={
        "full_name": "User Alpha",
        "username": f"alpha_{uid_a}",
        "email": f"alpha_{uid_a}@hot.co.zw",
        "password": "Password123!",
        "confirm_password": "Password123!"
    })
    assert r_a.status_code == 200

    client_b = get_client()
    uid_b = uuid.uuid4().hex[:6]
    r_b = client_b.post("/api/auth/register", json={
        "full_name": "User Beta",
        "username": f"beta_{uid_b}",
        "email": f"beta_{uid_b}@hot.co.zw",
        "password": "Password123!",
        "confirm_password": "Password123!"
    })
    assert r_b.status_code == 200

    # User A deposits $25.00
    r_dep = client_a.post("/api/app/wallet/deposit", json={"amount": 25.0, "currency": "USD"})
    assert r_dep.status_code == 200
    bal_a = client_a.get("/api/app/wallet/balance").json()

    # User B's balance is isolated
    bal_b = client_b.get("/api/app/wallet/balance").json()
    assert bal_a["usd_balance"] != bal_b["usd_balance"]

    # Seed a unique test voucher
    test_code = f"HOT-TEST-{uuid.uuid4().hex[:6].upper()}"
    with storage_service._get_connection() as conn:
        conn.execute("INSERT INTO recharge_vouchers (code, amount, currency, is_redeemed, created_at) VALUES (?, 10.0, 'USD', 0, datetime('now'))", (test_code,))
        conn.commit()

    # User A redeems voucher
    r_redeem = client_a.post("/api/app/recharge/redeem-code", json={"code": test_code})
    assert r_redeem.status_code == 200
    assert r_redeem.json()["success"] is True

    # User B attempting to redeem the same voucher must be rejected
    r_dup = client_b.post("/api/app/recharge/redeem-code", json={"code": test_code})
    assert r_dup.status_code == 400
    assert "already been redeemed" in r_dup.json()["error"]

def test_virtual_cards_security_and_management(get_client):
    """Virtual cards can be created, frozen/unfrozen, and PIN-verified."""
    client = get_client()
    uid = uuid.uuid4().hex[:6]
    r = client.post("/api/auth/register", json={
        "full_name": "Rudo Moyo",
        "username": f"rudo_{uid}",
        "email": f"rudo_{uid}@hot.co.zw",
        "password": "Password123!",
        "confirm_password": "Password123!"
    })
    assert r.status_code == 200

    # Get cards (starter card auto-created)
    r_cards = client.get("/api/app/cards")
    assert r_cards.status_code == 200
    cards = r_cards.json()
    assert len(cards) >= 1
    card_id = cards[0]["id"]
    assert cards[0]["status"] == "ACTIVE"
    assert cards[0]["masked_cvv"] == "***"

    # Freeze card
    r_toggle = client.post(f"/api/app/cards/{card_id}/toggle-status")
    assert r_toggle.status_code == 200
    assert r_toggle.json()["status"] == "FROZEN"

    # Unfreeze card
    r_unfreeze = client.post(f"/api/app/cards/{card_id}/toggle-status")
    assert r_unfreeze.json()["status"] == "ACTIVE"

    # Verify PIN to reveal CVV and full card number
    r_pin_wrong = client.post(f"/api/app/cards/{card_id}/verify-pin", json={"pin": "9999"})
    assert r_pin_wrong.json()["success"] is False

    r_pin_ok = client.post(f"/api/app/cards/{card_id}/verify-pin", json={"pin": "1234"})
    assert r_pin_ok.json()["success"] is True
    assert "cvv" in r_pin_ok.json()

def test_blockchain_cryptographic_audit_and_privacy(get_client):
    """Blockchain endpoints require auth, verify integrity, enforce block ownership, and hash PII."""
    client = get_client()
    # 0. Unauthenticated requests must be rejected with 401
    assert client.get("/api/app/blockchain/verify").status_code == 401
    assert client.get("/api/app/blockchain/chain").status_code == 401

    # Register & authenticate User A
    uid = uuid.uuid4().hex[:6]
    r_reg = client.post("/api/auth/register", json={
        "full_name": "Kuda Mupfumi",
        "username": f"kuda_{uid}",
        "email": f"kuda_{uid}@hot.co.zw",
        "password": "Password123!",
        "confirm_password": "Password123!"
    })
    assert r_reg.status_code == 200
    me = client.get("/api/auth/me").json()

    # 1. Blockchain initial integrity verification
    r_verify = client.get("/api/app/blockchain/verify")
    assert r_verify.status_code == 200
    assert r_verify.json()["valid"] is True
    assert r_verify.json()["block_count"] >= 1  # At least Genesis block

    # 2. Mine a transaction block owned by User A
    raw_phone = "0771234567"
    block = blockchain_service.add_transaction_block(
        transaction_id=f"HOT-AIR-{uid.upper()}",
        tx_type="AIRTIME",
        recipient=raw_phone,
        amount=5.0,
        currency="USD",
        user_id=me["id"],
    )
    assert block.index >= 1
    assert block.hash.startswith("00")  # Proof of work difficulty 2
    # CRITICAL PRIVACY RULE: Raw phone number must NEVER be stored on-chain!
    assert raw_phone not in block.recipient_hash
    assert len(block.recipient_hash) == 64  # SHA-256 hash length

    # 3. Chain validation must still pass after appending block
    validation = blockchain_service.validate_chain()
    assert validation["valid"] is True
    assert len(validation["issues"]) == 0

    # 4. User B cannot inspect User A's block by index
    client_b = get_client()
    uid_b = uuid.uuid4().hex[:6]
    client_b.post("/api/auth/register", json={
        "full_name": "Chipo Ndlovu",
        "username": f"chipo_{uid_b}",
        "email": f"chipo_{uid_b}@hot.co.zw",
        "password": "Password123!",
        "confirm_password": "Password123!"
    })
    r_other = client_b.get(f"/api/app/blockchain/block/{block.index}")
    assert r_other.status_code == 403
