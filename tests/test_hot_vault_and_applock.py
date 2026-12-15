"""
Automated Security & Integration Tests for HOT Vault & Biometric App Lock
"""

import base64
from datetime import datetime, timedelta, timezone
import tempfile
import uuid

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import pytest

from app.services.rate_limiter import rate_limiter
from app.services.storage_service import storage_service
from run_app import app


@pytest.fixture()
def vault_client():
    prev_db = storage_service.db_path
    rate_limiter.reset()
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = f"{tmpdir}/test_vault.db"
        storage_service.reconfigure(db_path)
        try:
            with TestClient(app) as client:
                yield client
        finally:
            storage_service.reconfigure(prev_db)


def _register_user_with_pin(client: TestClient, username: str, email: str, phone: str, pin: str = "1234"):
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


def test_hot_vault_challenge_pin_flow_and_replay_rejection(vault_client):
    c = vault_client
    alice_h, _ = _register_user_with_pin(c, "vault_alice", "va@example.com", "0771001100", "1234")
    bob_h, bob = _register_user_with_pin(c, "vault_bob", "vb@example.com", "0772002200", "5678")

    # 1. Issue HOT Vault challenge
    chal_res = c.post(
        "/api/app/vault/challenge",
        json={
            "action_type": "P2P_SEND",
            "recipient_query": bob["hot_account_id"],
            "amount": 5.0,
            "currency": "USD",
            "description": "Vault test",
        },
        headers=alice_h,
    )
    assert chal_res.status_code == 200, chal_res.text
    chal = chal_res.json()
    assert chal["challenge_id"].startswith("VAULT-")
    assert chal["tx_reference"].startswith("P2P-")

    # 2. Authorize & send
    send_res = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 5.0,
            "currency": "USD",
            "description": "Vault test",
            "vault_challenge_id": chal["challenge_id"],
            "payload_hash": chal["payload_hash"],
            "auth_method": "PIN",
            "pin": "1234",
            "idempotency_key": str(uuid.uuid4()),
        },
        headers=alice_h,
    )
    assert send_res.status_code == 200, send_res.text
    assert send_res.json()["receipt"]["reference"] == chal["tx_reference"]

    # 3. Replay attack with same challenge_id & different idempotency key MUST be rejected
    replay_res = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 5.0,
            "currency": "USD",
            "description": "Vault test",
            "vault_challenge_id": chal["challenge_id"],
            "payload_hash": chal["payload_hash"],
            "auth_method": "PIN",
            "pin": "1234",
            "idempotency_key": str(uuid.uuid4()),
        },
        headers=alice_h,
    )
    assert replay_res.status_code == 403
    assert "replay" in replay_res.json()["detail"].lower() or "used" in replay_res.json()["detail"].lower()


def test_hot_vault_tamper_detection_and_lockout(vault_client):
    c = vault_client
    alice_h, _ = _register_user_with_pin(c, "tamper_alice", "ta@example.com", "0773001100", "1234")
    _, bob = _register_user_with_pin(c, "tamper_bob", "tb@example.com", "0773002200", "5678")

    # Tamper 3 times -> triggers temporary vault lock
    for _ in range(3):
        chal = c.post(
            "/api/app/vault/challenge",
            json={
                "action_type": "P2P_SEND",
                "recipient_query": bob["hot_account_id"],
                "amount": 2.0,
                "currency": "USD",
                "description": "Original",
            },
            headers=alice_h,
        ).json()

        tampered = c.post(
            "/api/app/transfers/send",
            json={
                "recipient_query": bob["hot_account_id"],
                "amount": 10.0,  # tampered amount!
                "currency": "USD",
                "description": "Original",
                "vault_challenge_id": chal["challenge_id"],
                "payload_hash": chal["payload_hash"],
                "auth_method": "PIN",
                "pin": "1234",
            },
            headers=alice_h,
        )
        assert tampered.status_code == 403
        assert "do not match" in tampered.json()["detail"].lower()

    # Subsequent challenge issuance is locked (423)
    locked_res = c.post(
        "/api/app/vault/challenge",
        json={
            "action_type": "P2P_SEND",
            "recipient_query": bob["hot_account_id"],
            "amount": 1.0,
            "currency": "USD",
        },
        headers=alice_h,
    )
    assert locked_res.status_code == 423


def test_hot_vault_expired_challenge_rejected(vault_client):
    c = vault_client
    alice_h, _ = _register_user_with_pin(c, "exp_alice", "ea@example.com", "0774001100", "1234")
    _, bob = _register_user_with_pin(c, "exp_bob", "eb@example.com", "0774002200", "5678")

    chal = c.post(
        "/api/app/vault/challenge",
        json={
            "action_type": "P2P_SEND",
            "recipient_query": bob["hot_account_id"],
            "amount": 3.0,
            "currency": "USD",
        },
        headers=alice_h,
    ).json()

    # Force expiry in DB
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    with storage_service._get_connection() as conn:
        conn.execute("UPDATE vault_challenges SET expires_at = ? WHERE challenge_id = ?", (past, chal["challenge_id"]))
        conn.commit()

    res = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 3.0,
            "currency": "USD",
            "vault_challenge_id": chal["challenge_id"],
            "payload_hash": chal["payload_hash"],
            "auth_method": "PIN",
            "pin": "1234",
        },
        headers=alice_h,
    )
    assert res.status_code == 403
    assert "expired" in res.json()["detail"].lower()


def test_hot_vault_biometric_ecdsa_key_enrollment_and_signing(vault_client):
    c = vault_client
    alice_h, _ = _register_user_with_pin(c, "bio_alice", "ba@example.com", "0775001100", "1234")
    _, bob = _register_user_with_pin(c, "bio_bob", "bb@example.com", "0775002200", "5678")

    # Simulate Android Keystore ECDSA P-256 keypair
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_der = priv.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pub_b64 = base64.b64encode(pub_der).decode("utf-8")

    enroll = c.post(
        "/api/app/vault/biometric/enroll",
        json={
            "device_id": "android-pixel-test-1",
            "device_label": "Pixel Test",
            "key_type": "ANDROID_KEYSTORE_ECDSA",
            "public_key_pem": pub_b64,
            "pin": "1234",
        },
        headers=alice_h,
    )
    assert enroll.status_code == 200, enroll.text
    key_id = enroll.json()["key"]["key_id"]

    # Issue challenge & sign with private key
    chal = c.post(
        "/api/app/vault/challenge",
        json={
            "action_type": "P2P_SEND",
            "recipient_query": bob["hot_account_id"],
            "amount": 4.0,
            "currency": "USD",
            "description": "Bio signed",
        },
        headers=alice_h,
    ).json()

    msg = f"{chal['challenge_id']}:{chal['nonce']}:{chal['payload_hash']}".encode("utf-8")
    sig_b64 = base64.b64encode(priv.sign(msg, ec.ECDSA(hashes.SHA256()))).decode("utf-8")

    send_res = c.post(
        "/api/app/transfers/send",
        json={
            "recipient_query": bob["hot_account_id"],
            "amount": 4.0,
            "currency": "USD",
            "description": "Bio signed",
            "vault_challenge_id": chal["challenge_id"],
            "payload_hash": chal["payload_hash"],
            "auth_method": "BIOMETRIC_KEY",
            "key_id": key_id,
            "biometric_signature": sig_b64,
        },
        headers=alice_h,
    )
    assert send_res.status_code == 200, send_res.text
    assert send_res.json()["receipt"]["reference"] == chal["tx_reference"]


def test_app_lock_settings_persistence(vault_client):
    c = vault_client
    alice_h, _ = _register_user_with_pin(c, "lock_alice", "la@example.com", "0776001100", "1234")

    upd = c.post(
        "/api/app/vault/app-lock/settings",
        json={"app_lock_enabled": True, "app_lock_timeout_seconds": 300},
        headers=alice_h,
    )
    assert upd.status_code == 200
    assert upd.json()["app_lock_enabled"] is True
    assert upd.json()["app_lock_timeout_seconds"] == 300

    me = c.get("/api/auth/me", headers=alice_h).json()
    assert me["app_lock_enabled"] is True
    assert me["app_lock_timeout_seconds"] == 300
