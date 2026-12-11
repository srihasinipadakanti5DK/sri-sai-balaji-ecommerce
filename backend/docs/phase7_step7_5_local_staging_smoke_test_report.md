# Phase 7 — Step 7.5: Local Staging Smoke Test Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Overall Classification:** **LOCAL STAGING READY — REAL RAZORPAY TEST-MODE VERIFICATION PENDING**  
*(Local staging backend, staging database, staging frontend, customer COD checkout, admin dashboard, and responsive QA all passed cleanly. Real Razorpay test-mode gateway checkout and public HTTPS webhook delivery remain pending until `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, and a public HTTPS staging endpoint are configured.)*

---

## 1. Pre-Start Safety Checks & Configuration
- **Template created:** `backend/.env.example` (placeholders only, zero real secrets).
- **Staging initializer created:** `backend/staging_setup.py` (initializes `backend/staging_shopease.db` with synthetic-only accounts, products, variants, and delivery area).
- **Startup safety guard (`backend/database.py`):** Verified that when `SHOPEASE_ENV=staging` resolves to `backend/shopease.db`, the backend raises `RuntimeError` and refuses to start.
- **CORS (`backend/main.py`):** Added `SHOPEASE_CORS_ORIGINS` env var support (defaulting to `http://localhost:5173`, set to `http://localhost:5174` for staging).
- **Razorpay test-mode guard:** Confirmed `RAZORPAY_MODE=test` blocks `rzp_live_` keys (`503 Live Razorpay keys are blocked while RAZORPAY_MODE is test`).

## 2. Backend & Frontend Startup & Connectivity
- **Staging Backend:** Started on `http://127.0.0.1:8001` with `SHOPEASE_ENV=staging`, `SHOPEASE_DB_PATH=C:\Users\sudha\ShopEase\backend\staging_shopease.db`, `SHOPEASE_CORS_ORIGINS=http://localhost:5174`, `RAZORPAY_MODE=test`.
  - `GET /api/health` -> `200` (`{"status":"success","message":"Sri Sai Balaji Kirana and General Stores backend is running"}`).
  - `GET /docs` -> `200`.
  - `GET /api/products` -> returned synthetic staging products (`Staging Sunflower Oil`, `Staging Sona Masoori Rice`, etc.).
- **Staging Frontend:** Started Vite on `http://localhost:5174` with `VITE_API_BASE_URL=http://127.0.0.1:8001`.
- **Browser Connectivity & Responsive QA (`http://localhost:5174`):**
  - Zero console or CORS errors across all steps.
  - Desktop (`1366x768`), Tablet (`768x1024`), and Mobile (`375x812`) all passed with `horizontallyScrolled: false` (zero horizontal overflow).

## 3. Customer & Admin Smoke Tests
- **Customer (`staging.cust1@test.local`):** Signed in, filtered `Groceries`, added `Staging Sona Masoori Rice (1 kg)` to cart (verified header badge updated `Cart (0) -> Cart (1) -> Cart (2)`), added synthetic Medak Town (`502110`) address, placed COD order `SHP-EDF4982589` (`₹179.00`), verified stock decremented `40 -> 38`, and confirmed order details in `/orders`.
- **Admin (`staging.owner@test.local`):** Signed in and verified all 9 admin routes (`/admin`, `/admin/products`, `/admin/inventory`, `/admin/orders`, `/admin/customers`, `/admin/reports`, `/admin/settings`, `/admin/staff`, `/admin/pos`) loaded cleanly (`HTTP 200`, zero console errors) and reflected staging order `SHP-EDF4982589` and stock `38`.
- **Screenshot Evidence:** `C:/Users/sudha/.gemini/antigravity/brain/2836fc1c-d5c9-4e0c-85bd-c9b56b8f0203/browser_evidence/b6164864-e252-4f59-ba01-87316ceb713d/final_step_56.png`.

## 4. Database Isolation & Preservation Verification
Read-only comparison after all staging smoke tests:
- **Production (`backend/shopease.db`):** `size=471040`, `mtime=1796818727.5901577`, `users=5`, `products=6`, `orders=1`, `payments=0`, `stock_movements=0`, `PRAGMA foreign_key_check=[]`, `PRAGMA integrity_check=[('ok',)]` — **100% unchanged**.
- **Staging (`backend/staging_shopease.db`):** `size=475136`, `mtime=1796822960.496563`, `users=3`, `products=7`, `orders=1`, `payments=1`, `stock_movements=1`, `PRAGMA foreign_key_check=[]`, `PRAGMA integrity_check=[('ok',)]`.

## 5. Razorpay Credential Readiness, Regressions & Lint/Build
- **Razorpay Env Vars:** `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` are unset in this environment; `RAZORPAY_MODE` defaults to `"test"`. Missing credentials safely return `503` without exposing secrets.
- **Automated Tests:** `tests.test_step7_4_razorpay_staging_qa` re-ran after staging edits and passed (`3/3`). All 11 backend regression suites (`46/46` tests) passed in Step 7.4 on isolated temporary databases.
- **Frontend Lint & Build (Step 7.4 baseline, unchanged frontend source):** `oxlint` `0` errors (`33` existing non-blocking warnings), `vite build` succeeded in `414ms`.

## 6. Remaining Blockers & Next Actions
1. **Manual Action:** Supply `RAZORPAY_KEY_ID` (`rzp_test_...`), `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` in the staging runtime environment.
2. **Manual Action:** Configure a public HTTPS staging host and set the Razorpay Dashboard test webhook to `https://<staging-host>/api/payments/razorpay/webhook`.
3. Once configured, execute the controlled real Razorpay test-mode checkout, webhook delivery, and test refund verification.
