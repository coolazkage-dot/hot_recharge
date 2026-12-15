"""
HOT Vault Security Service
Central transaction authorization layer enforcing:
- Short-lived, single-use authorization challenges
- Cryptographic payload binding (recipient, amount, currency, tx_reference)
- Replay attack & payload tampering rejection
- Hardware-backed ECDSA biometric key verification & PIN fallback with lockout
- Suspicious activity detection & temporary vault lock
- Immutable audit logging
"""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from typing import Any, Dict, List, Optional, Tuple
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from app.services.storage_service import storage_service, to_money_decimal

CHALLENGE_TTL_SECONDS = 120
VAULT_SUSPICIOUS_THRESHOLD = 3
VAULT_LOCK_MINUTES = 10


def compute_payload_hash(
    action_type: str,
    recipient_account_id: str,
    amount: float,
    currency: str,
    description: str = "",
    request_id: Optional[str] = None,
) -> str:
    """Compute canonical SHA-256 hash binding authorization to exact transaction parameters."""
    dec_amt = to_money_decimal(amount)
    canonical = {
        "action_type": action_type.strip().upper(),
        "recipient_account_id": (recipient_account_id or "").strip().upper(),
        "amount": f"{dec_amt:.2f}",
        "currency": currency.strip().upper(),
        "description": (description or "").strip()[:140],
        "request_id": (request_id or "").strip(),
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _load_ec_public_key(public_key_pem_or_b64: str):
    """Load an EC public key from PEM or raw base64 SPKI."""
    text = public_key_pem_or_b64.strip()
    if "BEGIN PUBLIC KEY" in text:
        return serialization.load_pem_public_key(text.encode("utf-8"))
    # Raw base64 SPKI (from Android Keystore KeyFactory / WebCrypto exportKey('spki'))
    der = base64.b64decode(text)
    return serialization.load_der_public_key(der)


def _verify_ecdsa_signature(public_key_pem: str, message: bytes, signature_b64: str) -> bool:
    """Verify ECDSA SHA-256 signature (supports both DER and IEEE P1363 64-byte raw format)."""
    try:
        pub = _load_ec_public_key(public_key_pem)
        if not isinstance(pub, ec.EllipticCurvePublicKey):
            return False
        sig_bytes = base64.b64decode(signature_b64.strip())
        # If 64 bytes raw r||s (WebCrypto P-256), convert to DER
        if len(sig_bytes) == 64:
            r = int.from_bytes(sig_bytes[:32], "big")
            s = int.from_bytes(sig_bytes[32:], "big")
            der_sig = encode_dss_signature(r, s)
        else:
            der_sig = sig_bytes
        pub.verify(der_sig, message, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


class VaultService:
    @staticmethod
    def _check_vault_lock(cursor, user_id: int, now: datetime) -> Optional[str]:
        row = cursor.execute(
            "SELECT vault_locked_until, vault_suspicious_score FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return "User account not found."
        locked_until = row["vault_locked_until"]
        if locked_until:
            try:
                lock_dt = datetime.fromisoformat(locked_until)
                if lock_dt > now:
                    mins = max(1, int((lock_dt - now).total_seconds() // 60) + 1)
                    return f"HOT Vault temporarily locked due to suspicious activity. Try again in {mins} minute(s)."
            except ValueError:
                pass
        return None

    @staticmethod
    def _record_suspicious_event(cursor, user_id: int, now: datetime, reason: str) -> Optional[str]:
        row = cursor.execute("SELECT vault_suspicious_score FROM users WHERE id = ?", (user_id,)).fetchone()
        score = int(row["vault_suspicious_score"] or 0) + 1 if row else 1
        if score >= VAULT_SUSPICIOUS_THRESHOLD:
            locked_until = (now + timedelta(minutes=VAULT_LOCK_MINUTES)).isoformat()
            cursor.execute(
                "UPDATE users SET vault_suspicious_score = ?, vault_locked_until = ? WHERE id = ?",
                (score, locked_until, user_id),
            )
            return locked_until
        cursor.execute("UPDATE users SET vault_suspicious_score = ? WHERE id = ?", (score, user_id))
        return None

    @staticmethod
    def issue_challenge(
        user_id: int,
        action_type: str,
        recipient_account_id: str,
        amount: float,
        currency: str,
        description: str = "",
        request_id: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=CHALLENGE_TTL_SECONDS)
        challenge_id = f"VAULT-{uuid.uuid4().hex[:16].upper()}"
        nonce = secrets.token_hex(32)
        tx_reference = f"P2P-{uuid.uuid4().hex[:12].upper()}"
        payload_hash = compute_payload_hash(
            action_type=action_type,
            recipient_account_id=recipient_account_id,
            amount=amount,
            currency=currency,
            description=description,
            request_id=request_id,
        )

        with storage_service._get_connection() as conn:
            cursor = conn.cursor()
            lock_err = VaultService._check_vault_lock(cursor, user_id, now)
            if lock_err:
                raise ValueError(lock_err)

            cursor.execute(
                """
                INSERT INTO vault_challenges (
                    challenge_id, user_id, action_type, payload_hash, tx_reference,
                    nonce, expires_at, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    challenge_id,
                    user_id,
                    action_type.strip().upper(),
                    payload_hash,
                    tx_reference,
                    nonce,
                    expires_at.isoformat(),
                    now.isoformat(),
                ),
            )

        storage_service.log_audit(
            "VAULT_CHALLENGE_ISSUED",
            severity="INFO",
            user_id=user_id,
            details={
                "challenge_id": challenge_id,
                "action_type": action_type,
                "tx_reference": tx_reference,
                "payload_hash": payload_hash,
                "expires_in_seconds": CHALLENGE_TTL_SECONDS,
            },
            ip_address=ip_address,
        )

        return {
            "challenge_id": challenge_id,
            "nonce": nonce,
            "payload_hash": payload_hash,
            "tx_reference": tx_reference,
            "expires_at": expires_at.isoformat(),
            "expires_in_seconds": CHALLENGE_TTL_SECONDS,
        }

    @staticmethod
    def verify_and_consume_challenge(
        user_id: int,
        challenge_id: str,
        action_type: str,
        recipient_account_id: str,
        amount: float,
        currency: str,
        description: str = "",
        request_id: Optional[str] = None,
        provided_payload_hash: Optional[str] = None,
        auth_method: str = "PIN",
        pin: Optional[str] = None,
        key_id: Optional[str] = None,
        biometric_signature: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Atomically verify challenge ownership, expiry, single-use status, payload binding,
        and cryptographic biometric signature or PIN.
        Returns (ok, tx_reference, error_message).
        """
        now = datetime.now(timezone.utc)
        expected_hash = compute_payload_hash(
            action_type=action_type,
            recipient_account_id=recipient_account_id,
            amount=amount,
            currency=currency,
            description=description,
            request_id=request_id,
        )

        with storage_service._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                lock_err = VaultService._check_vault_lock(cursor, user_id, now)
                if lock_err:
                    cursor.execute("COMMIT")
                    return False, None, lock_err

                row = cursor.execute(
                    "SELECT * FROM vault_challenges WHERE challenge_id = ?",
                    (challenge_id,),
                ).fetchone()
                if not row or row["user_id"] != user_id:
                    locked_until = VaultService._record_suspicious_event(cursor, user_id, now, "INVALID_CHALLENGE_ID")
                    cursor.execute("COMMIT")
                    if locked_until:
                        storage_service.log_audit("VAULT_ACCOUNT_LOCKED", severity="CRITICAL", user_id=user_id, details={"reason": "INVALID_CHALLENGE_ID", "locked_until": locked_until}, ip_address=ip_address)
                    storage_service.log_audit(
                        "VAULT_CHALLENGE_REJECTED",
                        severity="WARNING",
                        user_id=user_id,
                        details={"challenge_id": challenge_id, "reason": "Challenge not found or wrong owner"},
                        ip_address=ip_address,
                    )
                    return False, None, "Invalid HOT Vault authorization challenge."

                if row["used_at"] is not None or row["status"] != "PENDING":
                    locked_until = VaultService._record_suspicious_event(cursor, user_id, now, "REPLAY_ATTEMPT")
                    cursor.execute("COMMIT")
                    if locked_until:
                        storage_service.log_audit("VAULT_ACCOUNT_LOCKED", severity="CRITICAL", user_id=user_id, details={"reason": "REPLAY_ATTEMPT", "locked_until": locked_until}, ip_address=ip_address)
                    storage_service.log_audit(
                        "VAULT_REPLAY_REJECTED",
                        severity="CRITICAL",
                        user_id=user_id,
                        details={"challenge_id": challenge_id, "status": row["status"]},
                        ip_address=ip_address,
                    )
                    return False, None, "HOT Vault challenge has already been used or invalidated (replay rejected)."

                if datetime.fromisoformat(row["expires_at"]) <= now:
                    cursor.execute(
                        "UPDATE vault_challenges SET status = 'EXPIRED' WHERE challenge_id = ?",
                        (challenge_id,),
                    )
                    cursor.execute("COMMIT")
                    storage_service.log_audit(
                        "VAULT_CHALLENGE_EXPIRED",
                        severity="INFO",
                        user_id=user_id,
                        details={"challenge_id": challenge_id},
                        ip_address=ip_address,
                    )
                    return False, None, "HOT Vault authorization challenge expired. Please authorize again."

                if (
                    row["action_type"] != action_type.strip().upper()
                    or row["payload_hash"] != expected_hash
                    or (provided_payload_hash and provided_payload_hash != expected_hash)
                ):
                    cursor.execute(
                        "UPDATE vault_challenges SET status = 'REJECTED' WHERE challenge_id = ?",
                        (challenge_id,),
                    )
                    locked_until = VaultService._record_suspicious_event(cursor, user_id, now, "PAYLOAD_TAMPERING")
                    cursor.execute("COMMIT")
                    if locked_until:
                        storage_service.log_audit("VAULT_ACCOUNT_LOCKED", severity="CRITICAL", user_id=user_id, details={"reason": "PAYLOAD_TAMPERING", "locked_until": locked_until}, ip_address=ip_address)
                    storage_service.log_audit(
                        "VAULT_TAMPER_DETECTED",
                        severity="CRITICAL",
                        user_id=user_id,
                        details={
                            "challenge_id": challenge_id,
                            "expected_hash": expected_hash,
                            "stored_hash": row["payload_hash"],
                        },
                        ip_address=ip_address,
                    )
                    return False, None, "Transaction details do not match HOT Vault authorization. Transfer blocked."

                # Verify owner proof before consuming challenge
                method = (auth_method or "PIN").strip().upper()
                if method == "BIOMETRIC_KEY":
                    if not key_id or not biometric_signature:
                        cursor.execute("COMMIT")
                        return False, None, "Biometric cryptographic signature is required."
                    key_row = cursor.execute(
                        "SELECT * FROM vault_biometric_keys WHERE key_id = ? AND user_id = ? AND revoked = 0",
                        (key_id, user_id),
                    ).fetchone()
                    if not key_row:
                        locked_until = VaultService._record_suspicious_event(cursor, user_id, now, "UNKNOWN_BIOMETRIC_KEY")
                        cursor.execute("COMMIT")
                        if locked_until:
                            storage_service.log_audit("VAULT_ACCOUNT_LOCKED", severity="CRITICAL", user_id=user_id, details={"reason": "UNKNOWN_BIOMETRIC_KEY", "locked_until": locked_until}, ip_address=ip_address)
                        return False, None, "Device biometric key is not enrolled or has been revoked."
                    signed_msg = f"{challenge_id}:{row['nonce']}:{expected_hash}".encode("utf-8")
                    if not _verify_ecdsa_signature(key_row["public_key_pem"], signed_msg, biometric_signature):
                        locked_until = VaultService._record_suspicious_event(cursor, user_id, now, "INVALID_BIOMETRIC_SIGNATURE")
                        cursor.execute("COMMIT")
                        if locked_until:
                            storage_service.log_audit("VAULT_ACCOUNT_LOCKED", severity="CRITICAL", user_id=user_id, details={"reason": "INVALID_BIOMETRIC_SIGNATURE", "locked_until": locked_until}, ip_address=ip_address)
                        storage_service.log_audit(
                            "VAULT_BIOMETRIC_SIG_INVALID",
                            severity="CRITICAL",
                            user_id=user_id,
                            details={"challenge_id": challenge_id, "key_id": key_id},
                            ip_address=ip_address,
                        )
                        return False, None, "Biometric cryptographic verification failed."
                    cursor.execute(
                        "UPDATE vault_biometric_keys SET last_used_at = ? WHERE key_id = ?",
                        (now.isoformat(), key_id),
                    )
                else:
                    # PIN verification (outside this cursor transaction to avoid nested lock)
                    cursor.execute("COMMIT")
                    if not pin:
                        return False, None, "HOT Vault transaction PIN is required."
                    pin_ok, pin_err = storage_service.verify_user_pin_with_lockout(user_id, pin)
                    if not pin_ok:
                        storage_service.log_audit(
                            "VAULT_PIN_FAILED",
                            severity="WARNING",
                            user_id=user_id,
                            details={"challenge_id": challenge_id, "reason": pin_err},
                            ip_address=ip_address,
                        )
                        return False, None, pin_err or "Incorrect HOT transaction PIN."

                    # Re-acquire atomic lock to consume challenge
                    with storage_service._get_connection() as conn2:
                        c2 = conn2.cursor()
                        c2.execute("BEGIN IMMEDIATE")
                        c2.execute(
                            """
                            UPDATE vault_challenges
                            SET used_at = ?, status = 'CONSUMED'
                            WHERE challenge_id = ? AND used_at IS NULL AND status = 'PENDING'
                            """,
                            (now.isoformat(), challenge_id),
                        )
                        if c2.rowcount != 1:
                            c2.execute("ROLLBACK")
                            return False, None, "HOT Vault challenge was already consumed."
                        c2.execute("UPDATE users SET vault_suspicious_score = 0 WHERE id = ?", (user_id,))
                        c2.execute("COMMIT")

                    storage_service.log_audit(
                        "VAULT_CHALLENGE_CONSUMED",
                        severity="INFO",
                        user_id=user_id,
                        details={
                            "challenge_id": challenge_id,
                            "auth_method": "PIN",
                            "tx_reference": row["tx_reference"],
                        },
                        ip_address=ip_address,
                    )
                    return True, row["tx_reference"], None

                # Consume challenge atomically for BIOMETRIC_KEY
                cursor.execute(
                    """
                    UPDATE vault_challenges
                    SET used_at = ?, status = 'CONSUMED'
                    WHERE challenge_id = ? AND used_at IS NULL AND status = 'PENDING'
                    """,
                    (now.isoformat(), challenge_id),
                )
                if cursor.rowcount != 1:
                    cursor.execute("ROLLBACK")
                    return False, None, "HOT Vault challenge was already consumed."
                cursor.execute("UPDATE users SET vault_suspicious_score = 0 WHERE id = ?", (user_id,))
                cursor.execute("COMMIT")

                storage_service.log_audit(
                    "VAULT_CHALLENGE_CONSUMED",
                    severity="INFO",
                    user_id=user_id,
                    details={
                        "challenge_id": challenge_id,
                        "auth_method": "BIOMETRIC_KEY",
                        "key_id": key_id,
                        "tx_reference": row["tx_reference"],
                    },
                    ip_address=ip_address,
                )
                return True, row["tx_reference"], None
            except Exception:
                try:
                    cursor.execute("ROLLBACK")
                except Exception:
                    pass
                raise

    @staticmethod
    def enroll_biometric_key(
        user_id: int,
        device_id: str,
        device_label: str,
        key_type: str,
        public_key_pem: str,
        pin: str,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        pin_ok, pin_err = storage_service.verify_user_pin_with_lockout(user_id, pin)
        if not pin_ok:
            return False, None, pin_err or "Incorrect PIN."
        try:
            pub = _load_ec_public_key(public_key_pem)
            if not isinstance(pub, ec.EllipticCurvePublicKey):
                return False, None, "Only ECDSA P-256 public keys are supported."
        except Exception:
            return False, None, "Invalid public key format."

        key_id = f"KEY-{uuid.uuid4().hex[:16].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with storage_service._get_connection() as conn:
            cursor = conn.cursor()
            # Revoke any older key for the same device_id
            cursor.execute(
                "UPDATE vault_biometric_keys SET revoked = 1 WHERE user_id = ? AND device_id = ?",
                (user_id, device_id),
            )
            cursor.execute(
                """
                INSERT INTO vault_biometric_keys (
                    key_id, user_id, device_id, device_label, key_type, public_key_pem, created_at, revoked
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (key_id, user_id, device_id, device_label or "Mobile Device", key_type, public_key_pem.strip(), now_iso),
            )
            conn.commit()

        storage_service.log_audit(
            "VAULT_BIOMETRIC_KEY_ENROLLED",
            severity="INFO",
            user_id=user_id,
            details={"key_id": key_id, "device_id": device_id, "key_type": key_type},
            ip_address=ip_address,
        )
        return True, {"key_id": key_id, "device_id": device_id, "device_label": device_label, "key_type": key_type, "created_at": now_iso}, None

    @staticmethod
    def list_biometric_keys(user_id: int) -> List[Dict[str, Any]]:
        with storage_service._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT key_id, device_id, device_label, key_type, created_at, last_used_at
                FROM vault_biometric_keys
                WHERE user_id = ? AND revoked = 0
                ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def revoke_biometric_key(user_id: int, key_id: str, ip_address: Optional[str] = None) -> bool:
        with storage_service._get_connection() as conn:
            cur = conn.execute(
                "UPDATE vault_biometric_keys SET revoked = 1 WHERE key_id = ? AND user_id = ?",
                (key_id, user_id),
            )
            conn.commit()
            if cur.rowcount > 0:
                storage_service.log_audit(
                    "VAULT_BIOMETRIC_KEY_REVOKED",
                    severity="INFO",
                    user_id=user_id,
                    details={"key_id": key_id},
                    ip_address=ip_address,
                )
                return True
            return False

    @staticmethod
    def update_app_lock_settings(user_id: int, enabled: bool, timeout_seconds: int, ip_address: Optional[str] = None) -> Dict[str, Any]:
        with storage_service._get_connection() as conn:
            conn.execute(
                "UPDATE users SET app_lock_enabled = ?, app_lock_timeout_seconds = ? WHERE id = ?",
                (1 if enabled else 0, int(timeout_seconds), user_id),
            )
            conn.commit()
        storage_service.log_audit(
            "APP_LOCK_SETTINGS_UPDATED",
            severity="INFO",
            user_id=user_id,
            details={"app_lock_enabled": bool(enabled), "timeout_seconds": int(timeout_seconds)},
            ip_address=ip_address,
        )
        return {"app_lock_enabled": bool(enabled), "app_lock_timeout_seconds": int(timeout_seconds)}

    @staticmethod
    def get_vault_status(user_id: int) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        with storage_service._get_connection() as conn:
            row = conn.execute(
                """
                SELECT biometric_enabled, app_lock_enabled, app_lock_timeout_seconds,
                       vault_locked_until, vault_suspicious_score
                FROM users WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
            keys = VaultService.list_biometric_keys(user_id)
            locked = False
            locked_until = row["vault_locked_until"] if row else None
            if locked_until:
                try:
                    if datetime.fromisoformat(locked_until) > now:
                        locked = True
                except ValueError:
                    pass
            return {
                "has_pin": storage_service.get_user_pin_hash(user_id) is not None,
                "biometric_enabled": bool(row["biometric_enabled"]) if row else True,
                "app_lock_enabled": bool(row["app_lock_enabled"]) if row else False,
                "app_lock_timeout_seconds": int(row["app_lock_timeout_seconds"] or 60) if row else 60,
                "enrolled_keys_count": len(keys),
                "enrolled_keys": keys,
                "vault_locked": locked,
                "vault_locked_until": locked_until if locked else None,
            }


vault_service = VaultService()
