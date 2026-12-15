"""
Automated tests for Module 1 (Send Money) and Module 2 (Receive Money / Payment Requests).
"""

from datetime import datetime, timedelta, timezone
import tempfile
import uuid

from fastapi.testclient import TestClient
import pytest

from app.services.rate_limiter import rate_limiter
from app.services.storage_service import storage_service
from run_app import app


@pytest.fixture()
def client_and_db():
    prev_db = storage_service.db_path
    rate_limiter.reset()
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = f"{tmpdir}/test_p2p.db"
        storage_service.reconfigure(db_path)
        try:
            with TestClient(app) as client:
                yield client
        finally:
            storage_service.reconfigure(prev_db)


def _register_and_pin(client: TestClient, username: str, email: str, phone: str, pin: str = "1234"):
    client.cookies.clear()
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": f"User {username}",
            "username": username,
            "email": email,
            "phone_number": phone,
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert reg.status_code == 200, reg.text
    token = reg.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    pin_res = client.post("/api/app/security/set-pin", json={"pin": pin}, headers=headers)
    assert pin_res.status_code == 200, pin_res.text
    me = client.get("/api/auth/me", headers=headers).json()
    return headers, me


def test_p2p_send_money_full_flow_and_idempotency(client_and_db):
    c = client_and_db
    alice_h, alice = _register_and_pin(c, "alice_zw", "alice@example.com", "0771112222", "1234")
    bob_h, bob = _register_and_pin(c, "bob_zw", "bob@example.com", "+263773334444", "5678")

    # 1. Lookup by phone & HOT Account ID
    r1 = c.get("/api/app/transfers/lookup?query=0773334444", headers=alice_h)
    assert r1.status_code == 200
    assert r1.json()["recipient"]["hot_account_id"] == bob["hot_account_id"]
    assert r1.json()["is_self"] is False

    # 2. Self-lookup flagged
    r_self = c.get(f"/api/app/transfers/lookup?query={alice['hot_account_id']}", headers=alice_h)
    assert r_self.status_code == 200
    assert r_self.json()["is_self"] is True

    # 3. Quote check
    q = c.get("/api/app/transfers/quote?amount=10&currency=USD", headers=alice_h)
    assert q.status_code == 200
    assert q.json()["fee"] == 0.05
    assert q.json()["total_debit"] == 10.05

    # 4. Wrong PIN rejected
    bad_pin = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 5.0,
            "currency": "USD",
            "description": "Test",
            "pin": "9999",
        },
        headers=alice_h,
    )
    assert bad_pin.status_code == 403

    # 5. Valid transfer with idempotency key
    idem = str(uuid.uuid4())
    send_res = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 5.0,
            "currency": "USD",
            "description": "Lunch",
            "pin": "1234",
            "idempotency_key": idem,
        },
        headers=alice_h,
    )
    assert send_res.status_code == 200, send_res.text
    receipt = send_res.json()["receipt"]
    assert receipt["amount"] == 5.0
    assert receipt["fee"] == 0.05
    assert receipt["total_debited"] == 5.05
    assert receipt["usd_balance"] == 9.95  # 15.00 - 5.05

    # 6. Idempotent replay does NOT double-debit
    replay = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 5.0,
            "currency": "USD",
            "description": "Lunch",
            "pin": "1234",
            "idempotency_key": idem,
        },
        headers=alice_h,
    )
    assert replay.status_code == 200
    assert replay.json()["receipt"]["idempotent_replay"] is True
    assert replay.json()["receipt"]["usd_balance"] == 9.95

    # 7. Bob received notification & balance
    bob_bal = c.get("/api/app/balances", headers=bob_h).json()
    assert bob_bal["user_usd_balance"] == 20.00  # 15.00 + 5.00
    notifs = c.get("/api/app/notifications", headers=bob_h).json()
    assert notifs["unread_count"] == 1
    assert notifs["notifications"][0]["reference_id"] == receipt["reference"]


def test_receive_money_payment_request_lifecycle(client_and_db):
    c = client_and_db
    alice_h, _ = _register_and_pin(c, "alice_req", "alicer@example.com", "0771000001", "1234")
    bob_h, _ = _register_and_pin(c, "bob_req", "bobr@example.com", "0771000002", "5678")

    # Bob creates a payment request
    create = c.post(
        "/api/app/requests",
        json={"amount": 4.0, "currency": "USD", "description": "Taxi fare", "expires_in_minutes": 60},
        headers=bob_h,
    )
    assert create.status_code == 200
    req_id = create.json()["request"]["request_id"]

    # Bob cannot pay his own request
    self_pay = c.post(f"/api/app/requests/{req_id}/pay", json={"pin": "5678"}, headers=bob_h)
    assert self_pay.status_code == 400

    # Alice pays the request
    pay = c.post(f"/api/app/requests/{req_id}/pay", json={"pin": "1234"}, headers=alice_h)
    assert pay.status_code == 200, pay.text
    assert pay.json()["receipt"]["amount"] == 4.0

    # Cannot pay a completed request twice
    pay_again = c.post(f"/api/app/requests/{req_id}/pay", json={"pin": "1234"}, headers=alice_h)
    assert pay_again.status_code == 400

    # Bob sees it in Completed requests
    reqs = c.get("/api/app/requests", headers=bob_h).json()
    completed = [r for r in reqs["requests"] if r["request_id"] == req_id]
    assert len(completed) == 1
    assert completed[0]["status"] == "COMPLETED"
    assert completed[0]["payer_username"] == "alice_req"

    # Expired request cannot be paid
    exp_create = c.post(
        "/api/app/requests",
        json={"amount": 2.0, "currency": "USD", "description": "Old", "expires_in_minutes": 15},
        headers=bob_h,
    )
    exp_id = exp_create.json()["request"]["request_id"]
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    with storage_service._get_connection() as conn:
        conn.execute("UPDATE payment_requests SET expires_at = ? WHERE request_id = ?", (past, exp_id))
        conn.commit()
    exp_pay = c.post(f"/api/app/requests/{exp_id}/pay", json={"pin": "1234"}, headers=alice_h)
    assert exp_pay.status_code == 400
