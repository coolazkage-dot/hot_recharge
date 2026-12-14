# IMPLEMENTATION AUDIT — HOT Recharge (HOT-123456789-1.0)

**Status of this document:** Phase 1 audit + first implementation pass (section 4). Items marked DONE were verified by the tests named there.
**Evidence levels used below:** `TESTED` = I ran it. `READ` = seen in source, not executed. `UNVERIFIED` = not checked yet.

## 0. Baseline (TESTED)
- `pip install -r requirements.txt` succeeds; `pytest` → **28 passed, 1 warning** (Starlette/httpx TestClient deprecation).
- Not yet run: Docker build, Render deploy, frontend `npm ci && npm run build`, live HOT V3 calls (no credentials/host available).

## 1. Reality check vs. the brief
| Brief assumed | Repository actually has |
|---|---|
| JWT authentication | Signed cookie sessions (`itsdangerous.TimestampSigner`) + SQLite `sessions` revocation table (READ) |
| Android functionality | **No Android project.** Only `TARGET_MIN_SDK=24` constants in config; UI is a mobile web shell (`/`) and React SPA (`/app`) (READ) |
| Account recovery | Stub only (see P0-4) |
| Administrative functionality | `users.role` column exists; **no admin endpoints** (READ) |
| Notifications, receipts, reconciliation | **No routes exist** for any of these (READ route list) |
| Real HOT V3 integration | Client exists but defaults to the embedded mock (see P0-1) |

Architecture is MVVM (`views/` → `viewmodels/` → `services/` → `models/`), SQLite WAL, FastAPI. It is sound and should be preserved.

## 2. Findings by priority

### P0 — Blocks "real" operation or risks money
1. **Silent mock fallback (READ).** `hot_v3_client._request` catches `ConnectError/ConnectTimeout` and reroutes to the in-process `mock_app`. In production an outage would return fabricated successes (airtime PINs, ZESA tokens). `HOT_API_BASE_URL` also defaults to the app's own mounted `/api/v3` mock, and `render.yaml` sets `HOT_SIMULATED_MODE=true`.
2. **No retries/backoff (READ).** `MAX_RETRY_ATTEMPTS` and `RETRY_BACKOFF_FACTOR` exist in config but are never used. Response bodies with `"success": false` (HTTP 200) are not checked.
3. **Timeout ≠ failure, but code treats it as failure (READ).** In `recharge_viewmodel`/`zesa_viewmodel`, on `httpx.RequestError` the wallet is refunded and the item queued. If the provider processed the request before the timeout, the user gets the airtime **and** a refund **and** a queued replay. Fix: on ambiguous errors, mark `PENDING`, call `GET /transactions/check/{idempotency_key}` before refunding, and add a reconciliation job.
4. **Account recovery is a stub (READ).** `/api/auth/request-reset` returns a canned "simulated" message; nothing is sent or stored.
5. **`simulated: True` is hard-coded in responses (READ)** even when a live provider answered, so the UI cannot tell real from demo.
6. **Wallet seeding (READ).** Every new user receives 15.00 USD / 150.00 ZWG; `/api/app/wallet/deposit` credits arbitrary amounts when simulated mode is on (disabled otherwise). Acceptable for a demo only if clearly labelled; must be off in live mode.

### P1 — Security / correctness
7. Virtual card PAN stored in plaintext (`card_number`); only CVV is AES-GCM encrypted (READ). Cards are locally generated (`4200…` prefix) — **there is no issuer**, so "virtual card" is simulated and should be described that way.
8. Mock provider has a hard-coded account/password (`Password123!`) in source (READ). Must not be reachable in production.
9. Rate limiter is in-memory per process (READ): resets on restart, not shared across workers.
10. CSP allows `'unsafe-inline'` for scripts (READ).
11. Dev secrets are auto-written to `data/.local_*` (READ); production correctly refuses to start without them (good).
12. Tokens are cookie sessions, not JWT. Legacy integer-token branch exists in `decode_session_token` (READ). Decide: keep cookies (simpler, CSRF-checked by Origin middleware) or add JWT for native/Android clients.

### P2 — Deployment / hygiene
13. `render.yaml`: free plan + SQLite at `/app/data` ⇒ data is lost on each deploy/restart unless a persistent disk is attached (READ).
14. `requirements.txt`: unpinned (`>=`), includes `pytest` in runtime deps; `requests` and `colorama` usage UNVERIFIED.
15. Dockerfile copies `/build/static/dist` from the frontend stage — correctness depends on Vite `outDir`; UNVERIFIED (no Docker run).
16. Docs (`SUBMISSION_ENTRY_GUIDE.md`, `TESTING.md`, `README.md`) may claim readiness that tests do not demonstrate; to be reconciled at the end.

### P3 — Missing tests
- Existing suite covers auth/security hardening, crypto, offline queue, USSD/SMS, wallpapers, HOT v3 happy path (28 tests).
- Missing: provider timeout/ambiguous-outcome handling, retry behaviour, reconciliation, concurrent double-spend on one wallet, PIN lockout timing, receipts, admin authorization, live-mode (non-simulated) behaviour.

## 3. Proposed implementation order
1. HOT client: remove production fallback, add retries with backoff on idempotent/safe paths, parse `success:false`, status-check before refund (P0-1/2/3/5).
2. Transaction states (`PENDING`/`SUCCESS`/`FAILED`) + reconciliation + receipts endpoint.
3. Account recovery (token-based, hashed, expiring) with a pluggable email/SMS sender.
4. Notifications table + endpoints.
5. Admin endpoints (role-checked): users, transactions, reconcile, audit log.
6. Card PAN encryption, config/render cleanup, pinned requirements.
7. New tests for every item above; re-run full suite; Docker/frontend build verification.
8. Android: decide scope (see questions in chat).

## 4. Implementation progress

Test status after this pass: **47 passed** (28 original + 19 new in `tests/test_hot_client_and_reconciliation.py`).

| Finding | Status | Evidence |
|---|---|---|
| P0-1 silent mock fallback | DONE | Live mode never uses the simulator; `test_connect_error_is_unavailable_and_never_falls_back_to_mock`. Production live mode now refuses to start without an explicit https `HOT_API_BASE_URL`. Simulator is only mounted when `HOT_SIMULATED_MODE=true`. |
| New: mock mounted at wrong path (TESTED bug) | DONE | Before: `GET /api/v3/stock/balance` on the running app returned 404 (routes were `/api/v3/api/v3/...`). After: 200. Simulated mode now calls the simulator in-process. |
| P0-2 retries / `success:false` | DONE | Backoff retries only for GETs and POSTs with idempotency keys; `success:false` -> rejection. Tests: retry/503, timeout x3, no-key POST not retried. |
| P0-3 timeout treated as failure | DONE | New `UNCONFIRMED` status; debit retained; `ReconciliationService` settles via `/transactions/check/{key}` with atomic compare-and-set (refund exactly once). Background loop (`HOT_RECONCILE_INTERVAL_SECONDS`, default 120) + per-user reconcile on history load. Offline-queue sync no longer refunds/replays on ambiguous results. |
| P0-5 hard-coded `simulated:true` | DONE | Responses and `transactions.is_simulated` follow the client mode. |
| Duplicate idempotency key after non-success (new) | DONE | Previously a retried key whose first attempt failed/was queued would hit the UNIQUE constraint; now returns a clean response (`test_resubmitting_unconfirmed_key_does_not_double_charge`). |
| Spec compliance | DONE (unit level) | Headers, per-endpoint payloads and minimal spec responses verified against a mock transport. **Not verified against the real HOT host** (no credentials/URL available). |
| Ledger entries for unconfirmed purchases | DONE | Web layer skips blockchain block while `pending`. |

Still open (not yet started): P0-4 account recovery, P0-6 demo wallet seeding/deposit labelling, notifications, receipts endpoint, admin endpoints, P1 items (card PAN encryption, JWT decision, shared rate limiting), P2 deployment items (Render persistent disk, pinned requirements, Docker/frontend build verification), Android scope.

Known additional issue found while working: `StorageService._get_connection()` opens a new SQLite connection per call and the `with` blocks commit but never close them (connection churn / leak under load). Not yet fixed.
