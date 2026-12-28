# Sri Sai Balaji Kirana and General Stores — ShopEase

Bilingual (**Telugu `te-IN` primary** and **English `en-IN` secondary**) full-stack e-commerce, store operations, and physical counter Point-of-Sale (POS) web application developed for **Sri Sai Balaji Kirana and General Stores** (Medak, Telangana – 502110), internally codenamed **ShopEase**.

> **Academic Demonstration Notice:** This application is built and deployed exclusively for **academic submission, software engineering portfolio presentation, and recruiter/professor evaluation**. All catalog items, customer accounts, orders, and transactions in the hosted demo are **synthetic**. Real commercial purchases, Razorpay charges, external SMS/Email/WhatsApp notifications, and physical deliveries are **disabled** (`SHOPEASE_DEMO_MODE=true`).

---

## Official Live Website

- **Public Frontend (Vercel Hobby):** https://sri-sai-balaji-ecommerce.vercel.app/
- **Backend Health Endpoint (Render Free):** https://sri-sai-balaji-ecommerce.onrender.com/api/health
- **Source Repository:** https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce

*Note: Because the backend and database run on free hosting tiers (Render Free and Neon Free), the first request after inactivity may experience a brief cold-start delay.*

---

## Problem Statement

Local kirana and general stores frequently manage walk-in counter billing separately from phone/online orders, leading to stock mismatches, manual ledger errors, limited regional-language accessibility for Telugu-speaking customers, and fragmented order/invoice records.

## Proposed Solution

ShopEase integrates a **customer storefront**, **administrative operations dashboard**, and **physical counter POS interface** on top of a **single shared inventory and order database**:

- Unified product, variant, and stock ledger (`stock_movements`) shared across online checkout and in-store POS billing.
- Bilingual **Telugu (`te-IN`)** and **English (`en-IN`)** user experience with state-preserving language switching and Telugu Unicode search.
- On-demand Unicode **A4 PDF invoices and counter receipts** with HarfBuzz Telugu glyph shaping.
- Role-based access control (`customer`, `staff`, `admin`) and explicit academic demonstration isolation guards.

---

## Key Features

### Customer Module
- **Catalog & Discovery:** Category filtering, sorting, pagination, English and Telugu Unicode search, variant/unit pricing, and live stock availability.
- **Shopping Cart & Checkout:** Persistent cart drawer, quantity updates, Medak delivery-area serviceability / free store-pickup selection, and simulated Cash-on-Delivery (COD) checkout. *(Note: Live COD order submission was deferred during Step 11.5 verification.)*
- **Orders & Support:** Order history, status tracking, cancellation/reorder endpoints, customer support tickets, and downloadable PDF invoices.

### Admin Module
- **Operations Dashboard:** Store metrics, order management, and tracking updates.
- **Catalog & Inventory:** Bilingual (`*_te`) product and category editing, variant management, real-time stock quantities, and immutable stock-movement history.
- **User & Store Controls:** Role visibility, delivery areas, store settings, and notification/support workflows.

### POS Module
- **Counter Billing:** Staff-authenticated POS interface (`/admin/pos`) with product lookup, quantity/price calculation, shared inventory deduction, and `CASH`/`UPI`/`CARD` recording. *(Note: Live POS sale finalization was deferred during Step 11.5 verification.)*
- **Receipts:** Counter sale history and downloadable bilingual PDF receipts.

### Platform & Localization
- **Bilingual i18n (`te-IN` / `en-IN`):** `332` translation keys per locale across `8` namespaces (`frontend/src/i18n/`), defaulting to Telugu with English fallback.
- **Native PDF Generation:** `fpdf2` + `uharfbuzz` with bundled Noto Sans and Noto Sans Telugu fonts (`backend/assets/fonts/`).
- **Academic Isolation:** Backend `SHOPEASE_DEMO_MODE=true` blocks real Razorpay gateway calls (`HTTP 403`) and external email/WhatsApp delivery.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React (`^19.3.1`), Vite (`^8.4.0`), `@vitejs/plugin-react` (`^6.3.0`), custom CSS, custom React Context i18n (`te-IN` / `en-IN`) |
| **Backend** | Python (`3.14.2` on Render), FastAPI (`0.165.2`), Uvicorn (`0.55.0`), Starlette middleware (`CORSMiddleware`, `TrustedHostMiddleware`) |
| **Database** | PostgreSQL (`Neon Free`, `48`-table schema) in cloud demo; SQLite (`backend/db_adapter.py`) for local dev/testing |
| **PG Driver & Pooling** | `psycopg[binary]==3.3.11`, `psycopg-pool==3.3.4` |
| **Authentication & RBAC** | Bearer JWT tokens (`SHOPEASE_SECRET_KEY`), password hashing, role guards (`customer`, `staff`, `admin`) |
| **PDF Generation** | `fpdf2==2.9.0`, `uharfbuzz==0.57.0`, Noto Sans & Noto Sans Telugu TTF fonts |
| **Testing & Linting** | Python `unittest` (`backend/tests/`), Playwright browser E2E, `oxlint` (`^1.94.0`) |
| **Cloud Hosting** | Vercel Hobby (Frontend), Render Free Web Service (Backend), Neon Free (PostgreSQL), GitHub (Source) |

---

## System Architecture

```mermaid
flowchart LR
    U["Customer / Admin / POS Browser"] -->|HTTPS| V["Vercel Hobby<br/>React + Vite SPA"]
    V -->|"REST API (HTTPS + CORS + Bearer JWT)"| R["Render Free<br/>FastAPI + Uvicorn<br/>TrustedHost + Demo Guards"]
    R -->|"psycopg_pool (SSL)"| N["Neon Free PostgreSQL<br/>shopease_academic_demo<br/>(Role: shopease_demo_app)"]
    R -->|"fpdf2 + uharfbuzz"| P["On-Demand A4 PDF<br/>Invoices & POS Receipts"]
```

- **Frontend (`frontend/`):** Renders storefront, admin, and POS routes; enforces HTTPS `VITE_API_BASE_URL` in production builds (`vite.config.js`, `src/api/client.js`); sends `Authorization` and `X-Language` headers.
- **Backend (`backend/`):** Validates `Host` headers (`TrustedHostMiddleware`) and origins (`CORSMiddleware`), enforces rate limits and RBAC, executes business logic, generates PDFs, and blocks external payment/notification side effects when `SHOPEASE_DEMO_MODE=true`.
- **Database (`backend/db_adapter.py`):** Abstracts SQLite (local) and PostgreSQL (`psycopg_pool` on Neon) behind a unified connection/query interface.

---

## Repository Structure

```text
ShopEase/
├── .gitignore
├── README.md
├── documentation/               # Reserved folders for screenshots, diagrams & PDFs
├── backend/
│   ├── .env.example
│   ├── main.py                  # FastAPI app, middleware, REST endpoints, demo guards
│   ├── database.py              # DB connection wrapper, staging safety guards
│   ├── db_adapter.py            # Dual SQLite / PostgreSQL + psycopg_pool adapter
│   ├── i18n.py                  # Backend localization & X-Language resolution
│   ├── notifications.py         # Email/SMS/WhatsApp adapters (demo-mode guarded)
│   ├── pdf_generator.py         # Unicode A4 PDF generator (fpdf2 + uharfbuzz)
│   ├── seed_demo_data.py        # Idempotent synthetic demo seeder (SQLite/PostgreSQL)
│   ├── requirements.txt         # Pinned Python dependencies
│   ├── assets/fonts/            # NotoSans & NotoSansTelugu TTFs + license file
│   ├── docs/                    # Phase audits & Phase 11 deployment report
│   ├── postgresql/              # schema.sql, seed_reference_data.sql, migration scripts
│   └── tests/                   # Backend & PostgreSQL regression tests
└── frontend/
    ├── .env.example
    ├── package.json
    ├── package-lock.json
    ├── vercel.json              # SPA rewrite rules for client-side routing
    ├── vite.config.js           # Vite config + production HTTPS API URL guard
    ├── index.html
    ├── public/                  # favicon.svg, icons.svg
    └── src/
        ├── App.jsx              # Client-side router & role route guards
        ├── api/client.js        # Fetch wrapper, JWT storage, X-Language header
        ├── context/             # AuthContext, CartContext
        ├── i18n/                # LanguageContext, translation dictionaries (te-IN, en-IN)
        ├── components/          # Storefront, Cart, Checkout, Admin, POS UI pages
        └── utils/               # Razorpay client helper & formatters
```

---

## Database Architecture

- **Cloud Demonstration Database:** `48` tables in `backend/postgresql/schema.sql` (`47` application tables + `schema_migrations`), seeded with `20` bilingual products, `6` categories, `5` synthetic user accounts, `22` `te-IN` notification template translations, sample order `ORD-DEMO-0001`, and sample POS sale `POS-DEMO-0001` via `backend/seed_demo_data.py`.
- **Core Entities & Relationships:**
  - `users` → `orders`, `user_addresses`, `support_tickets`, `notifications`
  - `categories` → `products` → `product_variants` → `cart_items`, `order_items`, `in_store_sale_items`
  - `orders` → `order_items`, `payments`, `payment_receipts`, `refunds`, `order_tracking_events`
  - `in_store_sales` → `in_store_sale_items`, `stock_movements` (shared inventory ledger with online `orders`)
- **Migration & Adapter Support:** Local development supports SQLite via `SHOPEASE_DB_ENGINE=sqlite`, while cloud deployment uses PostgreSQL (`SHOPEASE_DB_ENGINE=postgresql`) with `backend/postgresql/init_postgres_schema.py` and `backend/postgresql/migrate_sqlite_to_postgres.py`.

---

## Local Installation and Setup

### Prerequisites
- Python `3.11+` (deployed on `3.14.2`)
- Node.js `20+` LTS and `npm`
- Git

### 1. Clone Repository
```bash
git clone https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce.git
cd sri-sai-balaji-ecommerce
```

### 2. Backend Setup (Isolated Local SQLite Demo)
**Windows PowerShell:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

$env:SHOPEASE_ENV = "staging"
$env:SHOPEASE_DB_ENGINE = "sqlite"
$env:SHOPEASE_DB_PATH = "$env:TEMP\shopease_local_demo.db"
$env:SHOPEASE_DEMO_MODE = "true"
$env:RAZORPAY_MODE = "test"
$env:SHOPEASE_CORS_ORIGINS = "http://localhost:5173"
$env:SHOPEASE_ALLOWED_HOSTS = "localhost,127.0.0.1"
$env:SHOPEASE_SECRET_KEY = "replace-with-a-local-random-secret-key-at-least-32-chars"

.\.venv\Scripts\python.exe seed_demo_data.py --confirm-demo --generate-local-passwords
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

export SHOPEASE_ENV=staging
export SHOPEASE_DB_ENGINE=sqlite
export SHOPEASE_DB_PATH=/tmp/shopease_local_demo.db
export SHOPEASE_DEMO_MODE=true
export RAZORPAY_MODE=test
export SHOPEASE_CORS_ORIGINS=http://localhost:5173
export SHOPEASE_ALLOWED_HOSTS=localhost,127.0.0.1
export SHOPEASE_SECRET_KEY=replace-with-a-local-random-secret-key-at-least-32-chars

.venv/bin/python seed_demo_data.py --confirm-demo --generate-local-passwords
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
```
**Windows PowerShell:**
```powershell
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000"
npm run dev -- --host localhost --port 5173
```
**macOS / Linux:**
```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- --host localhost --port 5173
```
- **Local Frontend:** `http://localhost:5173`
- **Local Backend:** `http://127.0.0.1:8000/api/health`

*(Developers should never point local test runs at the hosted demonstration database.)*

---

## Environment Configuration

| Variable | Side | Purpose | Placeholder / Example |
| --- | --- | --- | --- |
| `SHOPEASE_ENV` | Backend | Runtime mode (`development`, `staging`, `production`) | `staging` |
| `SHOPEASE_DEMO_MODE` | Backend | Enables academic isolation (blocks Razorpay, email, WhatsApp) | `true` |
| `SHOPEASE_DB_ENGINE` | Backend | Selects `sqlite` or `postgresql` | `postgresql` |
| `DATABASE_URL` | Backend | PostgreSQL connection string when `SHOPEASE_DB_ENGINE=postgresql` | `postgresql://<user>:<password>@<host>/<db>?sslmode=require` |
| `SHOPEASE_DB_PATH` | Backend | SQLite path (staging guard rejects default `shopease.db`) | `/tmp/shopease_academic_demo.db` |
| `SHOPEASE_SECRET_KEY` | Backend | JWT signing key (≥32 chars required in production) | `<random-32-plus-char-secret>` |
| `SHOPEASE_ALLOWED_HOSTS` | Backend | Comma-separated `TrustedHostMiddleware` allowlist | `your-api.onrender.com,localhost,127.0.0.1` |
| `SHOPEASE_CORS_ORIGINS` | Backend | Comma-separated `CORSMiddleware` origin allowlist | `http://localhost:5173,https://your-app.vercel.app` |
| `RAZORPAY_MODE` | Backend | Enforces test mode (`test`) | `test` |
| `VITE_API_BASE_URL` | Frontend | Backend base URL (HTTPS required in prod; **no** `/api` suffix) | `https://your-api.onrender.com` |

*Note for Step 12.2 cleanup: `backend/.env.example` currently contains a Windows-specific `SHOPEASE_DB_PATH` example and predates the PostgreSQL/demo-mode variables; it is scheduled for review in Step 12.2.*

---

## API Documentation

FastAPI provides interactive OpenAPI docs locally at `/docs` and `/redoc` when running the backend. Representative endpoints:

- **Health:** `GET /api/health`
- **Authentication:** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`
- **Catalog:** `GET /api/products` (supports `?search=` in English/Telugu), `GET /api/products/{product_id}`, `GET /api/products/{product_id}/variants`, `GET /api/categories`
- **Customer Orders:** `POST /api/orders/checkout`, `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`, `GET /api/orders/{order_id}/tracking`, `GET /api/orders/{order_id}/invoice` (Auth: Customer)
- **Payments (Demo-Guarded):** `POST /api/payments/razorpay/create/{order_id}`, `POST /api/payments/razorpay/verify/{order_id}` (blocked in `SHOPEASE_DEMO_MODE=true`)
- **Admin & Inventory:** `GET /api/admin/dashboard`, `GET/POST /api/admin/products`, `GET/POST /api/admin/categories`, `GET /api/admin/orders`, `PUT /api/admin/orders/{order_id}/tracking` (Auth: Admin/Staff)
- **POS:** `GET /api/admin/inventory/in-store-sales`, `GET /api/admin/inventory/in-store-sales/{sale_id}` (Auth: Admin/Staff)
- **PDF Invoices & Receipts:** `GET /api/orders/{order_id}/invoice/pdf`, `GET /api/admin/orders/{order_id}/invoice/pdf`, `GET /api/admin/inventory/in-store-sales/{sale_id}/receipt/pdf` (supports `X-Language: te-IN` / `en-IN`)

---

## Testing and Verification

Verification evidence is documented in [backend/docs/phase11_final_academic_demo_deployment_report.md](backend/docs/phase11_final_academic_demo_deployment_report.md):

- **Live API Testing (`https://sri-sai-balaji-ecommerce.onrender.com`):** Verified `/api/health` (`200`, `demo_mode=true`, CORS `Access-Control-Allow-Origin` matching Vercel), `20` catalog products, English (`4`) and Telugu (`2`) search, empty search (`0`), invalid login (`401`), unauthenticated admin access (`401`), role logins (`200`), customer→admin RBAC rejection (`403`), customer order history (`200`), and POS sales retrieval (`200`).
- **Live Browser E2E (Playwright against `https://sri-sai-balaji-ecommerce.vercel.app/`):** Verified homepage load (`0` console errors, `0` page errors, `0` failed requests, `0` localhost requests), Telugu/English switching and reload persistence, Telugu UI search, cart add, Admin/POS UI loading, zero horizontal overflow at `1440×900`, `768×1024`, and `390×844`, and SPA route refresh (`/delivery-policy`).
- **Visual PDF Inspection:** Visually verified live-downloaded `en-IN` invoice (`30,858` bytes), `te-IN` invoice (`34,502` bytes), and `te-IN` POS receipt (`35,894` bytes) rendered on Render Linux with crisp Telugu HarfBuzz shaping.
- **Local Verification:** Verified `main.razorpay_request()` returns `HTTP 403` and `notifications._send_email()` / `_send_whatsapp()` return disabled messages under `SHOPEASE_DEMO_MODE=true`.
- **Deferred Live Tests:** Live COD checkout submission and live POS sale finalization were intentionally deferred by user decision to preserve the synthetic demo database.

---

## Security and Academic Demonstration Safeguards

- **Authentication & RBAC:** JWT bearer authentication with role checks across customer, staff, and admin endpoints.
- **Transport & Origin Controls:** HTTPS via Vercel/Render/Neon, explicit `CORSMiddleware` allowlist, and `TrustedHostMiddleware` without wildcards.
- **Least-Privilege Cloud Role:** Render connects to Neon `shopease_academic_demo` using restricted role `shopease_demo_app`.
- **Demo Isolation (`SHOPEASE_DEMO_MODE=true`):** Blocks live Razorpay API calls (`403`) and disables external email/WhatsApp sending; SMS credentials are unconfigured. Real purchases, payments, and deliveries are **not** supported.

---

## Cloud Deployment

- **Frontend:** Vercel Hobby (`Root Directory: frontend`, `Vite`, `dist`, SPA rewrites in `frontend/vercel.json`, `VITE_API_BASE_URL` pointing to Render).
- **Backend:** Render Free Web Service (`Root Directory: backend`, `uvicorn main:app --host 0.0.0.0 --port $PORT`, `SHOPEASE_DEMO_MODE=true`, `SHOPEASE_DB_ENGINE=postgresql`).
- **Database:** Neon Free PostgreSQL (`shopease_academic_demo`).
- **Mandatory Hosting Expenditure:** **₹0/month**, subject to free-tier cold starts and usage limits.

---

## Known Limitations

1. Live COD checkout submission was deferred; cart addition was verified.
2. Live POS sale finalization was deferred; read-only POS sales and UI were verified.
3. The Razorpay `HTTP 403` demo-mode guard was verified locally; on the live deployment, testing the existing COD order returned `HTTP 400` (`This order was not placed using Razorpay`), which is not direct proof of the live `403` guard.
4. One initial cold-start `GET /api/products` request returned `HTTP 500`, followed immediately by `HTTP 200` responses (suspected Neon Free scale-to-zero wake-up; root cause unconfirmed).
5. Product cards use intentional letter-based placeholders (`image_url` is unset for the 20 synthetic items).
6. Certain synthetic products display bare `'g'`/`'ml'` unit labels alongside pack prices (minor presentation item).
7. Homepage copy mentions Razorpay and home delivery alongside the footer academic demonstration notice.
8. Telugu technical rendering was verified, without an independent human linguistic audit.
9. Free-tier hosting cold starts, usage caps, and availability limits apply; the project is **not** commercially production-ready.

---

## Official Project Documentation (PDF Reports)

- [01 — Complete Project Documentation](documentation/pdf/01_Complete_Project_Documentation.pdf)
- [02 — Technical Architecture and Design](documentation/pdf/02_Technical_Architecture_and_Design.pdf)
- [03 — Testing and Deployment Report](documentation/pdf/03_Testing_and_Deployment_Report.pdf)
- [04 — User Manual](documentation/pdf/04_User_Manual.pdf)
- [Documentation Index](documentation/README.md)

---

## Screenshots and Demonstration Video

*Screenshots and a walkthrough demonstration video are scheduled for **Step 12.3** and will be linked here once prepared.*

---

## Developer Information

- **Developer:** P. Sri Hasini (Sri Hasini Padakanti)
- **Degree:** B.Tech — Computer Science and Engineering
- **Institution:** B.V. Raju Institute of Technology
- **GitHub:** https://github.com/srihasinipadakanti5DK

---

## Licensing and Attribution

- **Project License:** No repository-wide open-source `LICENSE` file has been selected yet; license selection and third-party redistribution review are reserved for **Step 12.2** prior to making the repository public.
- **Third-Party Font Attribution:** Bundled Noto Sans and Noto Sans Telugu font files in `backend/assets/fonts/` include their accompanying license notice at [backend/assets/fonts/OFL.txt](backend/assets/fonts/OFL.txt) (Apache License, Version 2.0).
