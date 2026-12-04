"""
Cryptographic Service
Provides military-grade AES-256-GCM authenticated encryption for:
- Offline queue payloads
- Stored credentials & PIN vouchers
- Sensitive meter data
"""

import os
import base64
import json
from typing import Tuple, Dict, Any
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.config import config

class CryptoService:
    def __init__(self, key: bytes = None):
        # 256-bit key (32 bytes)
        self.key = key or config.STORAGE_ENCRYPTION_KEY
        if len(self.key) != 32:
            # Derive or pad to exactly 32 bytes
            self.key = (self.key * 32)[:32]
        self.aesgcm = AESGCM(self.key)

    def encrypt_payload(self, data: Dict[str, Any]) -> Tuple[str, str, str]:
        """
        Encrypts a dictionary payload using AES-256-GCM.
        Returns: (ciphertext_b64, iv_b64, tag_b64)
        Note: AESGCM in cryptography appends the 16-byte tag to ciphertext.
        """
        json_bytes = json.dumps(data, separators=(",", ":")).encode("utf-8")
        # 96-bit nonce (12 bytes) recommended for GCM
        nonce = os.urandom(12)
        encrypted_raw = self.aesgcm.encrypt(nonce, json_bytes, None)
        
        # In python cryptography, encrypted_raw = ciphertext + tag (16 bytes)
        ciphertext = encrypted_raw[:-16]
        tag = encrypted_raw[-16:]

        return (
            base64.b64encode(ciphertext).decode("utf-8"),
            base64.b64encode(nonce).decode("utf-8"),
            base64.b64encode(tag).decode("utf-8"),
        )

    def decrypt_payload(self, ciphertext_b64: str, iv_b64: str, tag_b64: str) -> Dict[str, Any]:
        """
        Decrypts an AES-256-GCM encrypted payload and verifies authenticity.
        Raises InvalidTag if tampered with.
        """
        ciphertext = base64.b64decode(ciphertext_b64)
        nonce = base64.b64decode(iv_b64)
        tag = base64.b64decode(tag_b64)
        
        # Reconstruct full payload (ciphertext + tag) for AESGCM
        combined = ciphertext + tag
        decrypted_bytes = self.aesgcm.decrypt(nonce, combined, None)
        return json.loads(decrypted_bytes.decode("utf-8"))

crypto_service = CryptoService()
