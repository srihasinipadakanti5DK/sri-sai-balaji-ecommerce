# Phase 7 — Step 7.9: Read-Only Security & Defect Audit

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Stage:** Phase A Complete — **AWAITING EXPLICIT APPROVAL BEFORE CODE EDITS**

---

## 1. Current Implementation & Identified Weaknesses

| Area | Current State & Exact Location | Severity | Weakness / Risk |
|---|---|---|---|
| **JWT `SECRET_KEY`** | `backend/main.py:64`: `SECRET_KEY = os.getenv("SHOPEASE_SECRET_KEY", "CHANGE_THIS_DEVELOPMENT_SECRET_BEFORE_DEPLOYMENT")`; `SHOPEASE_SECRET_KEY` is currently unset in staging/env (`SHOPEASE_SECRET_KEY_CONFIGURED=False`) | **CRITICAL** | Production (or misconfigured staging) can boot and sign JWTs using a publicly visible hardcoded fallback string. |
| **CORS Middleware** | `backend/main.py:49-61`: `allow_origins` defaults to `http://localhost:5173`; `allow_methods=["*"]`, `allow_headers=["*"]`, `allow_credentials=True` | **HIGH** | Wildcard `SHOPEASE_CORS_ORIGINS=*` with `allow_credentials=True` is unsafe; production has no guard preventing `localhost` or empty origin lists; methods/headers are overly broad (`*`). |
| **Trusted Host Validation** | Not implemented (`SHOPEASE_ALLOWED_HOSTS=None`; `TrustedHostMiddleware` not imported, though `starlette.middleware.trustedhost.TrustedHostMiddleware` is available in `.venv`) | **HIGH** | Backend accepts arbitrary `Host` headers (Host header injection / password-reset or URL poisoning risk in production). |
| **Auth & Payment Rate Limiting** | None on `/api/auth/login`, `/api/auth/register`, `/api/users/me/change-password`, `/api/payments/razorpay/create/{order_id}`, `/verify/{order_id}`, `/fail/{order_id}` (`slowapi` is not installed; `pip list` shows FastAPI/Starlette + stdlib only) | **HIGH** | Susceptible to credential brute-force, account registration spam, and payment order/verification endpoint abuse. |
| **Razorpay `refund.failed` Webhook** | `backend/main.py:2705-2753`: `UPDATE refunds SET status=?` and `UPDATE orders SET payment_status=?` execute unconditionally for `refund.failed` | **HIGH** | An out-of-order `refund.failed` webhook arriving after `refund.processed` (or after an immediate `processed` refund) overwrites a terminal `succeeded`/`refunded` state to `failed`/`refund_failed`. |
| **Legacy `test_order_management.py`** | `backend/tests/test_order_management.py:11,94-105`: connects to external `127.0.0.1:8006` instead of embedded server, and creates Alice's address in `Bengaluru` (`560001`) | **MEDIUM** | Fails standalone (`WinError 10061`) and fails `5/5` checkout calls (`409 Conflict`) because Phase 6.9 delivery-area serviceability rightly rejects unconfigured PIN `560001`. |
| **Frontend Production API URL** | `frontend/src/api/client.js:1`: `import.meta.env.VITE_API_BASE_URL \|\| "http://127.0.0.1:8000"`; `frontend/vite.config.js` has no build-time env validation | **MEDIUM** | Production `vite build` silently embeds `http://127.0.0.1:8000` if `VITE_API_BASE_URL` is omitted. |
| **`.env` & Secret Hygiene** | `.gitignore` ignores `.env`, `.env.*`, `backend/.env`, `frontend/.env`; `.env.example` contains placeholders only; `backend/.env` has Razorpay test keys but no `SHOPEASE_SECRET_KEY` yet | **INFO** | Secrets are properly ignored by Git; `SHOPEASE_SECRET_KEY` is not yet explicitly set in `backend/.env`. |

---

## 2. Proposed Minimal Changes (No New Dependencies Required)

1. **Secret-Key Security (`backend/main.py`):**
   - Reject missing, empty, `<32`-character, placeholder, or fallback `SHOPEASE_SECRET_KEY` when `SHOPEASE_ENV=production` (raise `RuntimeError` clearly on startup without printing the secret value).
   - Remove the hardcoded predictable fallback string in source code: in `development`/`test`/`staging` when `SHOPEASE_SECRET_KEY` is unset, generate a process-local random key via `secrets.token_urlsafe(48)` (or allow explicit `SHOPEASE_SECRET_KEY` from `.env`, keeping existing `.env` untouched unless separately approved). Never print or log secrets.
2. **CORS & Trusted Host (`backend/main.py`):**
   - Reject `allow_origins=["*"]` with `allow_credentials=True`.
   - In `SHOPEASE_ENV=production`: require explicit non-empty `SHOPEASE_CORS_ORIGINS` (`http://`/`https://`, no `*`, no `localhost`/`127.0.0.1`), and require explicit non-empty `SHOPEASE_ALLOWED_HOSTS` (no `*`, no invented domain).
   - Restrict CORS `allow_methods` to `["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]` and `allow_headers` to `["Authorization", "Content-Type", "X-Razorpay-Signature", "X-Razorpay-Event-Id"]`.
   - Add Starlette `TrustedHostMiddleware` with configurable `SHOPEASE_ALLOWED_HOSTS` (defaulting to `["127.0.0.1", "localhost", "testserver"]` in non-production environments).
3. **In-Memory Auth & Payment Rate Limiting (`backend/main.py`):**
   - Implement a thread-safe stdlib sliding-window rate limiter (`threading.Lock` + `collections.deque` + `time.monotonic`) returning `HTTP 429` with `Retry-After` header and sanitized error detail.
   - Protect `/api/auth/login`, `/api/auth/register`, `/api/users/me/change-password`, `/api/payments/razorpay/create/{order_id}`, `/api/payments/razorpay/verify/{order_id}`, and `/api/payments/razorpay/fail/{order_id}`.
   - Derive client identity from `request.client.host` (do **not** trust spoofable `X-Forwarded-For` headers).
   - Leave `POST /api/payments/razorpay/webhook` without restrictive rate limiting so genuine Razorpay retries are never blocked.
   - Document single-process in-memory limitation and multi-worker Redis/edge-WAF requirement.
4. **Razorpay `refund.failed` Out-of-Order Fix (`backend/main.py:2705-2753`):**
   - Guard terminal refund states: if `ref_row["status"] == "succeeded"` (or `orders.payment_status == "refunded"`), never overwrite with `failed`/`refund_failed` on an out-of-order `refund.failed` event, and skip duplicate loyalty reversal/notifications if `refund.processed` arrives for an already-`succeeded` refund. Preserve `processing -> failed`, `processing -> succeeded`, and `failed -> retry`.
5. **Fix `backend/tests/test_order_management.py`:**
   - Start an embedded isolated `uvicorn` server on a temp SQLite DB in `setUpClass` (and stop cleanly in `tearDownClass`) so it runs reliably standalone.
   - Update Alice's test address from Bengaluru `560001` to Medak `502110` (or create a synthetic isolated test area in the isolated temp DB) without modifying checkout validation or real delivery areas.
6. **Frontend Production API URL Enforcement (`frontend/vite.config.js`, `frontend/src/api/client.js`):**
   - In `frontend/vite.config.js`, validate `VITE_API_BASE_URL` during production builds (`command === "build" && mode === "production"`): fail the build if missing, invalid URL, or pointing to `localhost`/`127.0.0.1` (while preserving `vite` dev/staging `http://127.0.0.1:8001` and `--mode staging` / `--mode development`).
   - In `frontend/src/api/client.js`, eliminate the fallback to `http://127.0.0.1:8000` in production bundles (`import.meta.env.PROD` branch uses only `import.meta.env.VITE_API_BASE_URL`, failing loudly if unconfigured, so `dist/` contains zero localhost URLs).

---

## 3. Compatibility Risks & Required Tests

- **Risks:**
  1. Staging backend `task-2784` is currently running; any code edits in `backend/main.py` won't take effect in `task-2784` until an approved restart (and `SHOPEASE_ALLOWED_HOSTS` / `SHOPEASE_SECRET_KEY` staging compatibility must be verified).
  2. Rate limits set too low could trip sequential local test suites (`test_step7_1`, `test_step7_2`); rate limiter limits will be configurable via env/helper and tested cleanly in isolation.
  3. Build-time `vite.config.js` validation must distinguish `mode === "production"` from `development` / `staging` so local staging `npm run dev` on `5174` keeps working.
- **Required Tests (`backend/tests/test_step7_9_security_hardening.py` + full regression):**
  - Secret-key missing/empty/fallback/valid/staging compatibility & zero secret leakage.
  - CORS allowed/rejected origins + credentials; TrustedHost allowed/rejected hosts.
  - Auth & payment rate limiting (`429` + `Retry-After`) + normal legitimate flow + webhook preserved.
  - Refund out-of-order (`refund.processed` before `refund.failed`, `refund.failed` before `refund.processed`, duplicates, retry after fail, multiple refunds per order).
  - Updated `test_order_management.py` (`5/5` pass) + all existing backend suites + `oxlint` + `vite build` validation checks + `npm audit` + read-only verification of `shopease.db` and `staging_shopease.db` (Orders 11 & 12 preserved).
