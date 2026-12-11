# Phase 7 — Step 7.7: Production Deployment Readiness Audit

**Project:** Sri Sai Balaji Kirana and General Stores (Medak, Telangana – 502110)  
**Internal Identifier:** ShopEase (`C:\Users\sudha\ShopEase`)  
**Audit Verdict:** **NOT YET PRODUCTION-READY FOR LIVE PAYMENTS / PUBLIC LAUNCH**  
*(Core store workflows are functionally complete and tested on SQLite, but security hardening, PostgreSQL migration, real Razorpay checkout/webhook end-to-end verification, Telugu/English implementation (if desired pre-launch), and owner business settings must be completed first.)*

---

## 1. Current Project Completion Status & Verified Features

| Area | Status | Notes |
|---|---|---|
| Auth, JWT, Password Hashing, RBAC | **Implemented & Tested** | PBKDF2-SHA256 (`310,000` iterations), role/permission matrix, RBAC audit logs |
| Products, Categories, Variants | **Implemented & Tested** | Grocery units, MRP, selling price, SKU, active/inactive status |
| Shared Inventory & Stock Movements | **Implemented & Tested** | Authoritative `product_variants.stock`, `BEGIN IMMEDIATE`, movement ledger |
| Physical Store POS | **Implemented & Tested** | Counter billing, CASH/UPI/CARD, stock deduction, POS receipts |
| Online Cart, Checkout, Delivery Areas | **Implemented & Tested** | Home delivery & store pickup, PIN-based delivery charges & free-delivery threshold |
| Order Management & Tracking | **Implemented & Tested** | Status lifecycle, customer/admin cancellation, single stock restoration, reorder |
| Discounts & Loyalty Points | **Implemented & Tested** | Promo codes, item/bill discounts, earn/redeem/reverse loyalty rules |
| Notifications & Support Desk | **Implemented & Tested (In-App)** | In-app inbox, preferences, idempotency; Email/SMS/WhatsApp disabled until configured |
| Store Settings, Homepage & Public Pages | **Implemented & Tested** | Dynamic store config & policy/FAQ pages |
| Invoices & Payment/POS Receipts | **Implemented & Tested (English PDF)** | `payment_receipts` & `document_sequences` exist on staging; ASCII/Latin-1 PDFs only |
| Razorpay Integration | **Paused / Partially Verified** | Backend APIs/mock tests pass; real browser checkout & genuine webhook paused |
| Multilingual (Telugu `te-IN` / English `en-IN`) | **Pending (Audited Only)** | Phase 1 audit complete (`phase_multilingual_audit.md`); implementation not yet approved |

---

## 2. Paused Razorpay Test State (`staging_shopease.db` Only)

- **Staging Backend (`task-2784`):** `RUNNING` on `127.0.0.1:8001` (`SHOPEASE_ENV=staging`, `RAZORPAY_MODE=test`)
- **Staging Frontend (`task-2563`):** `RUNNING` on `http://localhost:5174` (`VITE_API_BASE_URL=http://127.0.0.1:8001`)
- **Cloudflare Quick Tunnel (`task-2824`):** `RUNNING` (`https://movies-liberty-levels-rated.trycloudflare.com` -> `http://127.0.0.1:8001`). Note: `task-2824.log` also showed periodic local resolver timeout errors (`lookup region1.v2.argotunnel.com: i/o timeout`).
- **Preserved Staging Orders:**
  - **Order `11` (`SHP-105163BFF9`):** User ID `2` (`staging.cust1@test.local`), ₹65.00, `store_pickup`, `RAZORPAY`, `payment_status='pending'`, `order_status='placed'`, Razorpay Order `order_UAFId1n4VevhRa` (`payment_id=12`, `status='created'`, `signature_verified=0`), `payment_receipts=[]`, Variant 6 stock `33` (`34 -> 33`, `stock_movements.id=14`).
  - **Order `12` (`SHP-A3A80501A4`):** Created at `2026-12-10 06:49:08 UTC` during browser testing, ₹65.00, `store_pickup`, `RAZORPAY`, `payment_status='pending'`, `order_status='placed'`, Razorpay Order `order_UAFa6V4er5AYv6` (`payment_id=13`, `status='created'`, `signature_verified=0`), Variant 10 stock `42` (`43 -> 42`, `stock_movements.id=15`).
- **Webhook Evidence:** `0` genuine Razorpay gateway webhooks received for `SHP-105163BFF9` or `SHP-A3A80501A4` (the 3 rows in `webhook_events` are from an earlier unit-test collision `task-2860`).
- **Tunnel Risk Recommendation:** Keeping `task-2824` open exposes `http://127.0.0.1:8001` publicly while payment testing is paused. Recommend stopping `task-2824` (awaiting explicit user permission).

---

## 3. Security Findings (Backend & Frontend)

### High / Critical Blockers Before Production
1. **Default Insecure `SECRET_KEY` Fallback (`backend/main.py:64`):** Falls back to `"CHANGE_THIS_DEVELOPMENT_SECRET_BEFORE_DEPLOYMENT"` if `SHOPEASE_SECRET_KEY` is omitted. Must fail closed at startup in production mode.
2. **Missing Rate Limiting / Brute-Force Protection:** `/api/auth/login`, `/api/auth/register`, and payment creation endpoints have no IP/account rate limiting.
3. **Missing `TrustedHostMiddleware` & Production Headers:** FastAPI does not enforce allowed `Host` headers or reverse-proxy security headers.
4. **Stateless 24h JWT Without Server Revocation (`main.py:65, 391-416`):** Password changes or account deactivation (`is_active=0`) rely on DB checks in `get_current_user` (good), but `/api/auth/logout` cannot invalidate an already-issued token before `24h` expiry without a `token_version` / blocklist.
5. **Known `refund.failed` Out-of-Order Webhook Defect (`main.py:2705-2718`):** `refund.failed` unconditionally updates `refunds.status='failed'` and `orders.payment_status='refund_failed'` even if the refund is already `'succeeded'` / `'refunded'`. Fix: guard against downgrading `'succeeded'`/`'refunded'` rows.

### Medium Risks & Frontend Audit
6. **API Base URL Fallback (`frontend/src/api/client.js:1`):** Falls back to `http://127.0.0.1:8000` if `VITE_API_BASE_URL` is unset at Vite build time.
7. **Product Image Hosting (`UploadFile` absent in `main.py`):** Images rely solely on external `image_url` strings; there is no authenticated upload endpoint or managed object storage bucket yet.
8. **SEO & Accessibility (`frontend/index.html`):** Lacks `<meta name="description">`, OpenGraph tags, and dynamic `<html lang>` (`te-IN`/`en-IN`); Vite production JS bundle is `590.70 kB` (can be split with `React.lazy`).
9. **Verified Good Controls:** PBKDF2-SHA256 (`310,000` iterations), `hmac.compare_digest` for tokens & Razorpay signatures/webhooks, parameterized SQL queries (`?`), Git-ignored `backend/.env`, `0` secrets in frontend build/source, `0` npm vulnerabilities (`npm audit`).

---

## 4. Database Migration Risks (SQLite -> PostgreSQL)

Static analysis of `backend/database.py`, `backend/main.py`, and `backend/notifications.py` found heavy SQLite-specific coupling:
- **`?` parameter placeholders:** `1,153` occurrences (`75` + `1,025` + `53`) — PostgreSQL (`psycopg`) requires `%s`.
- **`AUTOINCREMENT`:** `44` occurrences in `database.py` — PostgreSQL uses `GENERATED BY DEFAULT AS IDENTITY` / `SERIAL`.
- **`BEGIN IMMEDIATE`:** `35` occurrences (`1` + `32` + `2`) — SQLite lock statement; PostgreSQL uses standard transactions + `SELECT ... FOR UPDATE` row locks.
- **`INSERT OR IGNORE`:** `20` occurrences (`12` + `5` + `3`) — PostgreSQL uses `INSERT ... ON CONFLICT DO NOTHING`.
- **`PRAGMA `:** `18` occurrences in `database.py` (schema inspection / `foreign_keys` / `journal_mode`).
- **`COLLATE NOCASE`:** `17` occurrences (`3` + `14`) — PostgreSQL uses `CITEXT` or `LOWER()`/`ILIKE`.
- **`datetime(` / `strftime(`:** `4` occurrences (`3` + `1`) + `223` `conn.execute(` / `lastrowid` patterns (`psycopg` uses `RETURNING id`).
- **Schema Sync Gap:** `backend/shopease.db` currently has `45` tables, missing `document_sequences` and `payment_receipts` (`staging_shopease.db` has `47` tables).

---

## 5. Automated Verification Results

- **Frontend `oxlint`:** **0 errors**, **33 warnings** (`34` files, `415ms`).
- **Frontend `vite build`:** **PASS** (`321ms`, `dist/assets/index-DaunxFip.js` `590.70 kB`, 1 chunk-size warning).
- **Frontend `npm audit`:** **PASS** (`0` vulnerabilities).
- **Frontend Secret/Localhost Scan:** **0 secrets**; `1` dev fallback in `frontend/src/api/client.js:1`.
- **Backend Isolated Test Suites (Temporary SQLite DBs, 20 suites):**
  - **19/20 suites PASSED (`68` tests passed, `0` failures, `0` skipped):** `test_grocery_products` (3), `test_payment_integration` (4), `test_phase4_migration` (1), `test_phase5_integration` (5), `test_phase5_inventory` (3), `test_phase5_migration` (1), `test_step6_10_reports` (3), `test_step6_11_discounts_loyalty` (7), `test_step6_12_notifications` (6), `test_step6_13_customers_support` (4), `test_step6_14_store_settings` (3), `test_step6_15_homepage_content` (4), `test_step6_16_staff_permissions` (4), `test_step6_17_invoices_receipts` (4), `test_step7_1_api_coverage_audit` (3), `test_step7_2_e2e_journeys` (3), `test_step7_3_razorpay_audit` (5), `test_step7_4_razorpay_staging_qa` (3), `test_variant_checkout_flow` (3).
  - **1/20 suite FAILED (`test_order_management`):** Exited with `WinError 10061` standalone (`0` tests ran) because it expects a server on `127.0.0.1:8006`; when executed against a temporary isolated server on `8006`, all `5/5` tests failed (`409 != 201`) because that legacy Phase 2 test creates an address with Bengaluru PIN `560001`, which Phase 6.9 delivery-area enforcement blocks.
- **Python Dependency Vulnerability Audit (`pip-audit`):** Not executed (not installed in `.venv`).
- **Production DB (`backend/shopease.db`) Read-Only Check:** **PASS (Unchanged & Healthy)** — `size=471040`, `mtime=1796818727.5901577`, `45` tables, `integrity=[('ok',)]`, `fk=[]`, `users=5`, `products=6`, `product_variants=6`, `orders=1`, `invoices=1`, `payments=0`.
- **Staging DB (`backend/staging_shopease.db`) Read-Only Check:** **PASS (Healthy)** — `size=524288`, `47` tables, `integrity=[('ok',)]`, `fk=[]`.

---

## 6. Hosting Architecture, Domain & Estimated Monthly Costs (2026)

| Component | Recommended Option | Alternatives & Limitations | Estimated Cost |
|---|---|---|---|
| **Domain** | `.in` (via Porkbun / Hostinger / BigRock) or `.com` (Cloudflare Registrar) | Cloudflare Registrar does **not** support `.in`; `.com` at Cloudflare is wholesale ($11.17/yr) | ~₹500–₹1,000/yr (`.in`) or ~₹950–₹980/yr (`.com`) |
| **Frontend + HTTPS CDN** | **Cloudflare Pages** (Free) | Allows commercial use, unlimited static bandwidth, 500 builds/mo. *(Netlify Free caps at 300 credits/mo then pauses; Vercel Free forbids commercial use; Vercel Pro is $20/mo.)* | **₹0/mo** (Free tier) |
| **Backend (FastAPI)** | **Render** Web Service (Paid Starter, 512 MB RAM) or **Railway** | Render Free sleeps after 15 min (bad for webhooks & checkout); Railway Hobby starts at $5/mo credit (~$15–$30/mo combined with DB) | **~$7/mo** (~₹600/mo on Render Starter) |
| **Database (PostgreSQL)** | **Render Managed PostgreSQL** ($6/mo+) or **Neon** (Free -> Usage) | Render Free Postgres **deletes after 30 days** (unusable for business!). Supabase Free pauses after 7 days inactivity; Pro is $25/mo. Neon Free offers 1 GB / 100 CU-hrs permanently | **₹0/mo** (Neon Free initially) or **~$6+/mo** (~₹520/mo Render Postgres) |
| **Images / Backups** | **Cloudflare R2** / Supabase Storage | 10 GB free R2 / 1 GB free Supabase storage | **₹0/mo** within free quota |
| **Total Monthly Estimate** | **Render Starter + Managed Postgres + Cloudflare Pages + Domain** | Predictable always-on small-business commercial stack | **~₹1,200 – ₹1,800/month** (~$14–$20/mo) |

---

## 7. Business Information Still Required From Owner (`store_settings` & `delivery_areas`)

Currently empty or unconfirmed in `backend/shopease.db`:
- `contact_phone`, `support_email`, `website_url`, `logo_url`
- `operating_hours` (`hours_configured=false`, all 7 days closed)
- `invoice_contact`, `invoice_gstin`, `invoice_legal_name`, `invoice_terms`, `invoice_tax_enabled` (GST rules with accountant)
- `delivery_policy`, `pickup_policy`, `cancellation_policy`, `return_policy`, `refund_policy`, `privacy_policy_url`, `terms_url`
- Final nearby village list, area-wise delivery charges, and free-delivery thresholds in `delivery_areas` (only `Medak Town 502110: ₹49 / ₹999` exists now)
- Real grocery product catalog, SKUs, selling prices, MRPs, and opening stock (currently `6` products / `6` variants in `shopease.db`)
- Razorpay KYC / Live Mode activation, domain name choice, and (optional) SMTP/SMS/WhatsApp business credentials.

---

## 8. Tasks Requiring Explicit User Approval Next

1. Stopping the unused temporary Cloudflare Quick Tunnel (`task-2824`) while payment browser testing is paused.
2. Fixing the confirmed `refund.failed` out-of-order webhook defect and adding production security guards (`SHOPEASE_SECRET_KEY` fail-closed check, rate limiting, `TrustedHostMiddleware`).
3. Updating legacy `test_order_management.py` PIN code (`560001` -> `502110` / `store_pickup`) and embedded server startup so `20/20` suites pass.
4. Starting **Phase 2–13 Multilingual Support** (`te-IN` / `en-IN`) + choosing **Option A vs. Option B** for Telugu PDF support.
5. Designing and executing the **PostgreSQL migration layer** before hosting deployment.
6. Purchasing a domain/hosting plan and activating Razorpay Live Mode after post-deployment Test Mode verification passes.
