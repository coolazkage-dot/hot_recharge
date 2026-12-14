"""
Comprehensive Security Hardening, Financial Integrity, Safe Dial PIN,
Theme Persistence, and React SPA Verification Tests.
"""

import uuid
import pytest
from starlette.testclient import TestClient

from app.services.rate_limiter import rate_limiter
from run_app import create_app


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def make_client():
    def _factory():
        return TestClient(create_app(), follow_redirects=False)
    return _factory


def _register_user(client, prefix="sec"):
    uid = uuid.uuid4().hex[:6]
    username = f"{prefix}_{uid}"
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Test {uid}",
            "username": username,
            "email": f"{username}@hot.co.zw",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert resp.status_code == 200, resp.text
    return username


def test_health_and_security_headers(make_client):
    client = make_client()
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["simulated_provider_mode"] is True

    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert "Referrer-Policy" in r.headers
    assert "Content-Security-Policy" in r.headers
    assert "Permissions-Policy" in r.headers


def test_csrf_origin_and_payload_size_protection(make_client):
    client = make_client()
    _register_user(client, "csrf")

    r_csrf = client.post(
        "/api/app/wallet/deposit",
        json={"amount": 10.0, "currency": "USD"},
        headers={"Origin": "https://attacker.example"},
    )
    assert r_csrf.status_code == 403

    r_big = client.post(
        "/api/app/wallet/deposit",
        json={"amount": 10.0, "currency": "USD"},
        headers={"Content-Length": str(5 * 1024 * 1024)},
    )
    assert r_big.status_code == 413


def test_mass_assignment_and_invalid_amounts_rejected(make_client):
    client = make_client()
    uid = uuid.uuid4().hex[:6]

    # Extra role field on registration must be rejected (extra="forbid")
    r_role = client.post(
        "/api/auth/register",
        json={
            "full_name": "Admin Attacker",
            "username": f"att_{uid}",
            "email": f"att_{uid}@hot.co.zw",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "role": "ADMIN",
        },
    )
    assert r_role.status_code == 422

    _register_user(client, "val")
    # Negative deposit
    r_neg = client.post("/api/app/wallet/deposit", json={"amount": -50.0, "currency": "USD"})
    assert r_neg.status_code == 422

    # Excessively large deposit
    r_max = client.post("/api/app/wallet/deposit", json={"amount": 999999.0, "currency": "USD"})
    assert r_max.status_code == 400


def test_financial_integrity_and_idempotency(make_client):
    client = make_client()
    _register_user(client, "fin")

    bal0 = client.get("/api/app/wallet/balance").json()
    start_usd = bal0["usd_balance"]
    assert start_usd >= 5.0

    # Insufficient balance must fail cleanly without altering balance
    r_over = client.post(
        "/api/app/recharge/airtime",
        json={"phone_number": "0771234567", "amount": 500.0, "currency": "USD"},
    )
    assert r_over.status_code == 400
    assert client.get("/api/app/wallet/balance").json()["usd_balance"] == start_usd

    # Valid airtime recharge with idempotency key
    idem_key = str(uuid.uuid4())
    r_ok1 = client.post(
        "/api/app/recharge/airtime",
        json={"phone_number": "0771234567", "amount": 2.0, "currency": "USD", "idempotency_key": idem_key},
    )
    assert r_ok1.status_code == 200
    assert r_ok1.json()["success"] is True

    bal1 = client.get("/api/app/wallet/balance").json()["usd_balance"]
    assert bal1 == pytest.approx(start_usd - 2.0, abs=0.01)

    # Duplicate submission with same idempotency_key must NOT double-charge
    r_ok2 = client.post(
        "/api/app/recharge/airtime",
        json={"phone_number": "0771234567", "amount": 2.0, "currency": "USD", "idempotency_key": idem_key},
    )
    assert r_ok2.status_code == 200
    assert r_ok2.json().get("duplicate_prevented") is True
    assert client.get("/api/app/wallet/balance").json()["usd_balance"] == bal1


def test_safe_dial_pin_lifecycle_and_lockout(make_client):
    client = make_client()
    _register_user(client, "pin")

    # Initially no PIN
    st0 = client.get("/api/app/security/status").json()
    assert st0["has_pin"] is False

    # Verify before setting must fail
    r_uninit = client.post("/api/app/security/verify-pin", json={"pin": "1234"})
    assert r_uninit.status_code == 400

    # Set initial PIN
    r_set = client.post("/api/app/security/set-pin", json={"pin": "2468"})
    assert r_set.status_code == 200
    assert r_set.json()["has_pin"] is True

    # Updating PIN without current_pin must fail
    r_no_cur = client.post("/api/app/security/set-pin", json={"pin": "1357"})
    assert r_no_cur.status_code == 400

    # Updating PIN with wrong current_pin must fail
    r_bad_cur = client.post("/api/app/security/set-pin", json={"pin": "1357", "current_pin": "0000"})
    assert r_bad_cur.status_code == 401

    # Updating PIN with valid current_pin succeeds
    r_upd = client.post("/api/app/security/set-pin", json={"pin": "1357", "current_pin": "2468"})
    assert r_upd.status_code == 200

    # Verify valid new PIN
    r_vok = client.post("/api/app/security/verify-pin", json={"pin": "1357"})
    assert r_vok.status_code == 200
    assert r_vok.json()["success"] is True

    # 5 failed verify attempts trigger lockout
    for _ in range(5):
        r_fail = client.post("/api/app/security/verify-pin", json={"pin": "9999"})
        assert r_fail.status_code == 401
    r_locked = client.post("/api/app/security/verify-pin", json={"pin": "1357"})
    assert r_locked.status_code == 401
    assert "locked" in r_locked.json()["detail"].lower()

    # Biometric persistence
    r_bio = client.post("/api/app/security/biometric", json={"enabled": False})
    assert r_bio.status_code == 200
    assert client.get("/api/app/security/status").json()["biometric_enabled"] is False


def test_card_ownership_isolation_and_password_session_rotation(make_client):
    client_a = make_client()
    _register_user(client_a, "own_a")
    cards_a = client_a.get("/api/app/cards").json()
    card_a_id = cards_a[0]["id"]

    client_b = make_client()
    _register_user(client_b, "own_b")

    # User B cannot freeze or verify User A's virtual card
    assert client_b.post(f"/api/app/cards/{card_a_id}/toggle-status").status_code == 404
    assert client_b.post(f"/api/app/cards/{card_a_id}/verify-pin", json={"pin": "1234"}).status_code == 401

    # Password change revokes previous session token
    old_cookie = client_a.cookies.get("hot_session")
    r_chg = client_a.post(
        "/api/auth/change-password",
        json={
            "current_password": "Password123!",
            "new_password": "NewSecure456!",
            "confirm_password": "NewSecure456!",
        },
    )
    assert r_chg.status_code == 200

    stale_client = make_client()
    stale_client.cookies.set("hot_session", old_cookie)
    assert stale_client.get("/api/auth/me").status_code == 401
    assert client_a.get("/api/auth/me").status_code == 200


def test_theme_fouc_script_and_react_spa_serving(make_client):
    client = make_client()
    for path in ("/login", "/register", "/app"):
        r = client.get(path)
        assert r.status_code == 200
        assert "hot_theme" in r.text
        assert "data-theme" in r.text

    _register_user(client, "theme")
    r_shell = client.get("/")
    assert r_shell.status_code == 200
    assert "hot_theme" in r_shell.text
    assert "theme-toggle-btn" in r_shell.text
    assert "safe-dial-host" in r_shell.text
    assert "glass-shatter-overlay" in r_shell.text


def test_login_rate_limiting(make_client):
    client = make_client()
    username = _register_user(client, "rl")
    for i in range(10):
        r = client.post("/api/auth/login", json={"username": username, "password": "WrongPassword!"})
        assert r.status_code in (401, 429)
    r_blocked = client.post("/api/auth/login", json={"username": username, "password": "WrongPassword!"})
    assert r_blocked.status_code == 429
    assert "Retry-After" in r_blocked.headers
