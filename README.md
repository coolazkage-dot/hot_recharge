# HOT Recharge Mobile App — CSZ Competition Edition
**Submission Identifier:** `HOT-123456789-1.0`  
**App Identifier:** `HOT-123456789-1.0`  
**Motto:** *"Your Code. The Next Recharge."*  
**Organized by:** Computer Society of Zimbabwe (CSZ) & Powered by HOT Recharge  

---

## 🌟 Executive Summary

HOT Recharge Mobile is a hardened, dual-interface (**Classic Mobile Shell** at `/` and **React SPA** at `/app`) fintech & utility recharge platform built on FastAPI, SQLite, and React. It enables Zimbabwean consumers and agents to purchase multi-carrier airtime, data bundles, and prepaid ZESA electricity tokens, manage virtual payment cards, queue transactions offline with AES-256-GCM encryption, and verify ledger records against a local SHA-256 tamper-evident audit chain.

> [!IMPORTANT]
> **Demonstration / Sandbox Mode Notice:** When `HOT_SIMULATED_MODE=true` (default for local development and evaluation), telecom recharges, ZESA token generation, virtual card issuance, and self-service wallet deposits run against the embedded `mock_hot_server.py` (`/api/v3`). They do **not** execute live MNO/ZETDC transfers or real monetary movements.

---

## 🎯 Problem, Solution & Target Users

- **Problem:** Mobile recharge and electricity token apps in emerging markets must operate reliably under intermittent 2G/3G connectivity, low-RAM Android hardware (< 2 GB RAM), and strict financial integrity requirements—including the *"Zero-Data Paradox"* (needing to buy data when you already have none).
- **Solution:** A lightweight MVVM FastAPI backend paired with an AES-256-GCM encrypted offline queue, USSD/SMS fallback generator, atomic Decimal-validated SQLite wallet transactions, idempotency deduplication, and an accessible mobile-first UI (both Classic Shell and React SPA).
- **Target Users:** Everyday mobile & prepaid electricity consumers in Zimbabwe, informal airtime/ZESA resellers, and competition judges evaluating security, reliability, and UX.

---

## 🏆 Core Features

1. **Authentication & Account Security (`app/services/auth_service.py`, `app/views/auth_view.py`)**
   - `bcrypt` password hashing, HTTP-only `itsdangerous` signed session cookies with server-side `jti` revocation in SQLite, sliding-window rate limiting, and non-enumerating password reset endpoint.
2. **Multi-Carrier Airtime, Bundles & ZESA Prepaid Electricity (`app/viewmodels/`)**
   - Carrier detection (`077/078` Econet, `071` NetOne, `073` Telecel), 11-digit ZESA meter verification, 20-digit token formatting, 1-tap copy, and WhatsApp receipt sharing.
3. **Atomic User-Scoped Wallets & Idempotency (`app/services/storage_service.py`)**
   - `BEGIN IMMEDIATE` SQLite wallet debits/credits using `Decimal` arithmetic (`to_money_decimal`), per-user wallet/transaction/card isolation, and UUID `idempotency_key` deduplication.
4. **Zero-Data Paradox Solver & Encrypted Offline Queue (`app/services/offline_queue_service.py`, `app/services/ussd_sms_bridge.py`)**
   - AES-256-GCM payload encryption stored in `offline_queue` with idempotency checks on reconnect, plus USSD dial strings and SMS fallback generation.
5. **Virtual Payment Cards & Safe Dial Security PIN (`frontend/src/components/Security/SafeDial.jsx`)**
   - Encrypted card PAN/CVV storage, `bcrypt`-hashed card/app PINs with 5-attempt lockout, and an accessible circular **Safe Dial** UI supporting mouse/touch drag, click, and full keyboard navigation.
6. **Light / Dark Theme & Glass Shatter Feedback (`frontend/src/context/ThemeContext.jsx`, `frontend/src/components/Effects/GlassShatter.jsx`)**
   - FOUC-free Light/Dark theme switching persisted in `localStorage` with OS preference detection, plus GPU-friendly **Glass Shatter** feedback on successful milestones (respecting `prefers-reduced-motion`).
7. **Cryptographic Audit Ledger & Procedural SVG Wallpapers (`app/services/blockchain_service.py`, `app/viewmodels/wallpaper_viewmodel.py`)**
   - Authenticated SHA-256 proof-of-work audit chain with hashed recipient PII, plus < 3 KB procedural SVG wallpapers.

---

## 🚀 Quick Start Guide

### Prerequisites
- Python 3.10+ (tested on Python 3.14.3)
- Node.js 20+ (only if rebuilding the React SPA in `frontend/`)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Application
```bash
python run_app.py
```
- **Classic Mobile Shell:** `http://127.0.0.1:8000/`
- **React SPA:** `http://127.0.0.1:8000/app`
- **Health Check:** `http://127.0.0.1:8000/health`

### 3. Rebuild the React SPA (Optional)
```bash
cd frontend
npm install
npm run lint
npm run build
```

### 4. Run Automated Tests & Memory Benchmark
```bash
python run_tests.py
python benchmark_memory.py
```

---

## 📋 Official Competition Guidelines (Placeholder)

> [!NOTE]
> The official CSZ / HOT Recharge competition judging rubric and submission guidelines have not yet been received. Once provided, official scoring criteria, integration requirements, and verification steps will be incorporated here.

---

## ⚖️ License & Notices
Built with open-source libraries under permissive licenses. See [THIRD_PARTY_NOTICES.md](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/THIRD_PARTY_NOTICES.md).
