# CSZ Hackathon Official Submission Entry Guide
**Project Name:** HOT Recharge Mobile  
**App Identifier for Anonymous Judging:** `HOT-123456789-1.0` (configured via `APP_IDENTIFIER`)  
**Submission Category:** Round 1 Proof of Concept & Round 2 Production App  

---

## 1. Configuring `APP_IDENTIFIER`

Set a single environment variable before running or packaging:
```bash
export APP_IDENTIFIER=HOT-<ACCOUNT_ID>-1.0
```
`app/config.py`, `build_all.sh`, `build_all.bat`, and `package_submission.py` all read `APP_IDENTIFIER` automatically (defaulting to `HOT-123456789-1.0`).

---

## 2. Evaluation Checklist for Judges

| Evaluation Criterion | Implementation Details | Verified |
| :--- | :--- | :---: |
| **Anonymous Identification** | Uses `APP_IDENTIFIER` (`HOT-123456789-1.0`) in headers, UI, builds, and packager; zero personal/team metadata. | ✅ |
| **Android API 24 / < 2GB RAM** | Capacitor Android (`minSdkVersion = 24`), `es2015` + `@vitejs/plugin-legacy`, `.low-ram` mode, and `0.005 MB` ViewModel init footprint. | ✅ |
| **MVVM Architecture** | Strict separation: `app/models`, `app/views`, `app/viewmodels`, `app/services` (`tests/test_mvvm_architecture.py`). | ✅ |
| **HOT v3 API Integration** | Full REST contracts: auth, stock float, airtime, bundles, ZESA, status, plus embedded `mock_hot_server.py`. | ✅ |
| **All Networks & Services** | Econet, NetOne, Telecel, TelOne auto-detect; ZESA prepaid electricity tokens; virtual cards. | ✅ |
| **All Stock Balances** | Displays both Personal Wallet (USD/ZWG) and HOT v3 Provider Stock Balances (USD/ZWG across all networks) in `Wallet.jsx`. | ✅ |
| **Token, PIN & Status History** | Clear `SUCCESS`/`FAILED` badges with failure reasons, 20-digit ZESA tokens & voucher PINs with 1-tap Copy and offline cache. | ✅ |
| **Security & Tamper Proof** | AES-256-GCM AEAD offline queue encryption, `bcrypt` password/PIN hashing, `itsdangerous` session tokens, CSRF/origin checks. | ✅ |
| **Zero-Data Fallback** | Instant USSD dial string generator (`*188#`) & SMS gateway bridge (`30303`) plus encrypted SQLite offline queue. | ✅ |

---

## 3. How to Evaluate This Entry

### Option A: Web & Mobile Interactive App
```bash
python run_app.py
```
Open **`http://127.0.0.1:8000/app`** (React SPA) or **`http://127.0.0.1:8000`** (Classic Shell).
See [TEST_ACCOUNTS.md](TEST_ACCOUNTS.md) for demo credentials, test phone numbers (Econet/NetOne/Telecel/TelOne), ZESA meter numbers, and demo vouchers.

### Option B: Build Web, Mobile & Android APK
- **Windows:** `build_all.bat`
- **Linux/macOS:** `./build_all.sh`
Outputs the Android APK to `binaries/<APP_IDENTIFIER>.apk`.

### Option C: Automated Test Suite & Memory Benchmark
```bash
python run_tests.py
python benchmark_memory.py
```
