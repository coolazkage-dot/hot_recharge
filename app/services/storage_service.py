"""
Storage Service
Hardened SQLite database engine with non-destructive migrations, foreign key enforcement,
atomic Decimal-validated financial transactions, bcrypt PIN protection, and audit logging.
"""

import contextlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
import uuid

import bcrypt

from app.config import config
from app.models.offline_queue import EncryptedQueueItem
from app.models.stock import StockBalance
from app.models.transaction import TransactionCategory, TransactionRecord, TransactionStatus
from app.services.crypto_service import crypto_service

PIN_MAX_FAILED_ATTEMPTS = 5
PIN_LOCKOUT_MINUTES = 5

DAILY_P2P_LIMITS = {
    "USD": Decimal("2000.00"),
    "ZWG": Decimal("50000.00"),
}


def normalize_zw_phone(phone: Optional[str]) -> Optional[str]:
    """Normalizes Zimbabwe mobile numbers (+2637... or 07...) to canonical 07XXXXXXXX format."""
    if not phone:
        return None
    cleaned = "".join(ch for ch in str(phone).strip() if ch.isdigit() or ch == "+")
    if cleaned.startswith("+263") and len(cleaned) == 13:
        return "0" + cleaned[4:]
    if cleaned.startswith("263") and len(cleaned) == 12:
        return "0" + cleaned[3:]
    if cleaned.startswith("07") and len(cleaned) == 10:
        return cleaned
    return cleaned or None


def to_money_decimal(amount: Any, allow_zero: bool = False) -> Decimal:
    """Parse monetary input into exact 2-decimal-place Decimal, rejecting invalid values."""
    try:
        dec = Decimal(str(amount))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Invalid monetary amount.") from exc

    if not dec.is_finite():
        raise ValueError("Monetary amount must be finite.")

    quantized = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if allow_zero:
        if quantized < Decimal("0.00"):
            raise ValueError("Monetary amount cannot be negative.")
    else:
        if quantized <= Decimal("0.00"):
            raise ValueError("Monetary amount must be greater than zero.")

    max_amt = Decimal(str(config.MAX_SINGLE_TX_AMOUNT)).quantize(Decimal("0.01"))
    if quantized > max_amt:
        raise ValueError(f"Monetary amount exceeds maximum single limit of {max_amt}.")

    return quantized


def hash_secret_bcrypt(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_secret_hash(plain: str, stored_hash: str) -> Tuple[bool, bool]:
    """
    Verifies a password or PIN against bcrypt (preferred) or legacy unsalted SHA-256.
    Returns (is_valid, needs_rehash).
    """
    if not stored_hash:
        return False, False
    if stored_hash.startswith("$2"):
        try:
            return bcrypt.checkpw(plain.encode("utf-8"), stored_hash.encode("utf-8")), False
        except ValueError:
            return False, False
    # Legacy SHA-256 hex digest compatibility
    legacy_digest = hashlib.sha256(plain.encode("utf-8")).hexdigest()
    if hmac.compare_digest(legacy_digest, stored_hash):
        return True, True
    return False, False


class StorageService:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or config.DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def reconfigure(self, db_path: str) -> None:
        """Rebinds storage to a different SQLite path (primarily for isolated testing)."""
        self.db_path = db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextlib.contextmanager
    def _get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        try:
            yield conn
        finally:
            conn.close()

    def _ensure_column(self, cursor: sqlite3.Cursor, table: str, column: str, definition: str) -> None:
        cursor.execute(f"PRAGMA table_info({table})")
        existing = {row["name"] for row in cursor.fetchall()}
        if column not in existing:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN")

            # Migration metadata table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """)

            # Stock balances table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS stock_balances (
                id INTEGER PRIMARY KEY,
                usd_balance REAL NOT NULL,
                zwg_balance REAL NOT NULL,
                commission_usd REAL DEFAULT 0,
                commission_zwg REAL DEFAULT 0,
                updated_at TEXT
            )
            """)

            # Users table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                pin_hash TEXT,
                role TEXT DEFAULT 'USER',
                biometric_enabled INTEGER DEFAULT 1,
                pin_failed_attempts INTEGER DEFAULT 0,
                pin_locked_until TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """)

            # Transactions table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                idempotency_key TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                target_identifier TEXT NOT NULL,
                recipient_name TEXT,
                network TEXT,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                status TEXT NOT NULL,
                token_or_pin TEXT,
                external_reference TEXT,
                error_message TEXT,
                payment_source TEXT DEFAULT 'WALLET',
                is_offline INTEGER DEFAULT 0,
                is_simulated INTEGER DEFAULT 1,
                retry_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
            """)

            # Encrypted Offline Queue table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS offline_queue (
                queue_id TEXT PRIMARY KEY,
                user_id INTEGER,
                transaction_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                action_type TEXT NOT NULL,
                encrypted_payload TEXT NOT NULL,
                iv TEXT NOT NULL,
                tag TEXT NOT NULL,
                attempts INTEGER DEFAULT 0,
                max_attempts INTEGER DEFAULT 5,
                created_at TEXT NOT NULL,
                last_attempt_at TEXT,
                last_error TEXT,
                is_processed INTEGER DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # Legacy global saved_meters (preserved for CLI / backward compat)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS saved_meters (
                meter_number TEXT PRIMARY KEY,
                nickname TEXT NOT NULL,
                customer_name TEXT,
                last_purchased TEXT
            )
            """)

            # Per-user saved ZESA meters
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_saved_meters (
                user_id INTEGER NOT NULL,
                meter_number TEXT NOT NULL,
                nickname TEXT NOT NULL,
                customer_name TEXT,
                last_purchased TEXT,
                PRIMARY KEY (user_id, meter_number),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # User Wallets table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_wallets (
                user_id INTEGER PRIMARY KEY,
                usd_balance REAL DEFAULT 15.00,
                zwg_balance REAL DEFAULT 150.00,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # Virtual Cards table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS virtual_cards (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                card_holder TEXT NOT NULL,
                card_number TEXT NOT NULL,
                card_type TEXT DEFAULT 'VISA',
                expiry_month INTEGER NOT NULL,
                expiry_year INTEGER NOT NULL,
                cvv TEXT NOT NULL,
                encrypted_pan TEXT,
                encrypted_cvv TEXT,
                pin_hash TEXT NOT NULL,
                pin_failed_attempts INTEGER DEFAULT 0,
                pin_locked_until TEXT,
                balance REAL DEFAULT 25.00,
                currency TEXT DEFAULT 'USD',
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # Recharge Vouchers table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS recharge_vouchers (
                code TEXT PRIMARY KEY,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                is_redeemed INTEGER DEFAULT 0,
                redeemed_by INTEGER,
                redeemed_at TEXT,
                created_at TEXT NOT NULL
            )
            """)

            # Server-side Session Tracking (supports true logout revocation)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                jti TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked INTEGER DEFAULT 0,
                user_agent TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # Security & Financial Audit Log
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                details TEXT,
                ip_address TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
            """)

            # P2P Payment Requests (Receive Money)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS payment_requests (
                request_id TEXT PRIMARY KEY,
                requester_user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'PENDING',
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                payer_user_id INTEGER,
                transaction_id TEXT,
                FOREIGN KEY (requester_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (payer_user_id) REFERENCES users(id) ON DELETE SET NULL
            )
            """)

            # User Notifications (Incoming payment alerts, etc.)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'PAYMENT_RECEIVED',
                reference_id TEXT,
                metadata_json TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # Non-destructive column migrations for pre-existing DBs
            self._ensure_column(cursor, "users", "pin_hash", "TEXT")
            self._ensure_column(cursor, "users", "role", "TEXT DEFAULT 'USER'")
            self._ensure_column(cursor, "users", "biometric_enabled", "INTEGER DEFAULT 1")
            self._ensure_column(cursor, "users", "pin_failed_attempts", "INTEGER DEFAULT 0")
            self._ensure_column(cursor, "users", "pin_locked_until", "TEXT")
            self._ensure_column(cursor, "users", "is_active", "INTEGER DEFAULT 1")
            self._ensure_column(cursor, "users", "phone_number", "TEXT")
            self._ensure_column(cursor, "users", "hot_account_id", "TEXT")
            self._ensure_column(cursor, "users", "app_lock_enabled", "INTEGER DEFAULT 0")
            self._ensure_column(cursor, "users", "app_lock_timeout_seconds", "INTEGER DEFAULT 60")
            self._ensure_column(cursor, "users", "vault_locked_until", "TEXT")
            self._ensure_column(cursor, "users", "vault_suspicious_score", "INTEGER DEFAULT 0")

            # HOT Vault short-lived single-use authorization challenges
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS vault_challenges (
                challenge_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                action_type TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                tx_reference TEXT NOT NULL,
                nonce TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # HOT Vault device-bound biometric public keys (never stores biometric templates)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS vault_biometric_keys (
                key_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                device_id TEXT NOT NULL,
                device_label TEXT,
                key_type TEXT NOT NULL,
                public_key_pem TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_used_at TEXT,
                revoked INTEGER DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """)

            # Backfill deterministic HOT Account ID for any pre-existing users
            cursor.execute(
                """
                UPDATE users
                SET hot_account_id = 'HOT-' || printf('%06d', 100000 + id)
                WHERE hot_account_id IS NULL OR TRIM(hot_account_id) = ''
                """
            )

            self._ensure_column(cursor, "transactions", "user_id", "INTEGER")
            self._ensure_column(cursor, "transactions", "payment_source", "TEXT DEFAULT 'WALLET'")
            self._ensure_column(cursor, "transactions", "is_simulated", "INTEGER DEFAULT 1")

            self._ensure_column(cursor, "offline_queue", "user_id", "INTEGER")

            self._ensure_column(cursor, "virtual_cards", "encrypted_pan", "TEXT")
            self._ensure_column(cursor, "virtual_cards", "encrypted_cvv", "TEXT")
            self._ensure_column(cursor, "virtual_cards", "pin_failed_attempts", "INTEGER DEFAULT 0")
            self._ensure_column(cursor, "virtual_cards", "pin_locked_until", "TEXT")

            # Indexes for query efficiency
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_transactions_user_created ON transactions(user_id, created_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_transactions_idempotency ON transactions(idempotency_key)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_virtual_cards_user ON virtual_cards(user_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_offline_queue_pending ON offline_queue(is_processed, user_id, created_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_user_created ON audit_logs(user_id, created_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_hot_account_id ON users(hot_account_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_vault_challenges_user ON vault_challenges(user_id, expires_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_vault_biometric_keys_user ON vault_biometric_keys(user_id, revoked)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_phone ON users(phone_number)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_requests_requester ON payment_requests(requester_user_id, created_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read, created_at DESC)")

            # Record baseline migration marker
            cursor.execute(
                """
                INSERT OR IGNORE INTO schema_migrations (version, name, applied_at)
                VALUES (1, 'hardened_schema_and_ownership_v1', datetime('now'))
                """
            )
            cursor.execute(
                """
                INSERT OR IGNORE INTO schema_migrations (version, name, applied_at)
                VALUES (2, 'p2p_transfers_and_requests_v2', datetime('now'))
                """
            )

            # Pre-seed sample vouchers if empty
            cursor.execute("SELECT COUNT(*) FROM recharge_vouchers")
            if cursor.fetchone()[0] == 0:
                cursor.execute("""
                INSERT INTO recharge_vouchers (code, amount, currency, is_redeemed, created_at)
                VALUES
                    ('HOT-AIR-5USD', 5.00, 'USD', 0, datetime('now')),
                    ('HOT-ZWG-50', 50.00, 'ZWG', 0, datetime('now')),
                    ('HOT-BONUS-2026', 10.00, 'USD', 0, datetime('now'))
                """)

            # Insert initial stock if empty
            cursor.execute("SELECT COUNT(*) FROM stock_balances")
            if cursor.fetchone()[0] == 0:
                cursor.execute("""
                INSERT INTO stock_balances (id, usd_balance, zwg_balance, updated_at)
                VALUES (1, 5.00, 50.00, datetime('now'))
                """)

            conn.commit()

    # --- Audit Logging ---
    def log_audit(
        self,
        event_type: str,
        severity: str = "INFO",
        user_id: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        serialized = json.dumps(details or {}, separators=(",", ":"))
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (user_id, event_type, severity, details, ip_address, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, event_type, severity, serialized, ip_address, datetime.now(timezone.utc).isoformat()),
            )

    def get_audit_logs(self, user_id: int, limit: int = 25) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT id, event_type, severity, details, created_at FROM audit_logs WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                try:
                    d["details"] = json.loads(d["details"]) if d["details"] else {}
                except json.JSONDecodeError:
                    d["details"] = {}
                result.append(d)
            return result

    # --- Stock Balance Methods ---
    def get_stock_balance(self) -> StockBalance:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT usd_balance, zwg_balance, commission_usd, commission_zwg, updated_at FROM stock_balances WHERE id = 1"
            ).fetchone()
            if row:
                return StockBalance(
                    usd_balance=row["usd_balance"],
                    zwg_balance=row["zwg_balance"],
                    commission_earned_usd=row["commission_usd"],
                    commission_earned_zwg=row["commission_zwg"],
                    last_updated=row["updated_at"] or "",
                )
            return StockBalance()

    def update_stock_balance(self, balance: StockBalance) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE stock_balances
                SET usd_balance = ?, zwg_balance = ?, commission_usd = ?, commission_zwg = ?, updated_at = datetime('now')
                WHERE id = 1
                """,
                (balance.usd_balance, balance.zwg_balance, balance.commission_earned_usd, balance.commission_earned_zwg),
            )

    # --- Transaction Methods ---
    def save_transaction(self, tx: TransactionRecord) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO transactions (
                    id, user_id, idempotency_key, category, target_identifier, recipient_name, network,
                    amount, currency, status, token_or_pin, external_reference, error_message,
                    payment_source, is_offline, is_simulated, retry_count, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    token_or_pin = excluded.token_or_pin,
                    external_reference = excluded.external_reference,
                    error_message = excluded.error_message,
                    is_offline = excluded.is_offline,
                    retry_count = excluded.retry_count,
                    completed_at = excluded.completed_at
                """,
                (
                    tx.id,
                    tx.user_id,
                    tx.idempotency_key,
                    tx.category.value,
                    tx.target_identifier,
                    tx.recipient_name,
                    tx.network,
                    float(to_money_decimal(tx.amount)),
                    tx.currency.upper(),
                    tx.status.value,
                    tx.token_or_pin,
                    tx.external_reference,
                    tx.error_message,
                    tx.payment_source,
                    1 if tx.is_offline else 0,
                    1 if tx.is_simulated else 0,
                    tx.retry_count,
                    tx.created_at,
                    tx.completed_at,
                ),
            )

    @staticmethod
    def _row_to_tx(r: sqlite3.Row) -> TransactionRecord:
        keys = r.keys()
        return TransactionRecord(
            id=r["id"],
            user_id=r["user_id"] if "user_id" in keys else None,
            idempotency_key=r["idempotency_key"],
            category=TransactionCategory(r["category"]),
            target_identifier=r["target_identifier"],
            recipient_name=r["recipient_name"],
            network=r["network"],
            amount=r["amount"],
            currency=r["currency"],
            status=TransactionStatus(r["status"]),
            token_or_pin=r["token_or_pin"],
            external_reference=r["external_reference"],
            error_message=r["error_message"],
            payment_source=r["payment_source"] if "payment_source" in keys and r["payment_source"] else "WALLET",
            is_offline=bool(r["is_offline"]),
            is_simulated=bool(r["is_simulated"]) if "is_simulated" in keys else True,
            retry_count=r["retry_count"],
            created_at=r["created_at"],
            completed_at=r["completed_at"],
        )

    def get_transactions(self, limit: int = 50, user_id: Optional[int] = None) -> List[TransactionRecord]:
        with self._get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM transactions ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_tx(r) for r in rows]

    def get_transactions_by_status(self, status: "TransactionStatus", limit: int = 200) -> List[TransactionRecord]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE status = ? ORDER BY created_at ASC LIMIT ?",
                (status.value, limit),
            ).fetchall()
            return [self._row_to_tx(r) for r in rows]

    def transition_transaction_status(
        self,
        tx_id: str,
        from_status: "TransactionStatus",
        to_status: "TransactionStatus",
        error_message: Optional[str] = None,
        external_reference: Optional[str] = None,
        token_or_pin: Optional[str] = None,
    ) -> bool:
        """Atomic compare-and-set. Returns True only for the caller that performed the change,
        so refunds/credits tied to a transition can never run twice."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                UPDATE transactions
                SET status = ?, error_message = COALESCE(?, error_message),
                    external_reference = COALESCE(?, external_reference),
                    token_or_pin = COALESCE(?, token_or_pin),
                    completed_at = datetime('now')
                WHERE id = ? AND status = ?
                """,
                (to_status.value, error_message, external_reference, token_or_pin, tx_id, from_status.value),
            )
            return cur.rowcount == 1

    def get_transaction_by_idempotency(
        self, key: str, user_id: Optional[int] = None
    ) -> Optional[TransactionRecord]:
        with self._get_connection() as conn:
            if user_id is not None:
                r = conn.execute(
                    "SELECT * FROM transactions WHERE idempotency_key = ? AND user_id = ?",
                    (key, user_id),
                ).fetchone()
            else:
                r = conn.execute(
                    "SELECT * FROM transactions WHERE idempotency_key = ?",
                    (key,),
                ).fetchone()
            return self._row_to_tx(r) if r else None

    # --- Offline Queue Methods ---
    def enqueue_offline_item(self, item: EncryptedQueueItem) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO offline_queue (
                    queue_id, user_id, transaction_id, idempotency_key, action_type,
                    encrypted_payload, iv, tag, attempts, max_attempts,
                    created_at, last_attempt_at, last_error, is_processed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(queue_id) DO UPDATE SET
                    attempts = excluded.attempts,
                    last_attempt_at = excluded.last_attempt_at,
                    last_error = excluded.last_error,
                    is_processed = excluded.is_processed
                """,
                (
                    item.queue_id,
                    item.user_id,
                    item.transaction_id,
                    item.idempotency_key,
                    item.action_type,
                    item.encrypted_payload,
                    item.iv,
                    item.tag,
                    item.attempts,
                    item.max_attempts,
                    item.created_at,
                    item.last_attempt_at,
                    item.last_error,
                    1 if item.is_processed else 0,
                ),
            )

    def get_pending_queue_items(self, user_id: Optional[int] = None) -> List[EncryptedQueueItem]:
        with self._get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM offline_queue
                    WHERE is_processed = 0 AND attempts < max_attempts AND user_id = ?
                    ORDER BY created_at ASC
                    """,
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM offline_queue
                    WHERE is_processed = 0 AND attempts < max_attempts
                    ORDER BY created_at ASC
                    """
                ).fetchall()
            return [
                EncryptedQueueItem(
                    queue_id=r["queue_id"],
                    user_id=r["user_id"] if "user_id" in r.keys() else None,
                    transaction_id=r["transaction_id"],
                    idempotency_key=r["idempotency_key"],
                    action_type=r["action_type"],
                    encrypted_payload=r["encrypted_payload"],
                    iv=r["iv"],
                    tag=r["tag"],
                    attempts=r["attempts"],
                    max_attempts=r["max_attempts"],
                    created_at=r["created_at"],
                    last_attempt_at=r["last_attempt_at"],
                    last_error=r["last_error"],
                    is_processed=bool(r["is_processed"]),
                )
                for r in rows
            ]

    def update_queue_item(self, item: EncryptedQueueItem) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE offline_queue
                SET attempts = ?, last_attempt_at = ?, last_error = ?, is_processed = ?
                WHERE queue_id = ?
                """,
                (item.attempts, item.last_attempt_at, item.last_error, 1 if item.is_processed else 0, item.queue_id),
            )

    # --- Saved Meters ---
    def save_meter(self, meter_number: str, nickname: str, customer_name: str = "", user_id: Optional[int] = None) -> None:
        with self._get_connection() as conn:
            if user_id is not None:
                conn.execute(
                    """
                    INSERT INTO user_saved_meters (user_id, meter_number, nickname, customer_name, last_purchased)
                    VALUES (?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(user_id, meter_number) DO UPDATE SET
                        nickname = excluded.nickname,
                        customer_name = excluded.customer_name,
                        last_purchased = datetime('now')
                    """,
                    (user_id, meter_number, nickname, customer_name),
                )
            else:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO saved_meters (meter_number, nickname, customer_name, last_purchased)
                    VALUES (?, ?, ?, datetime('now'))
                    """,
                    (meter_number, nickname, customer_name),
                )

    def get_saved_meters(self, user_id: Optional[int] = None) -> List[Dict[str, str]]:
        with self._get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT meter_number, nickname, customer_name, last_purchased FROM user_saved_meters WHERE user_id = ? ORDER BY last_purchased DESC",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM saved_meters ORDER BY last_purchased DESC").fetchall()
            return [dict(r) for r in rows]

    # --- User / Auth Methods ---
    def create_user(
        self,
        full_name: str,
        username: str,
        email: str,
        password_hash: str,
        phone_number: Optional[str] = None,
    ) -> int:
        norm_phone = normalize_zw_phone(phone_number)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    """
                    INSERT INTO users (full_name, username, email, password_hash, phone_number, role, biometric_enabled, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, 'USER', 1, 1, datetime('now'))
                    """,
                    (full_name, username, email.lower(), password_hash, norm_phone),
                )
                user_id = cursor.lastrowid
                hot_account_id = f"HOT-{100000 + user_id:06d}"
                cursor.execute(
                    "UPDATE users SET hot_account_id = ? WHERE id = ?",
                    (hot_account_id, user_id),
                )
                cursor.execute(
                    """
                    INSERT INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
                    VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
                    """,
                    (user_id,),
                )
                cursor.execute("COMMIT")
                return user_id
            except Exception:
                cursor.execute("ROLLBACK")
                raise

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            return dict(row) if row else None

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def username_exists(self, username: str) -> bool:
        with self._get_connection() as conn:
            return conn.execute("SELECT 1 FROM users WHERE LOWER(username) = LOWER(?)", (username,)).fetchone() is not None

    def email_exists(self, email: str) -> bool:
        with self._get_connection() as conn:
            return conn.execute("SELECT 1 FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone() is not None

    def phone_exists(self, phone_number: str) -> bool:
        norm = normalize_zw_phone(phone_number)
        if not norm:
            return False
        with self._get_connection() as conn:
            return conn.execute("SELECT 1 FROM users WHERE phone_number = ?", (norm,)).fetchone() is not None

    def update_user_phone(self, user_id: int, phone_number: str) -> str:
        norm = normalize_zw_phone(phone_number)
        if not norm:
            raise ValueError("Invalid phone number.")
        with self._get_connection() as conn:
            existing = conn.execute(
                "SELECT id FROM users WHERE phone_number = ? AND id != ?",
                (norm, user_id),
            ).fetchone()
            if existing:
                raise ValueError("Phone number is already linked to another account.")
            conn.execute("UPDATE users SET phone_number = ? WHERE id = ?", (norm, user_id))
        return norm

    def lookup_recipient(self, query: str) -> Optional[Dict[str, Any]]:
        """Look up an active HOT Recharge user by phone number, HOT account ID, or username."""
        q = (query or "").strip()
        if not q:
            return None
        norm_phone = normalize_zw_phone(q)
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT id, full_name, username, hot_account_id, phone_number, is_active, created_at
                FROM users
                WHERE is_active = 1
                  AND (
                    UPPER(hot_account_id) = UPPER(?)
                    OR LOWER(username) = LOWER(?)
                    OR (phone_number IS NOT NULL AND phone_number = ?)
                  )
                LIMIT 1
                """,
                (q, q, norm_phone or q),
            ).fetchone()
            return dict(row) if row else None

    def update_user_password(self, user_id: int, new_password_hash: str) -> None:
        with self._get_connection() as conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_password_hash, user_id))

    def set_user_biometric(self, user_id: int, enabled: bool) -> None:
        with self._get_connection() as conn:
            conn.execute("UPDATE users SET biometric_enabled = ? WHERE id = ?", (1 if enabled else 0, user_id))

    def set_user_pin(self, user_id: int, pin_plain_or_hash: str, already_hashed: bool = False) -> None:
        pin_hash = pin_plain_or_hash if already_hashed else hash_secret_bcrypt(pin_plain_or_hash)
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE users SET pin_hash = ?, pin_failed_attempts = 0, pin_locked_until = NULL WHERE id = ?",
                (pin_hash, user_id),
            )

    def get_user_pin_hash(self, user_id: int) -> Optional[str]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT pin_hash FROM users WHERE id = ?", (user_id,)).fetchone()
            return row["pin_hash"] if row and row["pin_hash"] else None

    def verify_user_pin_with_lockout(self, user_id: int, pin: str) -> Tuple[bool, Optional[str]]:
        """
        Verifies the user's 4-digit App Security PIN with brute-force lockout.
        Returns (valid, error_message).
        """
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT pin_hash, pin_failed_attempts, pin_locked_until FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if not row or not row["pin_hash"]:
                return False, "No App Security PIN is configured."

            now = datetime.now(timezone.utc)
            if row["pin_locked_until"]:
                locked_until = datetime.fromisoformat(row["pin_locked_until"])
                if locked_until > now:
                    remaining = int((locked_until - now).total_seconds()) + 1
                    return False, f"PIN locked due to failed attempts. Try again in {remaining}s."

            valid, needs_rehash = verify_secret_hash(pin, row["pin_hash"])
            if valid:
                new_hash = hash_secret_bcrypt(pin) if needs_rehash else row["pin_hash"]
                conn.execute(
                    "UPDATE users SET pin_hash = ?, pin_failed_attempts = 0, pin_locked_until = NULL WHERE id = ?",
                    (new_hash, user_id),
                )
                return True, None

            attempts = (row["pin_failed_attempts"] or 0) + 1
            if attempts >= PIN_MAX_FAILED_ATTEMPTS:
                lock_until = (now + timedelta(minutes=PIN_LOCKOUT_MINUTES)).isoformat()
                conn.execute(
                    "UPDATE users SET pin_failed_attempts = ?, pin_locked_until = ? WHERE id = ?",
                    (attempts, lock_until, user_id),
                )
                return False, f"Too many failed PIN attempts. Locked for {PIN_LOCKOUT_MINUTES} minutes."

            conn.execute("UPDATE users SET pin_failed_attempts = ? WHERE id = ?", (attempts, user_id))
            remaining_tries = PIN_MAX_FAILED_ATTEMPTS - attempts
            return False, f"Incorrect PIN. {remaining_tries} attempt(s) remaining."

    # --- Session Management ---
    def create_session(self, jti: str, user_id: int, expires_at: str, user_agent: str = "") -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO sessions (jti, user_id, created_at, expires_at, revoked, user_agent)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (jti, user_id, datetime.now(timezone.utc).isoformat(), expires_at, user_agent[:200]),
            )

    def is_session_valid(self, jti: str, user_id: int) -> bool:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT revoked, expires_at FROM sessions WHERE jti = ? AND user_id = ?",
                (jti, user_id),
            ).fetchone()
            if not row or row["revoked"]:
                return False
            try:
                return datetime.fromisoformat(row["expires_at"]) > datetime.now(timezone.utc)
            except ValueError:
                return False

    def revoke_session(self, jti: str) -> None:
        with self._get_connection() as conn:
            conn.execute("UPDATE sessions SET revoked = 1 WHERE jti = ?", (jti,))

    def revoke_all_user_sessions(self, user_id: int) -> None:
        with self._get_connection() as conn:
            conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (user_id,))

    # --- Atomic User Wallet Methods ---
    def get_or_create_wallet(self, user_id: int) -> Dict[str, Any]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,)).fetchone()
            if row:
                return dict(row)
            conn.execute(
                """
                INSERT OR IGNORE INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
                VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
                """,
                (user_id,),
            )
            return dict(conn.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,)).fetchone())

    def credit_wallet_atomic(self, user_id: int, amount: float, currency: str) -> Dict[str, Any]:
        curr = currency.strip().upper()
        if curr not in ("USD", "ZWG"):
            raise ValueError("Unsupported currency. Use USD or ZWG.")
        dec_amt = to_money_decimal(amount)
        col = "usd_balance" if curr == "USD" else "zwg_balance"

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
                    VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
                    """,
                    (user_id,),
                )
                cursor.execute(
                    f"UPDATE user_wallets SET {col} = ROUND({col} + ?, 2), updated_at = datetime('now') WHERE user_id = ?",
                    (float(dec_amt), user_id),
                )
                cursor.execute("COMMIT")
                row = cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,)).fetchone()
                return dict(row)
            except Exception:
                cursor.execute("ROLLBACK")
                raise

    def debit_wallet_atomic(self, user_id: int, amount: float, currency: str) -> Tuple[bool, float]:
        curr = currency.strip().upper()
        if curr not in ("USD", "ZWG"):
            raise ValueError("Unsupported currency. Use USD or ZWG.")
        dec_amt = to_money_decimal(amount)
        col = "usd_balance" if curr == "USD" else "zwg_balance"

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
                    VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
                    """,
                    (user_id,),
                )
                cursor.execute(
                    f"""
                    UPDATE user_wallets
                    SET {col} = ROUND({col} - ?, 2), updated_at = datetime('now')
                    WHERE user_id = ? AND {col} >= ?
                    """,
                    (float(dec_amt), user_id, float(dec_amt)),
                )
                if cursor.rowcount == 0:
                    row = cursor.execute(f"SELECT {col} FROM user_wallets WHERE user_id = ?", (user_id,)).fetchone()
                    cursor.execute("ROLLBACK")
                    return False, float(row[col]) if row else 0.0

                row = cursor.execute(f"SELECT {col} FROM user_wallets WHERE user_id = ?", (user_id,)).fetchone()
                cursor.execute("COMMIT")
                return True, float(row[col])
            except Exception:
                cursor.execute("ROLLBACK")
                raise

    def deposit_to_wallet(self, user_id: int, amount: float, currency: str) -> Dict[str, Any]:
        return self.credit_wallet_atomic(user_id, amount, currency)

    def deduct_from_wallet(self, user_id: int, amount: float, currency: str) -> bool:
        ok, _ = self.debit_wallet_atomic(user_id, amount, currency)
        return ok

    # --- Virtual Cards Methods ---
    def get_user_cards(self, user_id: int) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cards = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM virtual_cards WHERE user_id = ? ORDER BY created_at DESC",
                    (user_id,),
                ).fetchall()
            ]
            if not cards:
                user = self.get_user_by_id(user_id)
                card_holder = user["full_name"] if user else "HOT Recharge Cardholder"
                starter = self.create_virtual_card(user_id, card_holder=card_holder)
                return [starter]
            return cards

    def create_virtual_card(
        self, user_id: int, card_holder: str, pin: str = "1234", initial_balance: float = 25.0
    ) -> Dict[str, Any]:
        if len(pin) != 4 or not pin.isdigit():
            raise ValueError("Card PIN must be exactly 4 digits.")
        card_id = f"card_{uuid.uuid4().hex[:10]}"
        # CSPRNG card number and CVV
        card_num = "4200" + "".join(str(secrets.randbelow(10)) for _ in range(12))
        masked_pan = f"{card_num[:4]}••••••••{card_num[-4:]}"
        cvv = f"{100 + secrets.randbelow(900)}"
        p_b64, p_iv, p_tag = crypto_service.encrypt_payload({"pan": card_num})
        encrypted_pan = json.dumps({"c": p_b64, "iv": p_iv, "t": p_tag})
        c_b64, iv_b64, tag_b64 = crypto_service.encrypt_payload({"cvv": cvv})
        encrypted_cvv = json.dumps({"c": c_b64, "iv": iv_b64, "t": tag_b64})
        pin_hash = hash_secret_bcrypt(pin)

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO virtual_cards (
                    id, user_id, card_holder, card_number, card_type,
                    expiry_month, expiry_year, cvv, encrypted_pan, encrypted_cvv, pin_hash,
                    balance, currency, status, created_at
                )
                VALUES (?, ?, ?, ?, 'VISA', 12, 2029, '***', ?, ?, ?, ?, 'USD', 'ACTIVE', datetime('now'))
                """,
                (card_id, user_id, card_holder, masked_pan, encrypted_pan, encrypted_cvv, pin_hash, initial_balance),
            )
            row = conn.execute("SELECT * FROM virtual_cards WHERE id = ?", (card_id,)).fetchone()
            return dict(row)

    def toggle_card_status(self, card_id: str, user_id: int) -> Optional[str]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT status FROM virtual_cards WHERE id = ? AND user_id = ?",
                (card_id, user_id),
            ).fetchone()
            if not row:
                return None
            new_status = "FROZEN" if row["status"] == "ACTIVE" else "ACTIVE"
            conn.execute(
                "UPDATE virtual_cards SET status = ? WHERE id = ? AND user_id = ?",
                (new_status, card_id, user_id),
            )
            return new_status

    def verify_card_pin(self, card_id: str, user_id: int, pin: str) -> bool:
        ok, _, _ = self.verify_card_pin_with_details(card_id, user_id, pin)
        return ok

    def verify_card_pin_with_details(
        self, card_id: str, user_id: int, pin: str
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM virtual_cards WHERE id = ? AND user_id = ?",
                (card_id, user_id),
            ).fetchone()
            if not row:
                return False, None, "Card not found."

            now = datetime.now(timezone.utc)
            if row["pin_locked_until"]:
                locked_until = datetime.fromisoformat(row["pin_locked_until"])
                if locked_until > now:
                    remaining = int((locked_until - now).total_seconds()) + 1
                    return False, None, f"Card PIN locked. Try again in {remaining}s."

            valid, needs_rehash = verify_secret_hash(pin, row["pin_hash"])
            if not valid:
                attempts = (row["pin_failed_attempts"] or 0) + 1
                if attempts >= PIN_MAX_FAILED_ATTEMPTS:
                    lock_until = (now + timedelta(minutes=PIN_LOCKOUT_MINUTES)).isoformat()
                    conn.execute(
                        "UPDATE virtual_cards SET pin_failed_attempts = ?, pin_locked_until = ? WHERE id = ?",
                        (attempts, lock_until, card_id),
                    )
                    return False, None, f"Too many failed card PIN attempts. Locked for {PIN_LOCKOUT_MINUTES}m."
                conn.execute("UPDATE virtual_cards SET pin_failed_attempts = ? WHERE id = ?", (attempts, card_id))
                return False, None, "Invalid PIN"

            if needs_rehash:
                conn.execute(
                    "UPDATE virtual_cards SET pin_hash = ?, pin_failed_attempts = 0, pin_locked_until = NULL WHERE id = ?",
                    (hash_secret_bcrypt(pin), card_id),
                )
            else:
                conn.execute(
                    "UPDATE virtual_cards SET pin_failed_attempts = 0, pin_locked_until = NULL WHERE id = ?",
                    (card_id,),
                )

            pan_plain = row["card_number"]
            if row["encrypted_pan"]:
                try:
                    p_blob = json.loads(row["encrypted_pan"])
                    pan_plain = crypto_service.decrypt_payload(p_blob["c"], p_blob["iv"], p_blob["t"]).get("pan", pan_plain)
                except Exception:
                    pass

            cvv_plain = row["cvv"]
            if row["encrypted_cvv"]:
                try:
                    blob = json.loads(row["encrypted_cvv"])
                    cvv_plain = crypto_service.decrypt_payload(blob["c"], blob["iv"], blob["t"]).get("cvv", "***")
                except Exception:
                    cvv_plain = "***"

            details = {
                "card_number": pan_plain,
                "cvv": cvv_plain,
                "expiry": f"{row['expiry_month']:02d}/{str(row['expiry_year'])[-2:]}",
                "status": row["status"],
            }
            return True, details, None

    # --- Atomic Voucher / Recharge Code Redemption ---
    def redeem_voucher(self, code: str, user_id: int) -> Dict[str, Any]:
        clean_code = code.strip().upper()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    """
                    UPDATE recharge_vouchers
                    SET is_redeemed = 1, redeemed_by = ?, redeemed_at = datetime('now')
                    WHERE UPPER(code) = ? AND is_redeemed = 0
                    """,
                    (user_id, clean_code),
                )
                if cursor.rowcount == 0:
                    existing = cursor.execute(
                        "SELECT is_redeemed, redeemed_at FROM recharge_vouchers WHERE UPPER(code) = ?",
                        (clean_code,),
                    ).fetchone()
                    cursor.execute("ROLLBACK")
                    if not existing:
                        return {"success": False, "error": "Invalid recharge voucher code."}
                    return {
                        "success": False,
                        "error": f"Voucher code has already been redeemed on {existing['redeemed_at']}.",
                    }

                row = cursor.execute(
                    "SELECT amount, currency FROM recharge_vouchers WHERE UPPER(code) = ?",
                    (clean_code,),
                ).fetchone()
                dec_amt = to_money_decimal(row["amount"])
                curr = row["currency"].upper()
                col = "usd_balance" if curr == "USD" else "zwg_balance"

                cursor.execute(
                    """
                    INSERT OR IGNORE INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
                    VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
                    """,
                    (user_id,),
                )
                cursor.execute(
                    f"UPDATE user_wallets SET {col} = ROUND({col} + ?, 2), updated_at = datetime('now') WHERE user_id = ?",
                    (float(dec_amt), user_id),
                )
                wallet_row = cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,)).fetchone()
                new_bal = wallet_row[col]

                now_iso = datetime.now(timezone.utc).isoformat()
                tx_id = f"TX-{uuid.uuid4().hex[:12].upper()}"
                cursor.execute(
                    """
                    INSERT INTO transactions (
                        id, user_id, idempotency_key, category, target_identifier, recipient_name, network,
                        amount, currency, status, token_or_pin, external_reference, payment_source,
                        is_offline, is_simulated, retry_count, created_at, completed_at
                    ) VALUES (?, ?, ?, 'VOUCHER', ?, 'Wallet Voucher Credit', 'WALLET', ?, ?, 'SUCCESS', NULL, ?, 'VOUCHER', 0, 1, 0, ?, ?)
                    """,
                    (tx_id, user_id, str(uuid.uuid4()), clean_code, float(dec_amt), curr, clean_code, now_iso, now_iso),
                )
                cursor.execute("COMMIT")
                return {
                    "success": True,
                    "code": clean_code,
                    "amount": float(dec_amt),
                    "currency": curr,
                    "new_balance": new_bal,
                    "usd_balance": wallet_row["usd_balance"],
                    "zwg_balance": wallet_row["zwg_balance"],
                    "message": f"Successfully redeemed voucher {clean_code} for {curr} {float(dec_amt):.2f}.",
                }
            except Exception:
                cursor.execute("ROLLBACK")
                raise

    # --- P2P Transfers, Payment Requests & Notifications ---
    @staticmethod
    def calculate_p2p_fee(amount: Any, currency: str) -> Decimal:
        """Calculates deterministic P2P transfer fee (0.5%, min $0.05 USD / 1.00 ZWG)."""
        dec_amt = to_money_decimal(amount)
        curr = currency.strip().upper()
        raw_fee = (dec_amt * Decimal("0.005")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if curr == "USD":
            min_fee = Decimal("0.05")
            max_fee = Decimal("10.00")
        else:
            min_fee = Decimal("1.00")
            max_fee = Decimal("250.00")
        return max(min_fee, min(raw_fee, max_fee))

    def get_daily_p2p_total(self, user_id: int, currency: str) -> Decimal:
        curr = currency.strip().upper()
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM transactions
                WHERE user_id = ?
                  AND category = 'TRANSFER_OUT'
                  AND currency = ?
                  AND status = 'SUCCESS'
                  AND created_at >= ?
                """,
                (user_id, curr, cutoff),
            ).fetchone()
            return Decimal(str(row["total"] if row else 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def execute_p2p_transfer_atomic(
        self,
        sender_id: int,
        recipient_id: int,
        amount: float,
        currency: str,
        description: str = "",
        idempotency_key: Optional[str] = None,
        request_id: Optional[str] = None,
        tx_reference: Optional[str] = None,
    ) -> Dict[str, Any]:
        curr = currency.strip().upper()
        if curr not in ("USD", "ZWG"):
            raise ValueError("Unsupported currency. Use USD or ZWG.")
        if sender_id == recipient_id:
            raise ValueError("You cannot transfer money to your own account.")

        dec_amt = to_money_decimal(amount)
        dec_fee = self.calculate_p2p_fee(dec_amt, curr)
        dec_total = (dec_amt + dec_fee).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        idem = (idempotency_key or str(uuid.uuid4())).strip()
        clean_desc = (description or "").strip()[:140]
        col = "usd_balance" if curr == "USD" else "zwg_balance"
        daily_limit = DAILY_P2P_LIMITS[curr]
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        cutoff_iso = (now - timedelta(hours=24)).isoformat()

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                # 1. Idempotency check
                existing_tx = cursor.execute(
                    """
                    SELECT * FROM transactions
                    WHERE idempotency_key = ? AND user_id = ? AND category = 'TRANSFER_OUT'
                    """,
                    (idem, sender_id),
                ).fetchone()
                if existing_tx:
                    wallet_row = cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (sender_id,)).fetchone()
                    cursor.execute("COMMIT")
                    return {
                        "success": True,
                        "idempotent_replay": True,
                        "reference": existing_tx["id"],
                        "amount": float(dec_amt),
                        "fee": float(dec_fee),
                        "total_debited": existing_tx["amount"],
                        "currency": existing_tx["currency"],
                        "recipient_name": existing_tx["recipient_name"],
                        "recipient_account_id": existing_tx["target_identifier"],
                        "description": clean_desc,
                        "timestamp": existing_tx["created_at"],
                        "usd_balance": wallet_row["usd_balance"] if wallet_row else 0.0,
                        "zwg_balance": wallet_row["zwg_balance"] if wallet_row else 0.0,
                    }

                # 2. Verify sender and recipient exist and are active
                sender = cursor.execute(
                    "SELECT id, full_name, username, hot_account_id, is_active FROM users WHERE id = ?",
                    (sender_id,),
                ).fetchone()
                recipient = cursor.execute(
                    "SELECT id, full_name, username, hot_account_id, phone_number, is_active FROM users WHERE id = ?",
                    (recipient_id,),
                ).fetchone()
                if not sender or not sender["is_active"]:
                    raise ValueError("Sender account is inactive.")
                if not recipient or not recipient["is_active"]:
                    raise ValueError("Recipient account does not exist or is inactive.")

                # 3. Validate payment request if fulfilling one
                if request_id:
                    req_row = cursor.execute(
                        "SELECT * FROM payment_requests WHERE request_id = ?",
                        (request_id,),
                    ).fetchone()
                    if not req_row:
                        raise ValueError("Payment request not found.")
                    if req_row["requester_user_id"] != recipient_id:
                        raise ValueError("Payment request recipient mismatch.")
                    if req_row["requester_user_id"] == sender_id:
                        raise ValueError("You cannot pay your own payment request.")
                    if req_row["status"] != "PENDING":
                        raise ValueError(f"Payment request is already {req_row['status'].lower()}.")
                    if datetime.fromisoformat(req_row["expires_at"]) <= now:
                        cursor.execute(
                            "UPDATE payment_requests SET status = 'EXPIRED' WHERE request_id = ?",
                            (request_id,),
                        )
                        cursor.execute("COMMIT")
                        raise ValueError("This payment request has expired.")
                    req_amt = to_money_decimal(req_row["amount"])
                    if req_amt != dec_amt or req_row["currency"].upper() != curr:
                        raise ValueError("Transfer amount or currency does not match the payment request.")

                # 4. Daily P2P limit check
                spent_row = cursor.execute(
                    """
                    SELECT COALESCE(SUM(amount), 0) AS total
                    FROM transactions
                    WHERE user_id = ?
                      AND category = 'TRANSFER_OUT'
                      AND currency = ?
                      AND status = 'SUCCESS'
                      AND created_at >= ?
                    """,
                    (sender_id, curr, cutoff_iso),
                ).fetchone()
                spent_today = Decimal(str(spent_row["total"] if spent_row else 0)).quantize(Decimal("0.01"))
                if spent_today + dec_amt > daily_limit:
                    remaining = max(Decimal("0.00"), daily_limit - spent_today)
                    raise ValueError(f"Daily transfer limit exceeded. Remaining 24h limit: {curr} {remaining:.2f}.")

                # 5. Ensure wallets exist
                for uid in (sender_id, recipient_id):
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
                        VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
                        """,
                        (uid,),
                    )

                # 6. Atomic conditional debit on sender
                cursor.execute(
                    f"""
                    UPDATE user_wallets
                    SET {col} = ROUND({col} - ?, 2), updated_at = datetime('now')
                    WHERE user_id = ? AND {col} >= ?
                    """,
                    (float(dec_total), sender_id, float(dec_total)),
                )
                if cursor.rowcount == 0:
                    bal_row = cursor.execute(f"SELECT {col} FROM user_wallets WHERE user_id = ?", (sender_id,)).fetchone()
                    avail = float(bal_row[col]) if bal_row else 0.0
                    raise ValueError(
                        f"Insufficient {curr} balance. Need {curr} {float(dec_total):.2f} (incl. {float(dec_fee):.2f} fee), available {curr} {avail:.2f}."
                    )

                # 7. Atomic credit on recipient (recipient receives full requested amount)
                cursor.execute(
                    f"""
                    UPDATE user_wallets
                    SET {col} = ROUND({col} + ?, 2), updated_at = datetime('now')
                    WHERE user_id = ?
                    """,
                    (float(dec_amt), recipient_id),
                )

                # 8. Insert sender & recipient ledger rows
                tx_ref = tx_reference or f"P2P-{uuid.uuid4().hex[:12].upper()}"
                rx_id = f"RX-{tx_ref[4:]}"
                sender_acct = sender["hot_account_id"] or f"HOT-{100000 + sender_id:06d}"
                recip_acct = recipient["hot_account_id"] or f"HOT-{100000 + recipient_id:06d}"
                fee_note = f"Fee: {float(dec_fee):.2f} {curr}" + (f" | {clean_desc}" if clean_desc else "")

                cursor.execute(
                    """
                    INSERT INTO transactions (
                        id, user_id, idempotency_key, category, target_identifier, recipient_name, network,
                        amount, currency, status, token_or_pin, external_reference, payment_source,
                        is_offline, is_simulated, retry_count, created_at, completed_at
                    ) VALUES (?, ?, ?, 'TRANSFER_OUT', ?, ?, 'HOT_P2P', ?, ?, 'SUCCESS', ?, ?, 'WALLET', 0, 0, 0, ?, ?)
                    """,
                    (
                        tx_ref,
                        sender_id,
                        idem,
                        recip_acct,
                        recipient["full_name"],
                        float(dec_total),
                        curr,
                        fee_note,
                        tx_ref,
                        now_iso,
                        now_iso,
                    ),
                )

                cursor.execute(
                    """
                    INSERT INTO transactions (
                        id, user_id, idempotency_key, category, target_identifier, recipient_name, network,
                        amount, currency, status, token_or_pin, external_reference, payment_source,
                        is_offline, is_simulated, retry_count, created_at, completed_at
                    ) VALUES (?, ?, ?, 'TRANSFER_IN', ?, ?, 'HOT_P2P', ?, ?, 'SUCCESS', ?, ?, 'WALLET', 0, 0, 0, ?, ?)
                    """,
                    (
                        rx_id,
                        recipient_id,
                        f"rx:{idem}",
                        sender_acct,
                        sender["full_name"],
                        float(dec_amt),
                        curr,
                        clean_desc or "P2P Transfer Received",
                        tx_ref,
                        now_iso,
                        now_iso,
                    ),
                )

                # 9. Fulfill payment request if applicable
                if request_id:
                    cursor.execute(
                        """
                        UPDATE payment_requests
                        SET status = 'COMPLETED', completed_at = ?, payer_user_id = ?, transaction_id = ?
                        WHERE request_id = ?
                        """,
                        (now_iso, sender_id, tx_ref, request_id),
                    )

                # 10. Create recipient notification
                notif_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
                notif_msg = f"You received {curr} {float(dec_amt):.2f} from {sender['full_name']} ({sender_acct})."
                if clean_desc:
                    notif_msg += f" Note: {clean_desc}"
                cursor.execute(
                    """
                    INSERT INTO notifications (id, user_id, title, message, category, reference_id, metadata_json, is_read, created_at)
                    VALUES (?, ?, ?, ?, 'PAYMENT_RECEIVED', ?, ?, 0, ?)
                    """,
                    (
                        notif_id,
                        recipient_id,
                        f"Received {curr} {float(dec_amt):.2f}",
                        notif_msg,
                        tx_ref,
                        json.dumps(
                            {
                                "reference": tx_ref,
                                "amount": float(dec_amt),
                                "currency": curr,
                                "sender_name": sender["full_name"],
                                "sender_account_id": sender_acct,
                                "description": clean_desc,
                                "request_id": request_id,
                            }
                        ),
                        now_iso,
                    ),
                )

                wallet_row = cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (sender_id,)).fetchone()
                cursor.execute("COMMIT")
                return {
                    "success": True,
                    "idempotent_replay": False,
                    "reference": tx_ref,
                    "amount": float(dec_amt),
                    "fee": float(dec_fee),
                    "total_debited": float(dec_total),
                    "currency": curr,
                    "sender_name": sender["full_name"],
                    "sender_account_id": sender_acct,
                    "recipient_name": recipient["full_name"],
                    "recipient_account_id": recip_acct,
                    "recipient_username": recipient["username"],
                    "recipient_phone": recipient["phone_number"],
                    "description": clean_desc,
                    "request_id": request_id,
                    "timestamp": now_iso,
                    "usd_balance": wallet_row["usd_balance"] if wallet_row else 0.0,
                    "zwg_balance": wallet_row["zwg_balance"] if wallet_row else 0.0,
                    "updated_balance": wallet_row[col] if wallet_row else 0.0,
                }
            except Exception:
                cursor.execute("ROLLBACK")
                raise

    def create_payment_request(
        self,
        requester_user_id: int,
        amount: float,
        currency: str,
        description: str = "",
        expires_in_minutes: int = 60,
    ) -> Dict[str, Any]:
        curr = currency.strip().upper()
        if curr not in ("USD", "ZWG"):
            raise ValueError("Unsupported currency. Use USD or ZWG.")
        dec_amt = to_money_decimal(amount)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=expires_in_minutes)
        req_id = f"REQ-{uuid.uuid4().hex[:10].upper()}"
        clean_desc = (description or "").strip()[:140]

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO payment_requests (
                    request_id, requester_user_id, amount, currency, description, status, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)
                """,
                (req_id, requester_user_id, float(dec_amt), curr, clean_desc, expires_at.isoformat(), now.isoformat()),
            )
            conn.commit()
        return self.get_payment_request(req_id)

    def get_payment_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT pr.*, u.full_name AS requester_name, u.username AS requester_username,
                       u.hot_account_id AS requester_account_id, u.phone_number AS requester_phone,
                       p.full_name AS payer_name, p.hot_account_id AS payer_account_id
                FROM payment_requests pr
                JOIN users u ON u.id = pr.requester_user_id
                LEFT JOIN users p ON p.id = pr.payer_user_id
                WHERE pr.request_id = ?
                """,
                (request_id.strip().upper(),),
            ).fetchone()
            if not row:
                return None
            item = dict(row)
            if item["status"] == "PENDING" and datetime.fromisoformat(item["expires_at"]) <= now:
                conn.execute(
                    "UPDATE payment_requests SET status = 'EXPIRED' WHERE request_id = ?",
                    (item["request_id"],),
                )
                conn.commit()
                item["status"] = "EXPIRED"
            return item

    def list_user_payment_requests(self, user_id: int) -> Dict[str, List[Dict[str, Any]]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            # Expire overdue pending requests
            conn.execute(
                """
                UPDATE payment_requests
                SET status = 'EXPIRED'
                WHERE requester_user_id = ? AND status = 'PENDING' AND expires_at <= ?
                """,
                (user_id, now_iso),
            )
            conn.commit()
            rows = conn.execute(
                """
                SELECT pr.*, p.full_name AS payer_name, p.username AS payer_username,
                       p.hot_account_id AS payer_account_id
                FROM payment_requests pr
                LEFT JOIN users p ON p.id = pr.payer_user_id
                WHERE pr.requester_user_id = ?
                ORDER BY pr.created_at DESC
                LIMIT 50
                """,
                (user_id,),
            ).fetchall()
            incoming_rows = conn.execute(
                """
                SELECT id, target_identifier AS sender_account_id, recipient_name AS sender_name,
                       amount, currency, token_or_pin AS description, external_reference AS reference,
                       created_at
                FROM transactions
                WHERE user_id = ? AND category = 'TRANSFER_IN' AND status = 'SUCCESS'
                ORDER BY created_at DESC
                LIMIT 30
                """,
                (user_id,),
            ).fetchall()
            return {
                "requests": [dict(r) for r in rows],
                "incoming_transfers": [dict(r) for r in incoming_rows],
            }

    def cancel_payment_request(self, request_id: str, user_id: int) -> Tuple[bool, str]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT requester_user_id, status FROM payment_requests WHERE request_id = ?",
                (request_id.strip().upper(),),
            ).fetchone()
            if not row:
                return False, "Payment request not found."
            if row["requester_user_id"] != user_id:
                return False, "You are not authorized to cancel this payment request."
            if row["status"] != "PENDING":
                return False, f"Cannot cancel a request with status {row['status']}."
            conn.execute(
                "UPDATE payment_requests SET status = 'CANCELLED' WHERE request_id = ?",
                (request_id.strip().upper(),),
            )
            conn.commit()
            return True, "Payment request cancelled."

    def get_user_notifications(self, user_id: int, limit: int = 30) -> Dict[str, Any]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, title, message, category, reference_id, metadata_json, is_read, created_at
                FROM notifications
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            unread = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (user_id,),
            ).fetchone()[0]
            items = []
            for r in rows:
                d = dict(r)
                try:
                    d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
                except Exception:
                    d["metadata"] = {}
                d["is_read"] = bool(d["is_read"])
                items.append(d)
            return {"unread_count": unread, "notifications": items}

    def mark_notifications_read(self, user_id: int, notification_id: Optional[str] = None) -> int:
        with self._get_connection() as conn:
            if notification_id:
                cur = conn.execute(
                    "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
                    (notification_id, user_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
                    (user_id,),
                )
            conn.commit()
            return cur.rowcount


storage_service = StorageService()
