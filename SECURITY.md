# Security Model & Vulnerability Prevention
**App Identifier:** `HOT-123456789-1.0`  
**Submission:** Anonymous (`HOT-123456789-1.0`)  

---

## 1. Security Architecture & Mitigations (OWASP Top 10 Alignment)

| Area | Controls Implemented | Verification Source |
| :--- | :--- | :--- |
| **Authentication & Sessions** | `bcrypt` password hashing; HTTP-only, `SameSite=Lax` signed session cookies (`itsdangerous.TimestampSigner`); server-side session revocation (`jti` table); full session rotation on password change. | [auth_service.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/services/auth_service.py), [auth_view.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/views/auth_view.py) |
| **Access Control & Ownership** | `Depends(require_auth)` authenticates protected routes prior to body parsing; all wallet, card, transaction, offline queue, saved meter, and blockchain block queries filter by `user_id`. | [web_mobile_view.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/views/web_mobile_view.py), [blockchain_view.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/views/blockchain_view.py) |
| **Financial Integrity** | Exact 2-decimal `Decimal` parsing (`to_money_decimal`); `BEGIN IMMEDIATE` atomic SQLite debits/credits preventing negative balances or race conditions; UUID `idempotency_key` deduplication; simulated deposits blocked when `HOT_SIMULATED_MODE=false`. | [storage_service.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/services/storage_service.py) |
| **Cryptography & Secrets** | AES-256-GCM authenticated encryption (`CryptoService`) for offline queue payloads and card PAN/CVV fields; `bcrypt` hashing for app & card PINs; secrets loaded from env (dev-only `.local_*` fallback in `data/`, excluded from packaging & git; production fails fast if env vars are missing). | [crypto_service.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/services/crypto_service.py), [config.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/config.py) |
| **Input Validation & XSS** | Strict Pydantic schemas with `ConfigDict(extra="forbid")` rejecting mass-assignment; regex checks for phones, 11-digit meters, and 4-digit PINs; `escapeHtml()` output encoding in Classic UI; React JSX auto-escaping in SPA. | [web_mobile_view.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/views/web_mobile_view.py), [app.js](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/static/js/app.js) |
| **CSRF, Headers & Rate Limiting** | Origin verification on state-changing requests; `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, and conditional HSTS; 1 MB body limit (`413`); sliding-window rate limiter on login, registration, PIN, voucher, and recharge routes. | [run_app.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/run_app.py), [rate_limiter.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/services/rate_limiter.py) |
| **Safe Dial & Card PIN Lockout** | 5 consecutive failed PIN checks trigger a 5-minute account PIN lockout; PIN values are never stored in browser storage or logged in `audit_logs`. | [storage_service.py](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/app/services/storage_service.py) |

---

## 2. Known Limitations & Hardening Notes

1. **In-Memory Rate Limiter & Connectivity Toggle:** `SlidingWindowRateLimiter` and `_USER_ONLINE_STATE` are stored in process memory; multi-worker deployments should back these with Redis.
2. **Simulated Provider Mode:** The embedded `/api/v3` server (`mock_hot_server.py`) simulates telecom/ZESA provider responses. Before connecting live carrier APIs, replace `HotV3ApiClient` endpoints with verified production credentials and set `HOT_SIMULATED_MODE=false`.
3. **Inline Script CSP:** `Content-Security-Policy` currently allows `'unsafe-inline'` for `script-src` and `style-src` to support the FOUC-prevention theme head script and Classic Shell inline handlers; migrating to CSP nonces is planned for post-competition hardening.
