"""
Blockchain Block Model

PRIVACY NOTE: The `recipient` field stores a SHA-256 hash of the recipient
identifier (phone number or meter number), NEVER the raw value. Sensitive
personal data (names, emails, PINs, tokens) must NEVER appear on the chain.
"""
from pydantic import BaseModel
from typing import Optional


class Block(BaseModel):
    index: int
    timestamp: str
    transaction_id: str          # links to transactions table (reference ID only)
    transaction_type: str        # AIRTIME | ZESA | BUNDLE | GENESIS
    recipient_hash: str          # sha256(phone/meter) — NEVER plaintext PII
    amount: float
    currency: str
    previous_hash: str
    hash: str
    nonce: int
    miner_note: str = "HOT Recharge Chain v1"
