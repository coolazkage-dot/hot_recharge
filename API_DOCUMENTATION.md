# API Documentation
**App Identifier:** `HOT-123456789-1.0`  
**Base URL:** `http://127.0.0.1:8000` (local)  

> [!NOTE]
> Interactive OpenAPI documentation is available at `/docs` and `/redoc` when `EXPOSE_API_DOCS=true` (disabled by default in production via `render.yaml`).

---

## 1. System & Health

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Returns service health, environment, `simulated_provider_mode`, and SQLite connectivity (`200` healthy / `503` degraded). |

---

## 2. Authentication (`/api/auth/*`)

All request payloads reject unknown fields (`extra="forbid"`). Authenticated sessions use HTTP-only `hot_session` cookies.

| Method | Endpoint | Auth | Request / Behavior |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | `{ full_name, username, email, password, confirm_password }`. Creates user & isolated wallet, sets `hot_session` cookie. Rate-limited. |
| `POST` | `/api/auth/login` | Public | `{ username, password }`. Verifies `bcrypt` hash, issues `hot_session` cookie. Rate-limited. |
| `POST` | `/api/auth/logout` | Cookie | Revokes server-side `jti` session and clears cookie. |
| `GET` | `/api/auth/me` | Required | Returns current user identity (`id`, `full_name`, `username`, `email`, `role`, `created_at`). |
| `GET` | `/api/auth/profile` | Required | Returns user identity, wallet balances, `has_pin`, `biometric_enabled`, and `simulated_mode`. |
| `POST` | `/api/auth/change-password` | Required | `{ current_password, new_password, confirm_password }`. Revokes all prior sessions and rotates cookie. |
| `POST` | `/api/auth/request-reset` | Public | `{ email }`. Non-enumerating generic response (requires SMTP integration for live delivery). |

---

## 3. Wallet, Recharge, ZESA & Offline Queue (`/api/app/*`)

All endpoints under `/api/app/*` require a valid authenticated `hot_session` cookie (`401 Unauthorized` otherwise).

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/app/balances` | Returns user wallet USD/ZWG balances and simulated provider stock balances. |
| `GET` | `/api/app/wallet/balance` | Returns authenticated user's isolated USD & ZWG balances. |
| `POST` | `/api/app/wallet/deposit` | `{ amount, currency }`. Sandbox-only credit (`403` when `HOT_SIMULATED_MODE=false`). |
| `GET` | `/api/app/wallet/tokens` | Returns user's purchased ZESA tokens and airtime voucher PINs. |
| `GET` | `/api/app/bundles` | Lists available data/voice bundles catalog. |
| `POST` | `/api/app/recharge/airtime` | `{ phone_number, amount, currency, idempotency_key? }`. Atomic debit + recharge or encrypted offline queue + USSD/SMS fallback. |
| `POST` | `/api/app/recharge/bundle` | `{ phone_number, bundle_id, currency, idempotency_key? }`. Bundle purchase with offline fallback. |
| `POST` | `/api/app/recharge/redeem-code` | `{ code }`. Atomic single-use voucher redemption. |
| `GET` | `/api/app/zesa/lookup/{meter_number}` | Validates 11-digit meter and returns customer details (simulated ZETDC). |
| `POST` | `/api/app/zesa/purchase` | `{ meter_number, amount, currency, customer_phone?, idempotency_key? }`. Generates 20-digit token, saves meter, mines audit block. |
| `GET` | `/api/app/zesa/saved-meters` | Lists user's bookmarked ZESA meters. |
| `GET` | `/api/app/transactions` | Lists user's transaction history. |
| `POST` | `/api/app/connectivity?online=true\|false` | Toggles simulated online/offline mode and auto-syncs user's offline queue when online. |
| `POST` | `/api/app/offline/sync` | Manually triggers AES-256-GCM offline queue processing for the authenticated user. |

---

## 4. Virtual Cards, Safe Dial Security & Wallpapers

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/app/cards` | Lists user's virtual cards with masked card numbers & `***` CVV. |
| `POST` | `/api/app/cards/create` | `{ pin }`. Creates a new encrypted virtual Visa card (limit 10 per user). |
| `POST` | `/api/app/cards/{card_id}/toggle-status` | Toggles `ACTIVE` / `FROZEN` status (ownership verified). |
| `POST` | `/api/app/cards/{card_id}/verify-pin` | `{ pin }`. Verifies card PIN (rate-limited) and returns decrypted number & CVV. |
| `GET` | `/api/app/security/status` | Returns `{ has_pin, biometric_enabled, recent_audit_events }`. |
| `POST` | `/api/app/security/set-pin` | `{ pin, current_pin? }`. Sets initial 4-digit App PIN or updates with verified `current_pin`. |
| `POST` | `/api/app/security/verify-pin` | `{ pin }`. Verifies App PIN with 5-attempt lockout protection. |
| `POST` | `/api/app/security/biometric` | `{ enabled }`. Persists biometric prompt preference. |
| `GET` | `/api/app/wallpapers` | Lists procedural SVG wallpapers. |
| `POST` | `/api/app/wallpapers/{wp_id}/theme` | Returns base64 SVG data URI for the selected wallpaper. |

---

## 5. Cryptographic Audit Chain (`/api/app/blockchain/*`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/app/blockchain/chain` | Returns Genesis block + authenticated user's mined transaction blocks. |
| `GET` | `/api/app/blockchain/verify` | Validates SHA-256 linkage and proof-of-work across the ledger. |
| `GET` | `/api/app/blockchain/latest` | Returns the latest block visible to the user. |
| `GET` | `/api/app/blockchain/block/{index}` | Returns block `#index` if Genesis or owned by the user (`403` otherwise). |
