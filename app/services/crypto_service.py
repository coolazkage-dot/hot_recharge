"""
Cryptographic Service
Provides military-grade AES-256-GCM authenticated encryption for:
- Offline queue payloads
- Stored credentials & PIN vouchers
- Sensitive virtual card details (CVV)
"""

import base64
import hashlib
import json
import os
from typing import Any, Dict, Optional, Tuple
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.config import config


class CryptoService:
    def __init__(self, key: Optional[bytes] = None):
        raw_key = key if key is not None else config.STORAGE_ENCRYPTION_KEY
        if len(raw_key) == 32:
            self.key = raw_key
        else:
            # Cryptographic SHA-256 derivation ensures full 256-bit entropy distribution
            self.key = hashlib.sha256(raw_key).digest()
        self.aesgcm = AESGCM(self.key)

    def encrypt_payload(self, data: Dict[str, Any], aad: Optional[bytes] = None) -> Tuple[str, str, str]:
        """
        Encrypts a dictionary payload using AES-256-GCM.
        Returns: (ciphertext_b64, iv_b64, tag_b64)
        """
        json_bytes = json.dumps(data, separators=(",", ":")).encode("utf-8")
        nonce = os.urandom(12)  # 96-bit random nonce per GCM spec
        encrypted_raw = self.aesgcm.encrypt(nonce, json_bytes, aad)

        ciphertext = encrypted_raw[:-16]
        tag = encrypted_raw[-16:]

        return (
            base64.b64encode(ciphertext).decode("utf-8"),
            base64.b64encode(nonce).decode("utf-8"),
            base64.b64encode(tag).decode("utf-8"),
        )

    def decrypt_payload(
        self, ciphertext_b64: str, iv_b64: str, tag_b64: str, aad: Optional[bytes] = None
    ) -> Dict[str, Any]:
        """
        Decrypts an AES-256-GCM encrypted payload and verifies authenticity.
        Raises InvalidTag if tampered with.
        """
        ciphertext = base64.b64decode(ciphertext_b64)
        nonce = base64.b64decode(iv_b64)
        tag = base64.b64decode(tag_b64)

        combined = ciphertext + tag
        decrypted_bytes = self.aesgcm.decrypt(nonce, combined, aad)
        return json.loads(decrypted_bytes.decode("utf-8"))


crypto_service = CryptoService()
