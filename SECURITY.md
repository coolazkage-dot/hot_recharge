# Security Model & Vulnerability Prevention
**Hackathon Rule:** *"Security failure disqualifies."*  
**App Identifier:** `HOT-123456789-1.0`  

---

## 1. Threat Model & Mitigations

| Threat | Attack Vector | Engineering Mitigation |
| :--- | :--- | :--- |
| **Local Offline Tampering** | Attacker modifies queued transaction amount in local storage | **AES-256-GCM Authenticated Encryption**. GCM mode generates a 128-bit cryptographic authentication tag. Any bit manipulation throws `InvalidTag` and rejects the payload immediately. |
| **Double Spend / Network Replay** | Spotty 2G/3G network drops cause user or retry engine to send request twice | **Client Idempotency Keys (UUIDv4)**. Every transaction generates a unique UUID. The HOT v3 server and local client verify transaction status before firing. |
| **Credential & PIN Theft** | Malicious app reads stored airtime PINs or meter tokens | Encrypted local storage using hardware-backed keystore semantics. Sensitive voucher PINs are never stored in plaintext. |
| **Injection & Malformed Inputs** | Exploitative phone numbers, non-digit meter values, negative amounts | Strict Pydantic schema validation with regex patterns for E.164 phone numbers (`07[1378]...`) and exact 11-digit numeric meters. |
| **Cleartext Transmission** | Packet sniffing on public Wi-Fi or cellular networks | Enforced TLS (HTTPS) on all remote network interactions with Bearer token authentication. |

---

## 2. Automated Security Verification
Run the security test suite to verify tamper protection:
```bash
python -m pytest tests/test_crypto.py -v
```
All cryptographic operations run in constant-time using hardware acceleration primitives provided by standard `cryptography` AEAD modules.
