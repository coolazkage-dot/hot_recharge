# HOT Recharge Mobile App — CSZ Competition Edition
**App Identifier:** `HOT-123456789-1.0` *(set `APP_IDENTIFIER` env var to your HOT AccountId before building/deploying)*  
**Motto:** *"Your Code. The Next Recharge."*  
**Organized by:** Computer Society of Zimbabwe (CSZ) & Powered by HOT Recharge  

---

## Executive Summary

HOT Recharge Mobile is a hardened, MVVM-structured fintech & utility recharge platform built with FastAPI, SQLite, React, and Capacitor Android (`minSdkVersion = 24`). It supports multi-carrier Zimbabwe airtime and data bundles, ZESA prepaid electricity tokens, utility/merchant bill payments, virtual payment cards, on-device + server-side AES-256-GCM encrypted offline queueing, USSD/SMS zero-data fallback, and a tamper-evident SHA-256 audit ledger.

> [!IMPORTANT]
> **Simulated vs. Live HOT v3 Mode:** When `HOT_SIMULATED_MODE=true` (default for local/demo evaluation), recharges, ZESA tokens, bill payments, and sandbox wallet deposits run against the embedded `mock_hot_server.py` (`/api/v3`). To connect live HOT Recharge v3, set `HOT_SIMULATED_MODE=false`, `HOT_API_BASE_URL=https://...`, `HOT_API_KEY=...`, and `APP_IDENTIFIER=HOT-<YOUR_ACCOUNT_ID>-1.0`.

---

## Core Capabilities

1. **Authentication & Dual Web/Mobile Sessions (`app/services/auth_service.py`, `app/views/auth_view.py`)**
   - `bcrypt` password hashing, signed `itsdangerous` session tokens verified against server-side SQLite `jti` revocation, HTTP-only cookies for web + `Authorization: Bearer` tokens for standalone Capacitor mobile, sliding-window rate limiting, and session rotation on password change.
2. **All Zimbabwe Networks, Bundles, ZESA & Bill Payments (`app/viewmodels/`)**
   - Carrier auto-detection (`077/078` Econet, `071` NetOne, `073` Telecel, `024/029/08677` TelOne), 11-digit ZESA meter lookup & 20-digit token formatting, and Bill & Merchant Payments (`City of Harare`, `ZINWA`, `TelOne`, `Nyaradzo`, `DStv`, `HOT Merchant Till`).
3. **Financial Integrity & Provider Reconciliation (`app/services/storage_service.py`, `app/services/reconciliation_service.py`)**
   - `BEGIN IMMEDIATE` atomic SQLite wallet debits/credits with `Decimal` arithmetic (`to_money_decimal`), UUID `idempotency_key` deduplication, and `UNCONFIRMED` transaction reconciliation on ambiguous provider timeouts/5xx responses.
4. **Zero-Data Paradox Solver: On-Device + Server Offline Queue (`frontend/src/services/offlineVault.js`, `app/services/offline_queue_service.py`, `app/services/ussd_sms_bridge.py`)**
   - AES-GCM encrypted queueing directly on the phone when offline (with automatic replay via idempotency keys on reconnect) plus clickable `tel:*188*...#` USSD and `sms:30303` fallback links.
5. **Encrypted Virtual Cards & Safe Dial PIN (`app/services/storage_service.py`, `frontend/src/components/Security/SafeDial.jsx`)**
   - AES-256-GCM encryption for both virtual card PAN (`encrypted_pan`) and CVV (`encrypted_cvv`), `bcrypt` PIN hashing with 5-attempt lockout, and an accessible Safe Dial UI.
6. **Tamper-Evident Audit Ledger & Lightweight UI (`app/services/blockchain_service.py`)**
   - SHA-256 proof-of-work audit chain with hashed PII, Light/Dark theme switching, and procedural SVG wallpapers.

---

## Quick Start

### 1. Run Locally (Python 3.10+)
```bash
pip install -r requirements.txt
python run_app.py
```
- **React SPA:** `http://127.0.0.1:8000/app`
- **Classic Mobile Shell:** `http://127.0.0.1:8000/`
- **Health Check:** `http://127.0.0.1:8000/health`

### 2. Deploy Backend (Docker / Render)
See [DEPLOYMENT.md](DEPLOYMENT.md) for Docker and `render.yaml` deployment instructions.

### 3. Build Web, Mobile & Android APK
Set your `APP_IDENTIFIER` and deployed backend URL (`VITE_API_BASE_URL`), then run:
```bash
export APP_IDENTIFIER=HOT-<YOUR_ACCOUNT_ID>-1.0
export VITE_API_BASE_URL=https://your-deployed-backend.onrender.com
./build_all.sh   # or build_all.bat on Windows
```
*(You can also configure the backend HTTPS URL at runtime from the Login screen in the standalone Android app.)*

### 4. Run Automated Tests & Memory Benchmark
```bash
python run_tests.py
python benchmark_memory.py
```

---

## Documentation & Notices
- [Submission Entry Guide](SUBMISSION_ENTRY_GUIDE.md)
- [Security Model](SECURITY.md)
- [Deployment Guide](DEPLOYMENT.md)
- [HOT v3 API Spec](HOT_V3_API_SPEC.md)
- [Test Accounts & Sample Inputs](TEST_ACCOUNTS.md)
- [Third-Party Notices](THIRD_PARTY_NOTICES.md)
