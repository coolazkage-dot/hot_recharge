"""
Unit tests for Cryptography and Data Security
"""

import pytest
import base64
from cryptography.exceptions import InvalidTag
from app.services.crypto_service import CryptoService

def test_aes_256_gcm_encryption_decryption():
    service = CryptoService()
    test_payload = {
        "account_id": "HOT-123456789",
        "pin": "1234-5678-9012",
        "amount": 25.50
    }
    
    cipher_b64, iv_b64, tag_b64 = service.encrypt_payload(test_payload)
    assert cipher_b64 is not None
    assert iv_b64 is not None
    assert tag_b64 is not None
    
    decrypted = service.decrypt_payload(cipher_b64, iv_b64, tag_b64)
    assert decrypted == test_payload

def test_tampering_detection_disqualification_protection():
    """Security failure test: ensures corrupted or tampered payloads are rejected"""
    service = CryptoService()
    test_payload = {"sensitive_token": "4920-1123-9988-7766"}
    
    cipher_b64, iv_b64, tag_b64 = service.encrypt_payload(test_payload)
    
    # Tamper with the ciphertext
    raw_cipher = bytearray(base64.b64decode(cipher_b64))
    raw_cipher[0] ^= 0xFF
    tampered_cipher = base64.b64encode(raw_cipher).decode("utf-8")
    
    with pytest.raises(Exception):
        service.decrypt_payload(tampered_cipher, iv_b64, tag_b64)
