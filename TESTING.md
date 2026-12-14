# Testing & Quality Assurance Guide
**App Identifier:** `HOT-123456789-1.0`  
**Submission:** Anonymous (`HOT-123456789-1.0`)  

---

## 1. Test Suites

The automated test suite under `tests/` covers cryptography, architecture, offline queuing, USSD/SMS fallback, authentication, authorization, financial integrity, Safe Dial PIN controls, and UI theme/SPA serving:

| Test File | Coverage |
| :--- | :--- |
| [test_auth_and_security.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_auth_and_security.py) | Unauthenticated redirects (`302`) and `401` rejections, registration/login/logout lifecycle, duplicate username/email checks, wallet isolation, voucher double-spend prevention, virtual card PIN/freeze, blockchain auth + ownership + PII hashing. |
| [test_security_hardening_and_ui.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_security_hardening_and_ui.py) | `/health` & HTTP security headers, CSRF origin check (`403`), oversized payload (`413`), `extra="forbid"` mass-assignment protection (`422`), negative/max amount rejection, idempotency deduplication, Safe Dial PIN set/change/lockout, biometric persistence, card ownership isolation, password-change session revocation, login rate limiting (`429`), Light/Dark FOUC script, and `/app` SPA serving. |
| [test_crypto.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_crypto.py) | AES-256-GCM encryption/decryption and `InvalidTag` tamper detection. |
| [test_hot_v3_api.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_hot_v3_api.py) | Embedded HOT v3 API (`/api/v3/stock/balance`, `/recharge/airtime`, `/zesa/lookup`, `/zesa/purchase`). |
| [test_mvvm_architecture.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_mvvm_architecture.py) | Carrier auto-detection, ZESA ViewModel validation, Dashboard ViewModel stock queries. |
| [test_offline_queue.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_offline_queue.py) | AES-256-GCM offline queue encryption and persistence. |
| [test_ussd_sms_fallback.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_ussd_sms_fallback.py) | USSD shortcode and SMS gateway fallback string formatting. |
| [test_wallpapers.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/tests/test_wallpapers.py) | Procedural SVG wallpaper catalog integrity and base64 data URI generation. |

---

## 2. Running Verification Commands

```bash
# Full backend & integration test suite
python run_tests.py

# Memory & initialization latency benchmark (< 2 GB RAM check)
python benchmark_memory.py

# Frontend linter & production Vite bundle
cd frontend
npm run lint
npm run build
```

---

## 3. Manual UI Verification Checklist (Light/Dark, Safe Dial, Glass Shatter)

1. **Light / Dark Mode:** Toggle ☀️/🌙 in the header on `/login`, `/`, and `/app`; refresh the page and navigate across tabs to confirm preference persistence in `localStorage` (`hot_theme`) with zero white/dark flash on load.
2. **Safe Dial:** Navigate to Security (`/app/security` or Security tab on `/`). Dial 4 digits using mouse/touch drag, digit clicks, and keyboard arrows/`0–9`/`Enter`; verify validation errors on mismatched confirmation and wrong `current_pin`, and verify 5-attempt lockout on `/api/app/security/verify-pin`.
3. **Glass Shatter:** Purchase a ZESA token, redeem a voucher, create/unlock a virtual card, or update the App PIN to observe the shatter animation; toggle OS `prefers-reduced-motion: reduce` to confirm animations are suppressed.
