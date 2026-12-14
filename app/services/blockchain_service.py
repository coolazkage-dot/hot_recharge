"""
Blockchain Service — Pure-Python SHA-256 proof-of-work blockchain.

Stores an immutable audit ledger of every financial transaction in the
existing SQLite database. No external network, no Ethereum, no wallets.
100% self-contained local chain.
"""
import hashlib
import logging
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Optional

from app.config import config
from app.models.block import Block

logger = logging.getLogger(__name__)

DIFFICULTY = 2          # hash must start with this many leading zeros
DIFFICULTY_PREFIX = "0" * DIFFICULTY


def _sha256(text: str) -> str:
    """Return lowercase hex SHA-256 digest of *text* (UTF-8 encoded)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _compute_block_hash(index: int, timestamp: str, transaction_id: str,
                        previous_hash: str, nonce: int) -> str:
    """Canonical hash formula: sha256(index|timestamp|tx_id|prev_hash|nonce)."""
    raw = f"{index}{timestamp}{transaction_id}{previous_hash}{nonce}"
    return _sha256(raw)


def _mine(index: int, timestamp: str, transaction_id: str,
          previous_hash: str) -> tuple[int, str]:
    """Proof-of-work: increment nonce until hash starts with DIFFICULTY_PREFIX."""
    nonce = 0
    while True:
        candidate = _compute_block_hash(index, timestamp, transaction_id,
                                        previous_hash, nonce)
        if candidate.startswith(DIFFICULTY_PREFIX):
            return nonce, candidate
        nonce += 1


class BlockchainService:
    """
    Lightweight local blockchain backed by SQLite.
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        self._db_path = db_path or config.DATABASE_PATH
        self._lock = threading.Lock()
        self._init_db()

    def reconfigure(self, db_path: str) -> None:
        with self._lock:
            self._db_path = db_path
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    def _init_db(self) -> None:
        """Create the blockchain table and seed the genesis block if needed."""
        create_sql = """
        CREATE TABLE IF NOT EXISTS blockchain (
            block_index     INTEGER PRIMARY KEY,
            timestamp       TEXT    NOT NULL,
            transaction_id  TEXT    NOT NULL,
            transaction_type TEXT   NOT NULL,
            recipient       TEXT    NOT NULL,
            amount          REAL    NOT NULL,
            currency        TEXT    NOT NULL,
            previous_hash   TEXT    NOT NULL,
            hash            TEXT    NOT NULL,
            nonce           INTEGER NOT NULL,
            miner_note      TEXT    DEFAULT 'HOT Recharge Chain v1',
            user_id         INTEGER
        )
        """
        with self._connect() as conn:
            conn.execute(create_sql)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(blockchain)").fetchall()}
            if "user_id" not in cols:
                conn.execute("ALTER TABLE blockchain ADD COLUMN user_id INTEGER")
            conn.commit()

            count = conn.execute("SELECT COUNT(*) FROM blockchain").fetchone()[0]
            if count == 0:
                self._insert_genesis(conn)

    def _insert_genesis(self, conn: sqlite3.Connection) -> None:
        genesis_hash = _sha256("GENESIS_BLOCK_HOT_RECHARGE_2026")
        timestamp = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO blockchain
                (block_index, timestamp, transaction_id, transaction_type,
                 recipient, amount, currency, previous_hash, hash, nonce, miner_note, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                0,
                timestamp,
                "GENESIS",
                "GENESIS",
                "HOT-RECHARGE",
                0.0,
                "USD",
                "0" * 64,
                genesis_hash,
                0,
                "HOT Recharge Chain v1",
                None,
            ),
        )
        conn.commit()
        logger.info("Genesis block inserted: %s", genesis_hash)

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        if "recipient" in d and "recipient_hash" not in d:
            d["recipient_hash"] = d["recipient"]
        return d

    def get_chain(self, user_id: Optional[int] = None) -> list[dict]:
        """Return blocks ordered by index (oldest first), optionally filtered for a user + genesis."""
        with self._connect() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM blockchain WHERE user_id = ? OR block_index = 0 ORDER BY block_index ASC",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM blockchain ORDER BY block_index ASC").fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_latest_block(self) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM blockchain ORDER BY block_index DESC LIMIT 1").fetchone()
        if row is None:
            raise RuntimeError("Blockchain is empty — genesis block missing.")
        return self._row_to_dict(row)

    def get_block_by_index(self, index: int) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM blockchain WHERE block_index = ?", (index,)).fetchone()
        return self._row_to_dict(row) if row else None

    def add_transaction_block(
        self,
        transaction_id: str,
        tx_type: str,
        recipient: str,
        amount: float,
        currency: str,
        user_id: Optional[int] = None,
    ) -> Block:
        with self._lock:
            latest = self.get_latest_block()
            new_index = latest["block_index"] + 1
            previous_hash = latest["hash"]
            timestamp = datetime.now(timezone.utc).isoformat()

            recipient_hash = _sha256(recipient) if recipient and recipient != "HOT-RECHARGE" else "GENESIS"
            nonce, block_hash = _mine(new_index, timestamp, transaction_id, previous_hash)

            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO blockchain
                        (block_index, timestamp, transaction_id, transaction_type,
                         recipient, amount, currency, previous_hash, hash, nonce, miner_note, user_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_index,
                        timestamp,
                        transaction_id,
                        tx_type,
                        recipient_hash,
                        amount,
                        currency,
                        previous_hash,
                        block_hash,
                        nonce,
                        "HOT Recharge Chain v1",
                        user_id,
                    ),
                )
                conn.commit()

            logger.info("Block #%d mined (nonce=%d, hash=%s...)", new_index, nonce, block_hash[:12])
            return Block(
                index=new_index,
                timestamp=timestamp,
                transaction_id=transaction_id,
                transaction_type=tx_type,
                recipient_hash=recipient_hash,
                amount=amount,
                currency=currency,
                previous_hash=previous_hash,
                hash=block_hash,
                nonce=nonce,
            )

    def validate_chain(self) -> dict:
        chain = self.get_chain()
        issues: list[str] = []

        for i, block in enumerate(chain):
            idx = block["block_index"]
            if idx == 0:
                expected_hash = _sha256("GENESIS_BLOCK_HOT_RECHARGE_2026")
            else:
                expected_hash = _compute_block_hash(
                    idx,
                    block["timestamp"],
                    block["transaction_id"],
                    block["previous_hash"],
                    block["nonce"],
                )

            if block["hash"] != expected_hash:
                issues.append(
                    f"Block #{idx}: stored hash {block['hash'][:12]}... "
                    f"does not match recomputed hash {expected_hash[:12]}..."
                )

            if i > 0:
                expected_prev = chain[i - 1]["hash"]
                if block["previous_hash"] != expected_prev:
                    issues.append(
                        f"Block #{idx}: previous_hash {block['previous_hash'][:12]}... "
                        f"does not match block #{chain[i-1]['block_index']} "
                        f"hash {expected_prev[:12]}..."
                    )

        return {
            "valid": len(issues) == 0,
            "block_count": len(chain),
            "issues": issues,
        }


blockchain_service = BlockchainService()
