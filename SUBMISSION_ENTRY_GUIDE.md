# CSZ Hackathon Official Submission Entry Guide
**Project Name:** HOT Recharge Mobile  
**App Identifier for Anonymous Judging:** `HOT-123456789-1.0` *(override via `APP_IDENTIFIER`)*  
**Submission Category:** Round 1 Proof of Concept  

---

## 1. Configuring Your Official AccountId (`APP_IDENTIFIER`)

Before building, deploying, or packaging, set `APP_IDENTIFIER` to your HOT Recharge AccountId issued by HOT Recharge:
```bash
export APP_IDENTIFIER=HOT-<YOUR_ACCOUNT_ID>-1.0
export VITE_API_BASE_URL=https://<YOUR_DEPLOYED_BACKEND>
```
`app/config.py`, `build_all.sh`, `build_all.bat`, `package_submission.py`, and the React SPA read `APP_IDENTIFIER` automatically.

---

## 2. Evaluation Checklist

| Requirement | Implementation Details |
| :--- | :--- |
| **Anonymous Identification** | Uses `APP_IDENTIFIER` across headers (`X-App-Identifier`), UI headers, build scripts, and submission packager. |
| **Android API 24 / < 2GB RAM** | Capacitor Android (`minSdkVersion = 24`), `es2015` + `@vitejs/plugin-legacy`, `allowBackup="false"`, `usesCleartextTraffic="false"`. |
| **MVVM Architecture** | Strict separation in `app/models`, `app/views`, `app/viewmodels`, `app/services`. |
| **HOT v3 API Integration** | Auth, stock balances, airtime, bundles, ZESA lookup/purchase, bill/merchant payments, and `/transactions/check/{idempotency_key}`. |
| **All Networks & Services** | Econet, NetOne, Telecel, TelOne auto-detect; ZESA tokens; Bill & Merchant Payments (`Pay` tab). |
| **All Stock Balances** | Personal Wallet (USD/ZWG) and HOT v3 Provider Stock Balances displayed in `Wallet.jsx`. |
| **Token, PIN & Status History** | `SUCCESS`/`FAILED`/`OFFLINE_QUEUED`/`UNCONFIRMED` badges, failure reasons, 20-digit ZESA tokens, airtime PINs, and payment receipts. |
| **Security & Tamper Proof** | AES-256-GCM encryption for offline queue + virtual card PAN/CVV; `bcrypt` passwords/PINs with lockout; revocable signed sessions; CORS/Origin & rate-limit enforcement. |
| **Zero-Data Fallback** | On-device encrypted offline queue (`offlineVault.js`) + clickable `tel:*188*...#` USSD & `sms:30303` fallback links. |

---

## 3. How to Evaluate & Package

### Option A: Local Backend + Web/Mobile UI
```bash
python run_app.py
```
Open **`http://127.0.0.1:8000/app`** (React SPA) or **`http://127.0.0.1:8000`** (Classic Shell). See [TEST_ACCOUNTS.md](TEST_ACCOUNTS.md) for test inputs.

### Option B: Build Web, Mobile & Android APK
- **Windows:** `build_all.bat`
- **Linux/macOS:** `./build_all.sh`
Outputs the Android APK to `binaries/<APP_IDENTIFIER>.apk` (requires Node.js 20+, Java 17+, and Android SDK).

### Option C: Run Automated Tests & Package Zip
```bash
python run_tests.py
python benchmark_memory.py
python package_submission.py
```
