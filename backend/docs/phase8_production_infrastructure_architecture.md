# Phase 8.1–8.10: Production Infrastructure & Architecture Report

**Business:** Sri Sai Balaji Kirana and General Stores (Medak, Telangana – 502110)  
**Internal Project:** ShopEase (`C:\Users\sudha\ShopEase`)  
**Phase Status:** **READ-ONLY AUDIT & ARCHITECTURE PLANNING COMPLETE** *(No purchases, deployments, `.env` edits, package installs, or database changes were performed.)*

---

## 1. Current Application Architecture (`Already implemented` vs. Current State)
- **Frontend (`frontend/`):** React `19.3.1` + Vite `8.4.0` SPA (custom `AppRouter`, `oxlint` 0 errors, `vite build` requires non-localhost `https://` `VITE_API_BASE_URL` in production mode after Phase 7.9). No third-party router or state library.
- **Backend (`backend/`):** Python + FastAPI `0.165.2` + Uvicorn `0.55.0` (`main.py`, `database.py`, `notifications.py`, `pdf_generator.py`).
  - Phase 7.9 security hardening (`resolve_secret_key`, strict CORS, `TrustedHostMiddleware`, in-memory rate limiting, `refund.failed` out-of-order guard) is implemented in `backend/main.py` (`21/21` isolated test suites, `79/79` tests passed).
  - **Staging Runtime Caveat (`Requires approval`):** Running staging backend `task-2784` (`127.0.0.1:8001`, started `2026-12-10T05:43:20Z`) has **not** been restarted yet and still serves pre-7.9 code; frontend `task-2563` (`localhost:5174`) runs locally; Cloudflare Quick Tunnel `task-2824` is stopped.
- **Database (`SQLite`):** Local file-based SQLite (`shopease.db`: `471,040` bytes, `45` tables, `56` indexes, `integrity=[('ok',)]`, `fk=[]`; `staging_shopease.db`: `524,288` bytes, `47` tables, `64` indexes, `integrity=[('ok',)]`, `fk=[]`). Production `shopease.db` does not yet have `document_sequences` & `payment_receipts`.
- **Storage & Notifications:** Backend stores external `image_url` strings only (`UploadFile` absent); Email/SMS/WhatsApp adapters exist in `notifications.py` (`configured=false`); custom pure-Python `pdf_generator.py` uses Type1 `/Helvetica` (`latin-1`).
- **Git Status:** Local `master` branch with no remote (`git remote -v` empty). `.env`, `backend/.env`, `backend/.env.*`, and `staging_shopease.db*` are Git-ignored.

---

## 2. Recommended Production Architecture (`Proposed` — Beginner-Friendly Overview)

```text
Customer / Store Admin Browser
        │  HTTPS (TLS 1.3 via Cloudflare DNS & CDN)
        ├───────────────────────────────────────────┐
        ▼                                           ▼
Cloudflare Pages (React SPA)              Cloudflare R2 (Product Images / Docs)
        │  HTTPS JSON API (VITE_API_BASE_URL)
        ▼
FastAPI Backend Container (Fly.io Mumbai `bom` OR Render Singapore)
        ├──► Managed PostgreSQL (Neon AWS Mumbai OR Render Postgres Singapore)
        ├──► Razorpay Payment Gateway (API + Authenticated HTTPS Webhooks)
        └──► Transactional Email / SMS (TRAI DLT) / WhatsApp Business API
```

### How Components Communicate
1. **Customer Browser <-> Cloudflare Pages:** Serves fast static HTML/CSS/JS over HTTPS globally. Does **not** hold secrets.
2. **Browser <-> FastAPI Backend:** React calls `https://api.<yourdomain>/api/...` using JWT Bearer tokens (`Authorization`) and strict CORS (`https://<yourdomain>`).
3. **FastAPI <-> Managed PostgreSQL:** Backend executes parameterized SQL over SSL (`sslmode=require`) with connection pooling (`PgBouncer`), preserving atomic stock, orders, invoices, and payments.
4. **FastAPI <-> Razorpay:** Backend creates Razorpay orders server-side (`RAZORPAY_KEY_SECRET`), verifies HMAC-SHA256 checkout signatures, and validates incoming Razorpay HTTPS webhooks (`X-Razorpay-Signature`, `RAZORPAY_WEBHOOK_SECRET`).
5. **FastAPI / Browser <-> Cloudflare R2:** Admin uploads product images via an authenticated backend presigned URL or upload API (`Requires technical implementation`) to R2, and storefront browsers load images over HTTPS with zero egress cost.

---

## 3. Hosting Provider & Domain Comparison (2026 Researched Estimates)

### A. Frontend Hosting
| Provider | Free Tier & Commercial Terms | Paid Tier | Pros / Cons for Sri Sai Balaji |
|---|---|---|---|
| **Cloudflare Pages** *(Recommended)* | **$0/mo** — Commercial use allowed; unlimited static bandwidth; 500 builds/mo | Workers Paid $5/mo (if needed later) | Zero traffic-spike bills; integrates natively with DNS & R2. |
| **Netlify** | **$0/mo** — Commercial use allowed; 300 credits/mo **hard stop** (site pauses if exceeded) | Personal $9/mo / Pro $20/mo | Hard-stop pause risk if image/traffic exceeds 300 credits. |
| **Vercel** | **$0/mo Hobby forbids commercial use** | Pro **$20/mo** per seat | Too expensive ($20/mo minimum) just to host a Vite static SPA commercially. |

### B. Backend Hosting (FastAPI Container)
| Provider | Pricing (Monthly Est.) | India Latency / Region | Cold Starts & Limitations |
|---|---|---|---|
| **Fly.io** *(Recommended for India)* | **$3.69/mo** (`shared-cpu-1x`, 512 MB RAM) or **$6.70/mo** (1 GB RAM) + ~$0.12/GB India egress | **Native Mumbai (`bom`)** (~<20 ms in Telangana/India) | Pay-as-you-go; no forced sleep when `min_machines_running = 1`. |
| **Render** *(Simplest UI)* | Free sleeps after 15 min (bad for checkout/webhooks); Always-on Starter **$7/mo** (512 MB RAM) | **Singapore** (~50–120 ms from India; no India region) | Fixed predictable billing; zero Docker expertise required. |
| **Railway** | Free trial / $1 credit; Hobby **$5/mo** minimum -> typically **$15–$30/mo** with DB | US/EU/Singapore | Second-by-second CPU/RAM billing can grow unpredictably. |

### C. Managed PostgreSQL
| Provider | Free Tier & Catch | Paid Tier | Connection Pooling & Backups |
|---|---|---|---|
| **Render Managed PostgreSQL** *(Recommended if backend is on Render)* | Free DB **deletes after 30 days** & has no backups/pooling *(DO NOT USE FOR PROD)* | **$6+/mo** + ~$0.30/GB/mo | Built-in **PgBouncer** (port `6432`, 100+ base connections); automated continuous backups + **PITR**. |
| **Neon** *(Recommended with Fly.io Mumbai)* | **Permanent Free:** `1 GB` storage, `100` CU hrs/mo (scales to zero when idle) | Usage-based Launch/Scale (~$19+/mo when 24/7 busy) | Serverless pooler built in; instant branching; AWS `ap-south-1` (Mumbai) region supported. |
| **Supabase** | Free `500 MB` DB, **pauses after 7 days inactivity** | Pro **$25/mo** | Good all-in-one, but Pro jump ($25/mo) is pricier for pure Postgres. |

### D. Object Storage (Product Images & DB Exports)
- **Cloudflare R2** *(Recommended)*: Permanent free tier (**10 GB** storage, 1M Class A writes, 10M Class B reads/mo, **$0.00 egress**); `$0.015/GB/mo` beyond 10 GB.
- **Amazon S3**: 12-month limited free tier (5 GB), `$0.023/GB/mo` + **$0.09/GB egress** after 100 GB.

### E. Domain Strategy (`.in` vs `.com`) — `Requires purchase & owner choice`
- **`.in` Domain (Recommended for Medak/Indian grocery identity):** ~**₹500–₹1,000/year** (~₹42–₹85/mo) via accredited registrars (Porkbun, BigRock, Hostinger). *(Note: Cloudflare Registrar does **not** support `.in` registration/transfers, though you can still point `.in` nameservers to Cloudflare Free DNS for HTTPS/CDN.)*
- **`.com` Domain:** **$11.17/year** (~₹950–₹980/yr at Cloudflare Registrar wholesale, no renewal markup).

### F. Estimated Total Monthly & Annual Cost (Commercial Always-On Stack)
- **Lean Launch Stack (Fly.io Mumbai 512 MB `$3.69/mo` + Cloudflare Pages `$0` + Cloudflare R2 `$0` + Neon Free Postgres `$0` + `.in` domain `~₹750/yr`):**
  - **~₹400 – ₹600 / month** (**~₹4,800 – ₹7,200 / year**), scaling cleanly to ~₹1,500–₹2,200/mo once moving to paid Postgres (`Neon Launch` / `Render Postgres $6+`).
- **Predictable All-Render Stack (Render Starter `$7/mo` + Render Managed Postgres `$6+/mo` + Cloudflare Pages `$0` + R2 `$0` + Domain):**
  - **~₹1,200 – ₹1,800 / month** (~$14–$20/mo, **~₹14,400 – ₹21,600 / year**).

---

## 4. SQLite-to-PostgreSQL Migration Audit (`Requires technical implementation & approval`)

Static audit across `backend/database.py`, `backend/main.py`, and `backend/notifications.py` found:
- **SQL Dialect Counts:**
  - `?` parameter placeholders: **`1,153`** (`database.py`: 75, `main.py`: 1,025, `notifications.py`: 53) -> Postgres `%s` (or a query-adapter layer).
  - `AUTOINCREMENT`: **`44`** (`database.py`) -> Postgres `GENERATED BY DEFAULT AS IDENTITY` + `setval()` after import.
  - `CURRENT_TIMESTAMP`: **`106`** -> valid in Postgres, paired with `TIMESTAMPTZ` or UTC ISO text normalization.
  - `BEGIN IMMEDIATE`: **`35`** (`database.py`: 1, `main.py`: 32, `notifications.py`: 2) -> Postgres transaction + `SELECT ... FOR UPDATE` row-level locks on `product_variants`, `orders`, `payments`, `refunds`, and `document_sequences`.
  - `INSERT OR IGNORE`: **`20`** (`12` + `5` + `3`) -> Postgres `INSERT ... ON CONFLICT DO NOTHING`.
  - `PRAGMA ` statements: **`18`** (`database.py`) -> replace schema inspection with `information_schema.columns` / Alembic or versioned SQL migrations.
  - `COLLATE NOCASE`: **`17`** (`database.py`: 3, `main.py`: 14) -> Postgres `CITEXT` or `LOWER(col)` expressions + functional indexes (`UNIQUE(LOWER(email))`).
  - `datetime(` / `strftime(`: **`4`** (`main.py`: 3, `notifications.py`: 1) -> Postgres `NOW()`, `MAKE_INTERVAL()`, `TO_CHAR()`.
  - `cursor.lastrowid` / `conn.execute(`: **`223`** occurrences in `main.py` -> Postgres `INSERT ... RETURNING id`.
  - **Booleans & Numbers:** SQLite `INTEGER (0/1)` flags (`is_active`, `is_default`, `signature_verified`, `is_read`) and `REAL` money fields -> map cleanly to `SMALLINT`/`BOOLEAN` and `NUMERIC(12,2)` (for financial accuracy) or `DOUBLE PRECISION` with consistent serialization.
- **Data Preservation Scope:** Covers all 47 entities (users/staff/RBAC, categories/products/variants, carts, orders/items/tracking, payments/refunds/webhooks, invoices/items/payment_receipts/document_sequences, POS sales/items, stock movements, delivery areas, discounts/loyalty ledger, notifications/outbox/templates/preferences, support tickets/messages, store settings, homepage content, audit logs).

---

## 5. Production Security, Reliability & Telugu Multilingual Readiness

### Security Checklist
- `Already implemented`: PBKDF2-SHA256 (`310,000` iterations), fail-closed `SHOPEASE_SECRET_KEY` (`>=32` chars), non-wildcard HTTPS `SHOPEASE_CORS_ORIGINS`, `TrustedHostMiddleware`, Razorpay HMAC signature + paise/`INR` checks + `webhook_events` idempotency + `refund.failed` out-of-order guard, parameterized queries, frontend `VITE_API_BASE_URL` HTTPS build guard.
- `Requires technical implementation before multi-worker prod`:
  1. **Distributed Rate Limiting:** Replace or augment Phase 7.9 process-local `SlidingWindowRateLimiter` with Cloudflare WAF Rate Limiting rules (free tier covers basic rules) and/or Redis-backed limits (`--no-proxy-headers` or strict `--forwarded-allow-ips` for trusted Cloudflare/proxy IPs).
  2. **Product Image Upload Security:** Build authenticated `products.create/update` presigned R2 upload URL endpoint validating MIME (`image/jpeg`, `image/png`, `image/webp`), max size (e.g. `2 MB`), and no public bucket listing.
  3. **Dependency Audit & Health:** Run `pip-audit` (currently not installed) and configure Render/Fly health checks (`GET /api/health` + DB connectivity probe).

### Telugu (`te-IN`) & English (`en-IN`) Multilingual Readiness (`Pending Approval`)
- **Frontend Fonts & Layout:** Needs `"Noto Sans Telugu", "Nirmala UI", "Gautami"` CSS fallbacks and responsive width testing (`375×812`).
- **Database Unicode Storage:** PostgreSQL (`UTF8` default) and SQLite both store Telugu Unicode cleanly (`TEXT`/`VARCHAR`).
- **Notifications:** `notifications.py` / email / WhatsApp / SMS UTF-8 encoding works natively (`TRAI DLT` SMS templates must be pre-approved in Telugu & English separately before enabling SMS).
- **PDF Limitation (`pdf_generator.py`):** Currently uses PDF Type1 `/Helvetica` + `latin-1`, which replaces Telugu characters with `?`. Requires either Option A (Unicode PDF library + `NotoSansTelugu.ttf`, pending approval) or Option B (English `.pdf` + Telugu HTML print modal `PrintableDocumentModal.jsx`).

---

## 6. Business Information Still Required From Owner (`Requires business information`)
Verified empty or default in `backend/shopease.db`:
- Domain name choice (`.in` / `.com`)
- `contact_phone`, `support_email`, `website_url`, `logo_url`
- `operating_hours` (`hours_configured=false` currently)
- `invoice_contact`, `invoice_gstin`, `invoice_legal_name`, `invoice_tax_enabled`, `invoice_terms`
- Policy texts (`delivery_policy`, `pickup_policy`, `cancellation_policy`, `return_policy`, `refund_policy`, `privacy_policy_url`, `terms_url`)
- Final village list, area-wise delivery charges, and free-delivery thresholds in `delivery_areas` (only `Medak Town 502110` exists now)
- Real grocery product catalog, variants, SKUs, MRPs, selling prices, opening stock, and product images
- Razorpay business KYC & Live Mode approval; optional SMTP / TRAI-DLT SMS / WhatsApp Business credentials.

---

## 7. Remaining Blockers Before Go-Live
1. **Unrestarted Staging Backend (`task-2784`):** Still running pre-7.9 code (`Requires approval` to restart).
2. **`pip-audit` Not Run:** Security package audit unexecuted (`Requires approval` to install/run).
3. **PostgreSQL Refactor & Data Migration:** Backend SQLite coupling (`1,153` `?` placeholders, `35` `BEGIN IMMEDIATE`, etc.) must be adapted and tested on a disposable PostgreSQL DB (`Requires technical implementation & approval`).
4. **Object Storage for Images:** `image_url` upload pipeline to R2 (`Requires technical implementation & approval`).
5. **Unverified Real Razorpay Test-Mode Checkout & Webhooks:** Postponed browser checkout/webhook QA must pass end-to-end on HTTPS staging before Live Mode (`Requires separate QA execution`).
6. **Multilingual (`te-IN` / `en-IN`) Decision:** Pending owner approval before vs. after initial launch.
7. **Owner Business Details, Domain & Hosting Purchases:** All purchases require explicit owner action/approval.
