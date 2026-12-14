"""
Storage Service
Hardened SQLite database engine with non-destructive migrations, foreign key enforcement,
atomic Decimal-validated financial transactions, bcrypt PIN protection, and audit logging.
"""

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

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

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

            # Non-destructive column migrations for pre-existing DBs
            self._ensure_column(cursor, "users", "pin_hash", "TEXT")
            self._ensure_column(cursor, "users", "role", "TEXT DEFAULT 'USER'")
            self._ensure_column(cursor, "users", "biometric_enabled", "INTEGER DEFAULT 1")
            self._ensure_column(cursor, "users", "pin_failed_attempts", "INTEGER DEFAULT 0")
            self._ensure_column(cursor, "users", "pin_locked_until", "TEXT")
            self._ensure_column(cursor, "users", "is_active", "INTEGER DEFAULT 1")

            self._ensure_column(cursor, "transactions", "user_id", "INTEGER")
            self._ensure_column(cursor, "transactions", "payment_source", "TEXT DEFAULT 'WALLET'")
            self._ensure_column(cursor, "transactions", "is_simulated", "INTEGER DEFAULT 1")

            self._ensure_column(cursor, "offline_queue", "user_id", "INTEGER")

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

            # Record baseline migration marker
            cursor.execute(
                """
                INSERT OR IGNORE INTO schema_migrations (version, name, applied_at)
                VALUES (1, 'hardened_schema_and_ownership_v1', datetime('now'))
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
    def create_user(self, full_name: str, username: str, email: str, password_hash: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    """
                    INSERT INTO users (full_name, username, email, password_hash, role, biometric_enabled, is_active, created_at)
                    VALUES (?, ?, ?, ?, 'USER', 1, 1, datetime('now'))
                    """,
                    (full_name, username, email.lower(), password_hash),
                )
                user_id = cursor.lastrowid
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
        cvv = f"{100 + secrets.randbelow(900)}"
        c_b64, iv_b64, tag_b64 = crypto_service.encrypt_payload({"cvv": cvv})
        encrypted_cvv = json.dumps({"c": c_b64, "iv": iv_b64, "t": tag_b64})
        pin_hash = hash_secret_bcrypt(pin)

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO virtual_cards (
                    id, user_id, card_holder, card_number, card_type,
                    expiry_month, expiry_year, cvv, encrypted_cvv, pin_hash,
                    balance, currency, status, created_at
                )
                VALUES (?, ?, ?, ?, 'VISA', 12, 2029, '***', ?, ?, ?, 'USD', 'ACTIVE', datetime('now'))
                """,
                (card_id, user_id, card_holder, card_num, encrypted_cvv, pin_hash, initial_balance),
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

            cvv_plain = row["cvv"]
            if row["encrypted_cvv"]:
                try:
                    blob = json.loads(row["encrypted_cvv"])
                    cvv_plain = crypto_service.decrypt_payload(blob["c"], blob["iv"], blob["t"]).get("cvv", "***")
                except Exception:
                    cvv_plain = "***"

            details = {
                "card_number": row["card_number"],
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


storage_service = StorageService()
