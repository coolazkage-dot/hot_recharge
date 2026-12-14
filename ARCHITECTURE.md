# Architecture & Engineering Design Document
**App Identifier:** `HOT-123456789-1.0`  
**Submission:** Anonymous (`APP_IDENTIFIER` configurable via environment)  

---

## 0. Anonymous Judging Configuration (`APP_IDENTIFIER`)

The judging identifier (`HOT-<ACCOUNT_ID>-1.0`) is configured in a single place via the `APP_IDENTIFIER` environment variable (or `HOT_ACCOUNT_ID`) in `app/config.py`. Setting `APP_IDENTIFIER=HOT-<ACCOUNT_ID>-1.0` (or `APP_IDENTIFIER=<ACCOUNT_ID>`) updates the API headers (`X-App-Identifier`), UI badges, benchmark output, build scripts (`build_all.sh` / `build_all.bat`), and submission zip filename (`package_submission.py`).

---

## 1. System Architecture (MVVM + Dual Frontend)

The backend strictly separates **Models**, **Services**, **ViewModels**, and **Views**:

- **Views (`app/views/`, `frontend/`, `static/`)**
  - `auth_view.py`: Authentication HTML views (`/login`, `/register`) and JSON auth APIs (`/api/auth/*`).
  - `web_mobile_view.py`: Classic Mobile Shell (`/`) and protected application APIs (`/api/app/*`).
  - `blockchain_view.py`: Authenticated read-only audit chain inspection (`/api/app/blockchain/*`).
  - `cli_view.py`: Interactive CLI simulator.
  - `frontend/`: React 19 + Vite SPA served at `/app` from `static/dist/`.
- **ViewModels (`app/viewmodels/`)**
  - Instantiated per-request in HTTP handlers to prevent shared mutable state across concurrent requests.
  - `DashboardViewModel`, `RechargeViewModel`, `ZesaViewModel`, `HistoryViewModel`, `TokenWalletViewModel`, `WallpaperViewModel`.
- **Services (`app/services/`)**
  - `storage_service.py`: SQLite WAL-mode engine with foreign keys, non-destructive schema migrations, atomic `BEGIN IMMEDIATE` wallet operations, `Decimal` validation, `bcrypt` PIN/password verification, and audit logging.
  - `auth_service.py`: `bcrypt` hashing and `itsdangerous.TimestampSigner` session tokens backed by SQLite `sessions` revocation.
  - `crypto_service.py`: AES-256-GCM AEAD encryption for offline queue items and sensitive virtual card fields.
  - `blockchain_service.py`: Local SHA-256 proof-of-work ledger (`DIFFICULTY = 2`) with thread-safe SQLite persistence and recipient PII hashing.
  - `offline_queue_service.py`: Encrypts, queues, and syncs offline transactions with idempotency verification.
  - `hot_v3_client.py` & `mock_hot_server.py`: HOT v3 REST client and thread-safe embedded simulated provider (`/api/v3`).
  - `rate_limiter.py`: Thread-safe in-memory sliding-window rate limiter.
- **Models (`app/models/`)**
  - Pydantic DTOs for `User`, `StockBalance`, `RechargeRequest/Response`, `ZesaCustomerLookup/Purchase`, `TransactionRecord`, `EncryptedQueueItem`, `Block`, `WallpaperItem`.

---

## 2. Database Architecture (`data/hot_recharge.db`)

SQLite is configured with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, and `PRAGMA busy_timeout=5000`.
Core tables and relationships:
- `users` (PK `id`, unique `username`, unique `email`, `password_hash`, `security_pin_hash`, `pin_failed_attempts`, `pin_locked_until`, `biometric_enabled`)
- `sessions` (PK `jti`, FK `user_id -> users.id ON DELETE CASCADE`, `revoked`, `expires_at`)
- `user_wallets` (PK `user_id -> users.id ON DELETE CASCADE`, `usd_balance`, `zwg_balance`)
- `transactions` (PK `id`, `user_id`, unique `idempotency_key`, `category`, `amount`, `currency`, `status`, `token_or_pin`, `is_offline`)
- `offline_queue` (PK `queue_id`, `user_id`, FK `transaction_id -> transactions.id ON DELETE CASCADE`, `idempotency_key`, `encrypted_payload`, `iv`, `tag`)
- `virtual_cards` (PK `id`, FK `user_id -> users.id ON DELETE CASCADE`, `card_number`, `cvv`, `pin_hash`, `status`)
- `saved_meters` (composite unique `(user_id, meter_number)`, `nickname`, `customer_name`)
- `recharge_vouchers` (PK `code`, `amount`, `currency`, `is_redeemed`, `redeemed_by`)
- `audit_logs` (PK `id`, `user_id`, `event_type`, `severity`, `details`, `ip_address`)
- `blockchain_ledger` (`block_index` unique, `user_id`, `transaction_id`, `recipient_hash`, `previous_hash`, `nonce`, `hash`)

Non-destructive migrations (`_ensure_column`) inspect `PRAGMA table_info(...)` before adding new columns so existing data is preserved.

---

## 3. Premium Interface Features

### A. Light / Dark Mode Switch
- **FOUC Prevention:** An inline `<script>` in `<head>` (both in `frontend/index.html`, `auth_view.py`, and `web_mobile_view.py`) reads `localStorage.getItem('hot_theme')` or falls back to `window.matchMedia('(prefers-color-scheme: dark)')` and sets `data-theme` on `<html>` before first paint.
- **State & Styling:** `ThemeContext.jsx` and `setupThemeToggle()` in `static/js/app.js` toggle CSS custom properties defined under `[data-theme="dark"]` and `[data-theme="light"]` across `global.css` and `mobile.css`.

### B. Safe Dial — Interactive Security Dial
- **Purpose:** Configures and updates the user's 4-digit App Security PIN (`SafeDial.jsx` on `/app/security` and `renderSafeDial()` in `static/js/app.js`).
- **Interactions:** Supports pointer/touch rotation around the dial ring, direct digit clicks, center `LOCK IN`, and full keyboard accessibility (`ArrowLeft`/`ArrowRight`/`ArrowUp`/`ArrowDown`, `0–9`, `Backspace`, `Enter`/`Space`).
- **Security Controls:** PINs are never stored in `localStorage` or logged; masked dots represent entered digits; changing an existing PIN requires dialing the current PIN first; verification is enforced server-side via `bcrypt` with a 5-attempt lockout (`PIN_MAX_FAILED_ATTEMPTS = 5`, `PIN_LOCKOUT_MINUTES = 5`) and endpoint rate limiting.

### C. Glass Shatter Visual Effect
- **Implementation:** `GlassShatter.jsx` and `triggerGlassShatter()` render 8 hardware-accelerated (`transform` + `opacity`) polygon glass shard elements and a subtle flash overlay.
- **Scope & Safety:** Triggered exclusively on positive completion milestones (ZESA token generation, voucher redemption, virtual card creation/unlock, App PIN save). Never triggered on navigation or failed financial actions, never blocks pointer events (`pointer-events: none`), and is disabled automatically under `@media (prefers-reduced-motion: reduce)` and `.low-ram` mode.

---

## 4. Android 7.0 (API 24) & <2GB RAM Compliance

- **Capacitor Android Wrapper (`frontend/android/`):** Configured with `minSdkVersion = 24` (`variables.gradle`), `es2015` JS target, `cssTarget: 'chrome51'`, and `@vitejs/plugin-legacy` (`Android >= 7`, `Chrome >= 51`).
- **Low-RAM Mode (`.low-ram`):** Automatically activates when `navigator.deviceMemory <= 2` (or `localStorage.hot_low_ram === 'true'`), disabling `backdrop-filter` and heavy animations.
- **Memory & Performance Benchmark (`python benchmark_memory.py`):**
  - Peak ViewModel allocation during init: **0.005 MB** (< 0.01% of 2,048 MB budget)
  - Cold startup latency: **2.46 ms** (< 500 ms target)
  - AES-256-GCM throughput: **~63,897 ops/sec** (1,000 encrypt/decrypt cycles in 0.016 s)
  - SQLite 50-transaction query latency: **1.39 ms**
