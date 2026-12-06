# HOT Recharge Security Status

**Project:** HOT Recharge — NeuralForce  
**App identifier:** `HOT-123456789-1.0`  
**Status:** Security review in progress — NOT production/security-test ready.

This document distinguishes implemented controls from items that still require remediation or independent verification. A control mentioned here must not be treated as proof that the entire application is secure.

## Controls observed in the supplied project archive

The supplied archive includes:
- bcrypt password and PIN hashing.
- Signed HTTP-only session cookies with server-side session records and revocation for sessions carrying a `jti`.
- User-scoped database queries in several wallet, card, transaction, and security routes.
- Decimal-based money parsing and SQLite `BEGIN IMMEDIATE` transaction handling.
- UUID idempotency keys for transaction operations.
- AES-GCM encryption for offline queue payloads and the card CVV field.
- Pydantic request validation, security response headers, request content-length checks, and origin checks.
- A React light/dark theme, Safe Dial component, and reduced-motion-aware Glass Shatter effect.

These observations are based on static inspection of the supplied ZIP, not a successful end-to-end test run.

## Findings requiring remediation

| Severity | Finding | Required action |
|---|---|---|
| Critical | New virtual cards are created with the default PIN `1234`. The card PIN is therefore predictable for every starter card. | Require the user to set a unique PIN during card creation; remove the default from all code paths; rotate/reissue demo cards and update tests. |
| High | Card PAN is stored in the database in plaintext in the `card_number` field. The supplied code encrypts CVV but does not encrypt the PAN. | Do not store full PAN unless strictly necessary and compliant. Prefer tokenization; otherwise encrypt with managed keys and restrict access. |
| High | Legacy signed session tokens without a `jti` are still accepted. Those tokens do not receive server-side session-revocation checks. | Remove legacy-token acceptance after a controlled migration/forced re-authentication. |
| Medium | The request-size middleware relies on `Content-Length`; requests without that header can evade this specific size check. | Enforce streaming/ASGI-level body limits, including chunked requests. |
| Medium | The CSP permits `unsafe-inline` for scripts and styles. | Move inline scripts/styles to nonces or hashes and remove `unsafe-inline`. |
| Medium | Rate limiting and online-state tracking are process-local. | Use a shared store such as Redis/Valkey for multi-worker or multi-instance deployments. |
| Medium | CSRF origin checks allow state-changing requests when the Origin header is absent. | Require a valid Origin/Referer or a robust CSRF token for cookie-authenticated state changes. |
| Low | API documentation is enabled by default, including when production environment variables do not explicitly disable it. | Disable docs in production unless intentionally required. |

## Verification status

- Python syntax compilation: not yet recorded as a complete test result.
- Automated pytest suite: **BLOCKED during collection** in the audit environment because the `bcrypt` dependency was not installed (`ModuleNotFoundError: bcrypt`). No test-pass claim is made.
- Frontend lint/build: not independently verified in this environment.
- Dynamic penetration testing: not performed.
- Live HOT/MNO/ZETDC integration: not verified. The archive describes simulated provider mode as the default.

## Safe testing requirements

Use only the local test instance, synthetic accounts, and synthetic transaction data. Do not run destructive tests against production, real customer accounts, carrier systems, or real payment infrastructure without explicit authorization.

## Release gate

Do not describe HOT Recharge as penetration-tested, PCI-compliant, or production-ready until the findings above are addressed, regression tests pass, and an authorized dynamic security assessment is completed.
