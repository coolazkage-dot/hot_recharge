# Testing & Quality Assurance Guide
**App Identifier:** `HOT-123456789-1.0`

---

## 1. Test Suites

The automated test suite under `tests/` covers cryptography, MVVM architecture, HOT v3 client reliability & reconciliation, offline queuing, USSD/SMS fallback, authentication (web cookies + mobile Bearer), payments, encrypted virtual card PANs, Safe Dial PIN controls, and UI theme/SPA serving:

| Test File | Coverage |
| :--- | :--- |
| [test_auth_and_security.py](tests/test_auth_and_security.py) | Unauthenticated redirects (`302`) and `401` rejections, registration/login/logout lifecycle, duplicate checks, wallet isolation, voucher double-spend prevention, virtual card PIN/freeze, blockchain auth + ownership + PII hashing. |
| [test_security_hardening_and_ui.py](tests/test_security_hardening_and_ui.py) | `/health` & HTTP security headers, CSRF origin check (`403`), oversized payload (`413`), `extra="forbid"` protection (`422`), negative/max amount rejection, idempotency deduplication, Safe Dial PIN set/change/lockout, biometric persistence, card ownership isolation, password-change session revocation, login rate limiting (`429`), FOUC script, and `/app` SPA serving. |
| [test_payments_and_mobile_auth.py](tests/test_payments_and_mobile_auth.py) | Mobile `Authorization: Bearer` auth + revocation, rejection of bare integer tokens, Capacitor origins, bill & merchant payments + idempotency, encrypted virtual card PAN at rest, and `X-Forwarded-For` rate-limit spoofing resistance. |
| [test_hot_client_and_reconciliation.py](tests/test_hot_client_and_reconciliation.py) | Retries/backoff, failure classification (`Rejected`/`Unavailable`/`Ambiguous`), `UNCONFIRMED` status & compare-and-set reconciliation, and no silent mock fallback in live mode. |
| [test_crypto.py](tests/test_crypto.py) | AES-256-GCM encryption/decryption and `InvalidTag` tamper detection. |
| [test_hot_v3_api.py](tests/test_hot_v3_api.py) | Embedded HOT v3 API (`/api/v3/stock/balance`, `/recharge/airtime`, `/zesa/lookup`, `/zesa/purchase`). |
| [test_mvvm_architecture.py](tests/test_mvvm_architecture.py) | Carrier auto-detection, ZESA ViewModel validation, Dashboard ViewModel stock queries. |
| [test_offline_queue.py](tests/test_offline_queue.py) | AES-256-GCM offline queue encryption and persistence. |
| [test_ussd_sms_fallback.py](tests/test_ussd_sms_fallback.py) | USSD shortcode and SMS gateway fallback string formatting. |
| [test_wallpapers.py](tests/test_wallpapers.py) | Procedural SVG wallpaper catalog integrity and base64 data URI generation. |

---

## 2. Running Verification Commands

```bash
# Full backend & integration test suite
python run_tests.py

# Memory & initialization latency benchmark
python benchmark_memory.py

# Frontend linter & production Vite bundles (web + mobile)
cd frontend
npm run lint
npm run build
npm run build -- --mode mobile
```
