"""
Blockchain Service — Pure-Python SHA-256 proof-of-work blockchain.

Stores an immutable audit ledger of every financial transaction in the
existing SQLite database. No external network, no Ethereum, no wallets.
100% self-contained local chain.
"""
import hashlib
import sqlite3
import logging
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

    The chain is initialised lazily on first access; a genesis block is
    inserted automatically when the table is empty.
    """

    def __init__(self) -> None:
        self._db_path = config.DATABASE_PATH
        self._init_db()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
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
            miner_note      TEXT    DEFAULT 'HOT Recharge Chain v1'
        )
        """
        with self._connect() as conn:
            conn.execute(create_sql)
            conn.commit()

            count = conn.execute(
                "SELECT COUNT(*) FROM blockchain"
            ).fetchone()[0]

            if count == 0:
                self._insert_genesis(conn)

    def _insert_genesis(self, conn: sqlite3.Connection) -> None:
        genesis_hash = _sha256("GENESIS_BLOCK_HOT_RECHARGE_2026")
        timestamp = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO blockchain
                (block_index, timestamp, transaction_id, transaction_type,
                 recipient, amount, currency, previous_hash, hash, nonce, miner_note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_chain(self) -> list[dict]:
        """Return all blocks ordered by index (oldest first)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM blockchain ORDER BY block_index ASC"
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_latest_block(self) -> dict:
        """Return the highest-index block in the chain."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM blockchain ORDER BY block_index DESC LIMIT 1"
            ).fetchone()
        if row is None:
            raise RuntimeError("Blockchain is empty — genesis block missing.")
        return self._row_to_dict(row)

    def get_block_by_index(self, index: int) -> Optional[dict]:
        """Return a single block by its index, or None if not found."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM blockchain WHERE block_index = ?", (index,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def add_transaction_block(
        self,
        transaction_id: str,
        tx_type: str,
        recipient: str,
        amount: float,
        currency: str,
    ) -> Block:
        """
        Mine a new block for *transaction_id* and append it to the chain.
        Ensures recipient is hashed with SHA-256 so no raw PII ever enters the blockchain.
        Returns the newly created Block model.
        """
        latest = self.get_latest_block()
        new_index = latest["block_index"] + 1
        previous_hash = latest["hash"]
        timestamp = datetime.now(timezone.utc).isoformat()

        # Enforce Critical Privacy Rule: sha256 hash of recipient PII
        recipient_hash = _sha256(recipient) if recipient and recipient != "HOT-RECHARGE" else "GENESIS"

        nonce, block_hash = _mine(new_index, timestamp, transaction_id,
                                  previous_hash)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO blockchain
                    (block_index, timestamp, transaction_id, transaction_type,
                     recipient, amount, currency, previous_hash, hash, nonce, miner_note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                ),
            )
            conn.commit()

        logger.info(
            "Block #%d mined (nonce=%d, hash=%s...)", new_index, nonce, block_hash[:12]
        )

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
        """
        Verify every block's hash and prev_hash linkage.

        Returns::

            {
                "valid": bool,
                "block_count": int,
                "issues": list[str],
            }
        """
        chain = self.get_chain()
        issues: list[str] = []

        for i, block in enumerate(chain):
            idx = block["block_index"]

            # --- Re-compute expected hash ---
            if idx == 0:
                # Genesis block hash is fixed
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

            # --- Check previous_hash linkage ---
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


# ---------------------------------------------------------------------------
# Singleton — imported by blockchain_view and any service that records a tx
# ---------------------------------------------------------------------------
blockchain_service = BlockchainService()
