# Deployment & DevOps Guide
**App Identifier:** `HOT-123456789-1.0`

---

## 1. Environment Configuration

Copy [`.env.example`](.env.example) to `.env` for local overrides (never commit `.env` to Git).

| Variable | Description | Production Recommendation |
| :--- | :--- | :--- |
| `APP_IDENTIFIER` | Anonymous judging ID (`HOT-<ACCOUNT_ID>-1.0`). | Your real HOT AccountId |
| `HOT_ENV` | Runtime mode (`development` or `production`). In `production`, missing secrets fail fast. | `production` |
| `HOST` / `PORT` | Server bind host and port. | `0.0.0.0` / `${PORT}` |
| `SECRET_KEY` | Signing key for `hot_session` tokens. | 64-char random hex secret |
| `STORAGE_ENCRYPTION_KEY` | Seed for AES-256-GCM `CryptoService` key. | 32+ char random secret |
| `HOT_API_KEY` | Bearer API key for HOT v3 client requests. | Provider API key |
| `SECURE_COOKIES` | Sets `Secure` flag on session cookies & enables HSTS. | `true` (behind HTTPS) |
| `TRUST_PROXY_HEADERS` | Trusts rightmost `X-Forwarded-For` hop when behind Render/Nginx. | `true` behind reverse proxy |
| `CORS_ORIGINS` | Comma-separated allowed origins (include `https://localhost,capacitor://localhost` for mobile APKs). | Exact deployed URL + Capacitor origins |
| `EXPOSE_API_DOCS` | Enables `/docs`, `/redoc`, `/openapi.json`. | `false` in production |
| `HOT_SIMULATED_MODE` | Enables embedded simulated provider & demo deposits. | `true` for demo; `false` for live |
| `HOT_API_BASE_URL` | Base URL for HOT v3 API (must be `https://` in live production). | Live HOT v3 HTTPS URL |
| `DATABASE_PATH` | Path to SQLite database file. | Persistent disk path (e.g. `/app/data/hot_recharge.db`) |

---

## 2. Docker Deployment

The multi-stage [`Dockerfile`](Dockerfile) builds the React SPA (`frontend/` -> `static/dist/`), installs Python dependencies into `python:3.12-slim`, runs as non-root `appuser`, and exposes `/health`.

```bash
docker build -t hot-recharge-mobile .
docker run -p 8000:8000 \
  -e HOT_ENV=production \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e STORAGE_ENCRYPTION_KEY="$(openssl rand -hex 32)" \
  -e HOT_API_KEY="$(openssl rand -hex 24)" \
  -e SECURE_COOKIES=false \
  -e CORS_ORIGINS="http://localhost:8000,https://localhost,capacitor://localhost" \
  hot-recharge-mobile
```

---

## 3. Render Deployment

[`render.yaml`](render.yaml) provides a ready-to-deploy Render Blueprint:
- Uses `runtime: docker` and `healthCheckPath: /health`.
- Generates `SECRET_KEY`, `STORAGE_ENCRYPTION_KEY`, and `HOT_API_KEY` via Render.
- Sets `HOT_ENV=production`, `SECURE_COOKIES=true`, `TRUST_PROXY_HEADERS=true`, and `EXPOSE_API_DOCS=false`.
- **Important:** Update `CORS_ORIGINS` in `render.yaml` (or the Render Dashboard) to match your exact `https://<service>.onrender.com` origin while keeping `https://localhost,capacitor://localhost,http://localhost` for the Android APK. On Render's free plan, `/app/data/hot_recharge.db` resets on redeploy/restart; attach a Render Persistent Disk on a paid plan for durable storage.

---

## 4. Building the Android APK for Your Deployed Server

Once the backend is live (e.g. `https://hot-recharge-mobile.onrender.com`):
```bash
export APP_IDENTIFIER=HOT-<YOUR_ACCOUNT_ID>-1.0
export VITE_API_BASE_URL=https://hot-recharge-mobile.onrender.com
./build_all.sh   # or build_all.bat on Windows
```
This builds `binaries/<APP_IDENTIFIER>.apk` pre-pointed at your deployed backend.
