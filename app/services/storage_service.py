"""
Storage Service
Lightweight SQLite database engine for Android API 24 compatibility.
Persists transactions, cached balances, tokens, and offline queue items.
"""

import sqlite3
import json
from typing import List, Optional, Dict, Any
from pathlib import Path
from app.config import config
from app.models.transaction import TransactionRecord, TransactionStatus, TransactionCategory
from app.models.offline_queue import EncryptedQueueItem
from app.models.stock import StockBalance

class StorageService:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or config.DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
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

            # Transactions table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id TEXT PRIMARY KEY,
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
                is_offline INTEGER DEFAULT 0,
                retry_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT
            )
            """)

            # Encrypted Offline Queue table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS offline_queue (
                queue_id TEXT PRIMARY KEY,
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
                is_processed INTEGER DEFAULT 0
            )
            """)

            # Saved meters & quick contacts
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS saved_meters (
                meter_number TEXT PRIMARY KEY,
                nickname TEXT NOT NULL,
                customer_name TEXT,
                last_purchased TEXT
            )
            """)

            # Users table for authentication
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                pin_hash TEXT,
                created_at TEXT NOT NULL
            )
            """)

            # User Wallets table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_wallets (
                user_id INTEGER PRIMARY KEY,
                usd_balance REAL DEFAULT 10.00,
                zwg_balance REAL DEFAULT 100.00,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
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
                pin_hash TEXT NOT NULL,
                balance REAL DEFAULT 25.00,
                currency TEXT DEFAULT 'USD',
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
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

    # --- Stock Balance Methods ---
    def get_stock_balance(self) -> StockBalance:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT usd_balance, zwg_balance, commission_usd, commission_zwg, updated_at FROM stock_balances WHERE id = 1")
            row = cursor.fetchone()
            if row:
                return StockBalance(
                    usd_balance=row["usd_balance"],
                    zwg_balance=row["zwg_balance"],
                    commission_earned_usd=row["commission_usd"],
                    commission_earned_zwg=row["commission_zwg"],
                    last_updated=row["updated_at"] or ""
                )
            return StockBalance()

    def update_stock_balance(self, balance: StockBalance):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            UPDATE stock_balances
            SET usd_balance = ?, zwg_balance = ?, commission_usd = ?, commission_zwg = ?, updated_at = datetime('now')
            WHERE id = 1
            """, (balance.usd_balance, balance.zwg_balance, balance.commission_earned_usd, balance.commission_earned_zwg))
            conn.commit()

    # --- Transaction Methods ---
    def save_transaction(self, tx: TransactionRecord):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO transactions (
                id, idempotency_key, category, target_identifier, recipient_name, network,
                amount, currency, status, token_or_pin, external_reference, error_message,
                is_offline, retry_count, created_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                tx.id, tx.idempotency_key, tx.category.value, tx.target_identifier, tx.recipient_name,
                tx.network, tx.amount, tx.currency, tx.status.value, tx.token_or_pin,
                tx.external_reference, tx.error_message, 1 if tx.is_offline else 0,
                tx.retry_count, tx.created_at, tx.completed_at
            ))
            conn.commit()

    def get_transactions(self, limit: int = 50) -> List[TransactionRecord]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM transactions ORDER BY created_at DESC LIMIT ?", (limit,))
            rows = cursor.fetchall()
            results = []
            for r in rows:
                results.append(TransactionRecord(
                    id=r["id"],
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
                    is_offline=bool(r["is_offline"]),
                    retry_count=r["retry_count"],
                    created_at=r["created_at"],
                    completed_at=r["completed_at"]
                ))
            return results

    def get_transaction_by_idempotency(self, key: str) -> Optional[TransactionRecord]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM transactions WHERE idempotency_key = ?", (key,))
            r = cursor.fetchone()
            if not r:
                return None
            return TransactionRecord(
                id=r["id"],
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
                is_offline=bool(r["is_offline"]),
                retry_count=r["retry_count"],
                created_at=r["created_at"],
                completed_at=r["completed_at"]
            )

    # --- Offline Queue Methods ---
    def enqueue_offline_item(self, item: EncryptedQueueItem):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO offline_queue (
                queue_id, transaction_id, idempotency_key, action_type,
                encrypted_payload, iv, tag, attempts, max_attempts,
                created_at, last_attempt_at, last_error, is_processed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                item.queue_id, item.transaction_id, item.idempotency_key, item.action_type,
                item.encrypted_payload, item.iv, item.tag, item.attempts, item.max_attempts,
                item.created_at, item.last_attempt_at, item.last_error, 1 if item.is_processed else 0
            ))
            conn.commit()

    def get_pending_queue_items(self) -> List[EncryptedQueueItem]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT * FROM offline_queue 
            WHERE is_processed = 0 AND attempts < max_attempts 
            ORDER BY created_at ASC
            """)
            rows = cursor.fetchall()
            return [
                EncryptedQueueItem(
                    queue_id=r["queue_id"],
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
                    is_processed=bool(r["is_processed"])
                )
                for r in rows
            ]

    def update_queue_item(self, item: EncryptedQueueItem):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            UPDATE offline_queue
            SET attempts = ?, last_attempt_at = ?, last_error = ?, is_processed = ?
            WHERE queue_id = ?
            """, (item.attempts, item.last_attempt_at, item.last_error, 1 if item.is_processed else 0, item.queue_id))
            conn.commit()

    # --- Saved Meters ---
    def save_meter(self, meter_number: str, nickname: str, customer_name: str = ""):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO saved_meters (meter_number, nickname, customer_name, last_purchased)
            VALUES (?, ?, ?, datetime('now'))
            """, (meter_number, nickname, customer_name))
            conn.commit()

    def get_saved_meters(self) -> List[Dict[str, str]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM saved_meters ORDER BY last_purchased DESC")
            return [dict(r) for r in cursor.fetchall()]

    # --- User / Auth Methods ---
    def create_user(self, full_name: str, username: str, email: str, password_hash: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO users (full_name, username, email, password_hash, created_at)
            VALUES (?, ?, ?, ?, datetime('now'))
            """, (full_name, username, email, password_hash))
            conn.commit()
            return cursor.lastrowid

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def username_exists(self, username: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM users WHERE username = ?", (username,))
            return cursor.fetchone() is not None

    def email_exists(self, email: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM users WHERE email = ?", (email,))
            return cursor.fetchone() is not None

    def update_user_password(self, user_id: int, new_password_hash: str):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_password_hash, user_id))
            conn.commit()

    def set_user_pin(self, user_id: int, pin_hash: str):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (pin_hash, user_id))
            conn.commit()

    def get_user_pin_hash(self, user_id: int) -> Optional[str]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT pin_hash FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            return row["pin_hash"] if row and row["pin_hash"] else None

    # --- User Wallet Methods ---
    def get_or_create_wallet(self, user_id: int) -> Dict[str, Any]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            # Create default wallet with initial testing credit
            cursor.execute("""
            INSERT INTO user_wallets (user_id, usd_balance, zwg_balance, created_at, updated_at)
            VALUES (?, 15.00, 150.00, datetime('now'), datetime('now'))
            """, (user_id,))
            conn.commit()
            cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,))
            return dict(cursor.fetchone())

    def deposit_to_wallet(self, user_id: int, amount: float, currency: str) -> Dict[str, Any]:
        wallet = self.get_or_create_wallet(user_id)
        curr = currency.upper()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if curr == "USD":
                new_usd = wallet["usd_balance"] + amount
                cursor.execute("""
                UPDATE user_wallets SET usd_balance = ?, updated_at = datetime('now') WHERE user_id = ?
                """, (new_usd, user_id))
            else:
                new_zwg = wallet["zwg_balance"] + amount
                cursor.execute("""
                UPDATE user_wallets SET zwg_balance = ?, updated_at = datetime('now') WHERE user_id = ?
                """, (new_zwg, user_id))
            conn.commit()
            cursor.execute("SELECT * FROM user_wallets WHERE user_id = ?", (user_id,))
            return dict(cursor.fetchone())

    def deduct_from_wallet(self, user_id: int, amount: float, currency: str) -> bool:
        wallet = self.get_or_create_wallet(user_id)
        curr = currency.upper()
        bal_key = "usd_balance" if curr == "USD" else "zwg_balance"
        if wallet[bal_key] < amount:
            return False
        with self._get_connection() as conn:
            cursor = conn.cursor()
            new_bal = wallet[bal_key] - amount
            cursor.execute(f"""
            UPDATE user_wallets SET {bal_key} = ?, updated_at = datetime('now') WHERE user_id = ?
            """, (new_bal, user_id))
            conn.commit()
            return True

    # --- Virtual Cards Methods ---
    def get_user_cards(self, user_id: int) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM virtual_cards WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
            cards = [dict(r) for r in cursor.fetchall()]
            if not cards:
                # Auto-generate one starter card for the user
                user = self.get_user_by_id(user_id)
                card_holder = user["full_name"] if user else "HOT Recharge Cardholder"
                starter = self.create_virtual_card(user_id, card_holder=card_holder)
                return [starter]
            return cards

    def create_virtual_card(self, user_id: int, card_holder: str, pin: str = "1234", initial_balance: float = 25.0) -> Dict[str, Any]:
        import uuid
        import random
        import hashlib
        card_id = f"card_{uuid.uuid4().hex[:10]}"
        # Generate valid-looking 16-digit card starting with 4200 (Visa)
        card_num = f"4200{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}"
        cvv = f"{random.randint(100, 999)}"
        pin_hash = hashlib.sha256(pin.encode()).hexdigest()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO virtual_cards (id, user_id, card_holder, card_number, card_type, expiry_month, expiry_year, cvv, pin_hash, balance, currency, status, created_at)
            VALUES (?, ?, ?, ?, 'VISA', 12, 2028, ?, ?, ?, 'USD', 'ACTIVE', datetime('now'))
            """, (card_id, user_id, card_holder, card_num, cvv, pin_hash, initial_balance))
            conn.commit()
            cursor.execute("SELECT * FROM virtual_cards WHERE id = ?", (card_id,))
            return dict(cursor.fetchone())

    def toggle_card_status(self, card_id: str, user_id: int) -> Optional[str]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM virtual_cards WHERE id = ? AND user_id = ?", (card_id, user_id))
            row = cursor.fetchone()
            if not row:
                return None
            new_status = "FROZEN" if row["status"] == "ACTIVE" else "ACTIVE"
            cursor.execute("UPDATE virtual_cards SET status = ? WHERE id = ? AND user_id = ?", (new_status, card_id, user_id))
            conn.commit()
            return new_status

    def verify_card_pin(self, card_id: str, user_id: int, pin: str) -> bool:
        import hashlib
        pin_hash = hashlib.sha256(pin.encode()).hexdigest()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT pin_hash FROM virtual_cards WHERE id = ? AND user_id = ?", (card_id, user_id))
            row = cursor.fetchone()
            if not row:
                return False
            return row["pin_hash"] == pin_hash

    # --- Voucher / Recharge Code Redemption ---
    def redeem_voucher(self, code: str, user_id: int) -> Dict[str, Any]:
        clean_code = code.strip().upper()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM recharge_vouchers WHERE UPPER(code) = ?", (clean_code,))
            row = cursor.fetchone()
            if not row:
                return {"success": False, "error": "Invalid recharge voucher code."}
            if row["is_redeemed"]:
                return {"success": False, "error": f"Voucher code has already been redeemed on {row['redeemed_at']}."}
            
            amount = row["amount"]
            curr = row["currency"]
            # Mark redeemed
            cursor.execute("""
            UPDATE recharge_vouchers 
            SET is_redeemed = 1, redeemed_by = ?, redeemed_at = datetime('now')
            WHERE UPPER(code) = ?
            """, (user_id, clean_code))
            conn.commit()

        # Credit the user's wallet
        wallet = self.deposit_to_wallet(user_id, amount, curr)
        return {
            "success": True,
            "code": clean_code,
            "amount": amount,
            "currency": curr,
            "new_balance": wallet["usd_balance"] if curr == "USD" else wallet["zwg_balance"],
            "message": f"Successfully redeemed voucher {clean_code} for {curr} {amount:.2f}."
        }

storage_service = StorageService()
