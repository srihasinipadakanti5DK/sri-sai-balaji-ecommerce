# Phase 7 — Step 7.9: Production Security Hardening & Defect Fixes Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Status:** **PASS (All Approved Security Changes & 21/21 Isolated Backend Suites Passed; Staging Backend Restart PENDING USER APPROVAL; `pip-audit` NOT TESTED)**

---

## 1. Initial Audit Findings (`backend/docs/phase7_step7_9_security_audit.md`)
1. `backend/main.py` defaulted `SECRET_KEY` to `"CHANGE_THIS_DEVELOPMENT_SECRET_BEFORE_DEPLOYMENT"`.
2. `CORSMiddleware` allowed wildcard methods/headers with `allow_credentials=True` and lacked production HTTPS / non-localhost origin validation; `TrustedHostMiddleware` was missing.
3. Authentication (`/api/auth/login`, `/api/auth/register`, `/api/users/me/change-password`) and payment endpoints (`/api/payments/razorpay/create|verify|fail/{order_id}`) had no rate limiting.
4. Razorpay `refund.failed` webhook could overwrite a terminal `succeeded` refund / `refunded` order if delivered out of order.
5. `backend/tests/test_order_management.py` required a manual external server on `127.0.0.1:8006`, used unserviceable Bengaluru PIN `560001`, and updated deprecated `PUT /api/products/{id}` stock fields.
6. `frontend/src/api/client.js` silently fell back to `"http://127.0.0.1:8000"` in production builds when `VITE_API_BASE_URL` was unset.

---

## 2. Approved Scope & Files Changed
Only the approved files were modified (`backend/.env` untouched, zero packages installed, no DB migrations, no server restarts):
1. `backend/main.py`
2. `backend/tests/test_order_management.py`
3. `backend/tests/test_step7_9_security_hardening.py` (new)
4. `frontend/vite.config.js`
5. `frontend/src/api/client.js`
6. `backend/docs/phase7_step7_9_security_audit.md` & `backend/docs/phase7_step7_9_security_hardening_report.md`

---

## 3. Changes Implemented

### A. Secret-Key Configuration (`backend/main.py`) — **PASS**
- Removed the hardcoded `"CHANGE_THIS_DEVELOPMENT_SECRET_BEFORE_DEPLOYMENT"` fallback.
- `resolve_secret_key()` raises `RuntimeError` on startup when `SHOPEASE_ENV=production` if `SHOPEASE_SECRET_KEY` is missing, empty, `<32` characters, or matches known insecure placeholders (`_INSECURE_SECRET_PLACEHOLDERS`), without printing the secret value.
- Non-production environments (`development`, `staging`, `test`) use an explicit configured secret if provided or generate a process-local `secrets.token_urlsafe(48)` ephemeral key (documenting that ephemeral JWTs invalidate on restart and are unsuitable for multi-worker production).

### B. CORS and Trusted Host Validation (`backend/main.py`) — **PASS**
- `resolve_cors_origins()`: Disallows `"*"` whenever `allow_credentials=True`; in `production`, requires explicit HTTPS non-localhost/non-loopback origins; preserves `http://localhost:5174` (when configured) and `http://localhost:5173` in staging/dev; restricts `allow_methods` (`GET, POST, PUT, PATCH, DELETE, OPTIONS`) and `allow_headers` (`Authorization, Content-Type, X-Razorpay-Signature, X-Razorpay-Event-Id`).
- `resolve_allowed_hosts()` + `TrustedHostMiddleware`: Rejects empty/`*`/local hosts in `production`; allows `127.0.0.1`, `localhost`, and `testserver` in dev/staging/test; rejects untrusted `Host` headers (`HTTP 400`).

### C. Rate Limiting Design & Limitations (`backend/main.py`) — **PASS**
- Implemented `SlidingWindowRateLimiter` using Python stdlib (`threading.Lock`, `collections.deque`, `time.monotonic`, bounded to `max_buckets=10000` with expired-entry eviction) and `reset_rate_limiter()` for isolated tests.
- Protects `/api/auth/login` (`20/60s`), `/api/auth/register` (`10/60s`), `/api/users/me/change-password` (`10/60s`), `/api/payments/razorpay/create/{order_id}` (`20/60s`), `/api/payments/razorpay/verify/{order_id}` (`20/60s`), and `/api/payments/razorpay/fail/{order_id}` (`20/60s`) — all configurable via `SHOPEASE_RATE_LIMIT_*` env vars, returning `HTTP 429` with `Retry-After` and zero credential/PII logging.
- Reads `request.client.host` directly without trusting `X-Forwarded-For` headers in application code.
- **Important Deployment Note / Limitation:**
  1. In-memory rate limiting is process-local and not shared across multiple Uvicorn workers or cloud instances; production multi-worker deployments should add Redis-backed rate limiting or Cloudflare/edge WAF rate-limiting rules.
  2. Uvicorn enables `proxy_headers=True` (`--forwarded-allow-ips 127.0.0.1`) by default at the ASGI server layer; run direct Uvicorn instances with `--no-proxy-headers` or restrict `--forwarded-allow-ips` strictly to trusted reverse proxy IPs.
- `POST /api/payments/razorpay/webhook` remains unthrottled by this limiter so Razorpay retries are never blocked, while HMAC-SHA256, `webhook_events` idempotency, and amount/currency checks remain active.

### D. Razorpay `refund.failed` Out-of-Order Fix (`backend/main.py`) — **PASS**
- Guarded `refund.failed` and duplicate `refund.processed` webhook transitions so a `succeeded` refund or `refunded` order is never downgraded to `failed`/`refund_failed` by delayed/out-of-order failed events, and multiple refunds on a single order preserve `orders.payment_status='refunded'` once a refund has succeeded.

### E. Order-Management Test Fixture Fix (`backend/tests/test_order_management.py`) — **PASS**
- Runs an isolated embedded `uvicorn.Server` on a dynamically allocated free port using a temporary SQLite DB and cleans up in `tearDownClass`.
- Uses valid `Medak, Telangana, 502110` address fixtures in the isolated temp DB (without weakening delivery serviceability or adding Bengaluru) and updates variant price/stock via `PUT /api/admin/products/{pid}/variants/{vid}` and `POST /api/admin/inventory/adjust`.

### F. Frontend Production API URL Protection (`frontend/vite.config.js`, `frontend/src/api/client.js`) — **PASS**
- `vite.config.js` validates `VITE_API_BASE_URL` during `vite build --mode production`: fails clearly if missing, invalid, non-`https:`, or pointing to `localhost`/`127.0.0.1`/`0.0.0.0`/`::1`, while preserving `npm run dev` (`http://127.0.0.1:8001` staging) and `--mode development`.
- `frontend/src/api/client.js` strips `"http://127.0.0.1:8000"` out of production bundles and enforces valid non-localhost HTTPS URLs in `import.meta.env.PROD`.

---

## 4. Verification Results

### A. Security Regression Suite (`test_step7_9_security_hardening.py`) — **PASS**
- Command: `python -m unittest tests.test_step7_9_security_hardening -v` (isolated temp DB, `SHOPEASE_ENV=test`)
- Note on intermediate failure: First run failed on `test_03` (`200 != 429`) because embedded `uvicorn.Config` defaulted to `proxy_headers=True`, rewriting `127.0.0.1` from `X-Forwarded-For`; setting `proxy_headers=False` in the test's isolated server and rerunning resolved it cleanly.
- Final Result: **5 passed, 0 failed, 0 skipped, exit code 0** (`17.328s`).

### B. Full Isolated Backend Test Collection (`run_all_isolated.py`) — **PASS (21/21 Suites, 79/79 Tests)**
Executed individually per suite against isolated temporary SQLite databases (`PYTHONPATH=C:\Users\sudha\ShopEase\backend`, `SHOPEASE_ENV=test`, `SHOPEASE_DB_PATH=<temp_db>`, `python -m unittest tests.<suite>`):

| Suite | Passed | Failed | Skipped | Exit Code |
|---|---:|---:|---:|---:|
| `test_grocery_products` | 3 | 0 | 0 | 0 |
| `test_order_management` | 5 | 0 | 0 | 0 |
| `test_payment_integration` | 4 | 0 | 0 | 0 |
| `test_phase4_migration` | 1 | 0 | 0 | 0 |
| `test_phase5_integration` | 5 | 0 | 0 | 0 |
| `test_phase5_inventory` | 3 | 0 | 0 | 0 |
| `test_phase5_migration` | 1 | 0 | 0 | 0 |
| `test_step6_10_reports` | 3 | 0 | 0 | 0 |
| `test_step6_11_discounts_loyalty` | 7 | 0 | 0 | 0 |
| `test_step6_12_notifications` | 6 | 0 | 0 | 0 |
| `test_step6_13_customers_support` | 4 | 0 | 0 | 0 |
| `test_step6_14_store_settings` | 3 | 0 | 0 | 0 |
| `test_step6_15_homepage_content` | 4 | 0 | 0 | 0 |
| `test_step6_16_staff_permissions` | 4 | 0 | 0 | 0 |
| `test_step6_17_invoices_receipts` | 4 | 0 | 0 | 0 |
| `test_step7_1_api_coverage_audit` | 3 | 0 | 0 | 0 |
| `test_step7_2_e2e_journeys` | 3 | 0 | 0 | 0 |
| `test_step7_3_razorpay_audit` | 5 | 0 | 0 | 0 |
| `test_step7_4_razorpay_staging_qa` | 3 | 0 | 0 | 0 |
| `test_step7_9_security_hardening` | 5 | 0 | 0 | 0 |
| `test_variant_checkout_flow` | 3 | 0 | 0 | 0 |
| **Total (21/21 Suites)** | **79** | **0** | **0** | **0** |

### C. Python Compile & `pip-audit`
- `python -m compileall -q`: **PASS** (exit `0`).
- `python -m pip_audit`: **NOT TESTED** (`No module named pip_audit`; not installed per Phase 7.9 rules).

### D. Frontend Lint, Builds, Audit & Secret Scan — **PASS**
- `npm.cmd run lint` (`oxlint`, 34 files): **PASS** (`0` errors, `33` warnings).
- `npx.cmd vite build --mode production` with `VITE_API_BASE_URL=""`: **PASS (Expected Failure)** (`exit 1`).
- `npx.cmd vite build --mode production` with `VITE_API_BASE_URL="http://127.0.0.1:8001"`: **PASS (Expected Failure)** (`exit -1`).
- `npx.cmd vite build --mode development` with `VITE_API_BASE_URL="http://127.0.0.1:8001"`: **PASS** (`exit 0`, `465ms`).
- `npm.cmd run build` with `VITE_API_BASE_URL="https://api.example.invalid"`: **PASS** (`exit 0`, `414ms`).
- `dist/` fallback URL check: `0` occurrences of `http://127.0.0.1:8000` or `http://127.0.0.1:8001` (only the runtime guard string `n==='localhost'||n==='127.0.0.1'` appears).
- `npm.cmd audit`: **PASS** (`0` vulnerabilities across all severities).
- Frontend source secret scan: **PASS** (`0` matches).

### E. Staging Integration Verification — **PASS (Read-Only Browser QA)**
- Local staging backend `task-2784` (`http://127.0.0.1:8001/api/health`) and frontend `task-2563` (`http://localhost:5174`) returned **HTTP 200**.
- Browser QA (`Phase 7.9 Staging Integration QA`, read-only): verified Storefront `/`, Customer login (`staging.cust1@test.local`), `/account`, `/orders` (Orders 11 & 12 preserved), Cart drawer (view-only), Admin login (`staging.owner@test.local`), `/admin` dashboard, `0` console errors, `0` failed requests, `0` CORS errors.
- **Note on Running Backend `task-2784`:** Per Phase 7.9 safety rules, `task-2784` was **not restarted**, so it continues running pre-7.9 code until an approved restart (**PENDING USER APPROVAL**).

---

## 5. Database Preservation Results (Read-Only)
- **Production DB (`backend/shopease.db`):** **PASS (Unchanged & Healthy)**
  - `size=471040`, `mtime=1796818727.5901577`, `45` tables, `PRAGMA integrity_check=[('ok',)]`, `PRAGMA foreign_key_check=[]`
  - Counts: `users=5`, `products=6`, `orders=1`, `invoices=1`, `payments=0`, `stock_movements=0`
- **Staging DB (`backend/staging_shopease.db`):** **PASS (Unchanged & Healthy)**
  - `size=524288`, `mtime=1796881494.9666634`, `47` tables, `PRAGMA integrity_check=[('ok',)]`, `PRAGMA foreign_key_check=[]`
  - **Order 11 (`SHP-105163BFF9`):** `payment_status='pending'`, `order_status='placed'`, Variant `6` stock `33`.
  - **Order 12 (`SHP-A3A80501A4`):** `payment_status='failed'`, `order_status='placed'`, Variant `10` stock `42`.

---

## 6. Remaining Risks & Next Recommended Step
- **Remaining:** Restarting staging backend `task-2784` (with `--no-proxy-headers` / updated code) is **PENDING USER APPROVAL**; `pip-audit` is **NOT TESTED**; real Razorpay Test Mode checkout/webhook QA remains **PENDING** until post-deployment HTTPS; PostgreSQL migration & Multilingual (`te-IN`/`en-IN`) phases remain **PENDING USER APPROVAL**.
- **Next Recommended Step:** Either approve restarting `task-2784` to smoke-test the hardened backend on staging, or begin **Phase 2–13 Multilingual Support** (`te-IN` / `en-IN`) or **PostgreSQL Migration Preparation**.
