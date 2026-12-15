# Security Model & Vulnerability Prevention
**App Identifier:** `HOT-123456789-1.0`

---

## 1. Security Architecture & Mitigations

| Area | Controls Implemented | Source |
| :--- | :--- | :--- |
| **Authentication & Sessions** | `bcrypt` password hashing; signed `itsdangerous.TimestampSigner` tokens with mandatory `jti` checked against SQLite `sessions` table (no bare unrevocable integer tokens); HTTP-only `SameSite=Lax` cookies (web) + `Authorization: Bearer` (mobile); full session rotation on password change. | [auth_service.py](app/services/auth_service.py), [auth_view.py](app/views/auth_view.py) |
| **Access Control & Ownership** | `Depends(require_auth)` authenticates protected routes; all wallet, card, transaction, offline queue, saved meter, and blockchain queries scope by `user_id`. | [web_mobile_view.py](app/views/web_mobile_view.py), [blockchain_view.py](app/views/blockchain_view.py) |
| **Financial Integrity** | Exact 2-decimal `Decimal` parsing (`to_money_decimal`); `BEGIN IMMEDIATE` atomic SQLite debits/credits; UUID `idempotency_key` deduplication; `UNCONFIRMED` state with reconciliation before any timeout refund; demo deposits blocked when `HOT_SIMULATED_MODE=false`. | [storage_service.py](app/services/storage_service.py), [reconciliation_service.py](app/services/reconciliation_service.py) |
| **Cryptography & Secrets** | AES-256-GCM (`CryptoService`) for server offline queue payloads and virtual card PAN (`encrypted_pan`) + CVV (`encrypted_cvv`), with masked PANs stored in `card_number`; Web Crypto AES-GCM for on-device offline queue; `bcrypt` for app & card PINs; fail-fast production startup if env secrets are missing. | [crypto_service.py](app/services/crypto_service.py), [config.py](app/config.py), [offlineVault.js](frontend/src/services/offlineVault.js) |
| **Android Hardening** | `android:allowBackup="false"` and `android:usesCleartextTraffic="false"` in `AndroidManifest.xml`; HTTPS-only custom server validation in `client.js` (allowing `localhost`/`10.0.2.2` only for local dev). | [AndroidManifest.xml](frontend/android/app/src/main/AndroidManifest.xml), [client.js](frontend/src/api/client.js) |
| **Input Validation & XSS** | Pydantic `ConfigDict(extra="forbid")` schemas; regex validation for phones, 11-digit meters, and 4-digit PINs; `escapeHtml()` in Classic UI; React JSX escaping. | [web_mobile_view.py](app/views/web_mobile_view.py), [app.js](static/js/app.js) |
| **CSRF, Headers & Rate Limiting** | Origin verification on state-changing requests; `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, conditional HSTS; 1 MB payload limit; sliding-window rate limiter across login, registration, PIN, voucher, airtime, bundle, ZESA, and payment routes with proxy-header trust disabled unless `TRUST_PROXY_HEADERS=true`. | [run_app.py](run_app.py), [rate_limiter.py](app/services/rate_limiter.py) |
| **PIN Lockout & Resource Hygiene** | 5 consecutive failed PIN attempts trigger a 5-minute lockout; SQLite connections are closed deterministically via context manager after every operation. | [storage_service.py](app/services/storage_service.py) |

---

## 2. Deployment & Production Hardening Notes

1. **In-Memory Rate Limiter:** `SlidingWindowRateLimiter` and `_USER_ONLINE_STATE` are per-process; multi-worker deployments should run 1 worker with SQLite or move rate limiting to Redis.
2. **CSP Inline Allowance:** `Content-Security-Policy` allows `'unsafe-inline'` for `script-src`/`style-src` for the theme head script and Classic Shell handlers; migrating to CSP nonces is recommended before public app-store launch.
3. **Live Mode:** Set `HOT_SIMULATED_MODE=false`, `HOT_API_BASE_URL=https://...`, and `HOT_API_KEY=...` before connecting real accounts.
