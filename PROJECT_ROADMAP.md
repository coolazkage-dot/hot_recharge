# Project Roadmap
**App Identifier:** `HOT-123456789-1.0`  
**Submission:** Anonymous (`HOT-123456789-1.0`)  

---

## 1. Completed Milestones

- **Phase 1 — Baseline Audit & Architecture Preservation:** Mapped MVVM structure (`models`, `services`, `viewmodels`, `views`), Classic Mobile Shell (`/`), and React SPA (`/app`).
- **Phase 2 & 3 — Security Hardening & Financial Integrity:**
  - Enforced `Depends(require_auth)` before body parsing on protected `POST` routes and authentication on `/api/app/blockchain/*`.
  - Upgraded wallet operations to `BEGIN IMMEDIATE` atomic SQLite transactions with `Decimal` validation (`to_money_decimal`).
  - Added `bcrypt` PIN hashing with 5-attempt lockout, AES-256-GCM card/queue encryption, server-side `jti` session revocation, sliding-window rate limiting, strict `extra="forbid"` schemas, CSRF origin checks, and security headers.
- **Phase 4 & 5 — Functional & Premium UI Completion:**
  - Implemented FOUC-free **Light / Dark Mode** across Classic Shell and React SPA.
  - Built accessible **Safe Dial** PIN controller (`SafeDial.jsx` + `app.js`) backed by `/api/app/security/set-pin`.
  - Implemented reduced-motion-compliant **Glass Shatter** feedback on completion milestones.
  - Completed and rebuilt all React SPA pages (`Wallpapers.jsx`, `Security.jsx`, `VirtualCards.jsx`, `Wallet.jsx`, `BlockchainExplorer.jsx`, `History.jsx`).
- **Phase 6 — Automated Testing, Docker & Documentation:**
  - Expanded pytest suite (`tests/test_security_hardening_and_ui.py`), added multi-stage `Dockerfile` and `render.yaml`, and updated engineering documentation.

---

## 2. Official Competition Guidelines (Pending)

> [!NOTE]
> Official CSZ / HOT Recharge competition criteria have not yet been issued. Once published, requirements will be mapped here and verified prior to final submission.

---

## 3. Future Production Opportunities

1. **Live HOT v3 & Payment Gateway Integration:** Replace `mock_hot_server.py` calls with verified production HOT Recharge API credentials, EcoCash/OneMoney/Innbucks webhook verification, and `HOT_SIMULATED_MODE=false`.
2. **External Secret & Cache Infrastructure:** Back `SlidingWindowRateLimiter` and user connectivity state with Redis for multi-worker horizontal scaling, and integrate SMTP/SMS providers for password recovery.
3. **Android WebView / Capacitor Packaging:** Bundle the lightweight React SPA + local encrypted queue into a signed Android API 24+ APK for Round 2 store distribution.
4. **Strict Nonce-Based CSP:** Replace `'unsafe-inline'` in `Content-Security-Policy` with per-request nonces.
