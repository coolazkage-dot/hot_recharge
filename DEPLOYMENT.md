# Deployment & DevOps Guide
**App Identifier:** `HOT-123456789-1.0`  
**Submission:** Anonymous (`HOT-123456789-1.0`)  

---

## 1. Environment Configuration

Copy [`.env.example`](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/.env.example) to `.env` for local overrides (never commit `.env` to Git).

| Variable | Description | Production Recommendation |
| :--- | :--- | :--- |
| `HOT_ENV` | Runtime mode (`development` or `production`). In `production`, missing secrets fail fast. | `production` |
| `HOST` / `PORT` | Server bind host and port. | `0.0.0.0` / `${PORT}` |
| `SECRET_KEY` | Signing key for HTTP-only `hot_session` cookies. | 64-char random hex secret |
| `STORAGE_ENCRYPTION_KEY` | Seed for AES-256-GCM `CryptoService` key. | 32+ char random secret |
| `HOT_API_KEY` | Bearer API key for HOT v3 client requests. | Provider API key / generated secret |
| `SECURE_COOKIES` | Sets `Secure` flag on session cookies & enables HSTS. | `true` (behind HTTPS) |
| `CORS_ORIGINS` | Comma-separated list of allowed origins for CORS & CSRF origin checks. | Exact deployed `https://...` URL |
| `EXPOSE_API_DOCS` | Enables `/docs`, `/redoc`, `/openapi.json`. | `false` in production |
| `HOT_SIMULATED_MODE` | Enables embedded simulated provider & demo deposits. | `true` for demo; `false` for live |
| `DATABASE_PATH` | Path to SQLite database file. | Persistent disk path (e.g. `/app/data/hot_recharge.db`) |

---

## 2. Docker Deployment

The multi-stage [`Dockerfile`](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/Dockerfile) builds the React SPA (`frontend/` -> `static/dist/`), installs Python dependencies into `python:3.12-slim`, runs as a non-root user (`appuser`), and exposes `/health` for container health checks.

```bash
docker build -t hot-recharge-mobile .
docker run -p 8000:8000 \
  -e HOT_ENV=production \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e STORAGE_ENCRYPTION_KEY="$(openssl rand -hex 32)" \
  -e HOT_API_KEY="$(openssl rand -hex 24)" \
  -e SECURE_COOKIES=false \
  -e CORS_ORIGINS="http://localhost:8000" \
  hot-recharge-mobile
```

---

## 3. Render Deployment

[`render.yaml`](file:///c:/Users/USER/Downloads/hot_recharge_submission_HOT-123456789-1.0/render.yaml) provides a ready-to-deploy Render Blueprint:
- Uses `runtime: docker` and `healthCheckPath: /health`.
- Generates `SECRET_KEY`, `STORAGE_ENCRYPTION_KEY`, and `HOT_API_KEY` via Render (`generateValue: true`).
- Sets `HOT_ENV=production`, `SECURE_COOKIES=true`, and `EXPOSE_API_DOCS=false`.
- **Important:** Before deploying to a custom Render URL, update `CORS_ORIGINS` in `render.yaml` (or the Render Dashboard) to match your exact `https://<service>.onrender.com` origin, and attach a Render Persistent Disk mounted at `/app/data` if you want SQLite data to persist across redeploys.
