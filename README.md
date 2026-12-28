# Sri Sai Balaji Kirana and General Stores — ShopEase (Academic Demo)

Bilingual (**Telugu `te-IN` primary** & **English `en-IN` secondary**) full-stack e-commerce, store operations, and physical counter POS application for **Sri Sai Balaji Kirana and General Stores** (Medak, Telangana – 502110), internally codenamed **ShopEase**.

> **Academic Demonstration Disclaimer:** This project is deployed exclusively for **academic submission, portfolio presentation, and professor/recruiter evaluation**. All products, customers, orders, and payments are **simulated**. No actual purchases, Razorpay charges, external notifications, or deliveries are processed.

- **Live Demo URL:** *(Pending Phase 11 Deployment)*

---

## Technology Stack

- **Frontend:** React 19, Vite (`frontend/`), custom i18n (`332` keys/locale across `8` namespaces, `te-IN` default + `en-IN` fallback)
- **Backend:** FastAPI, Python 3.14 (`backend/`), `fpdf2` + `uharfbuzz` + SIL-OFL Noto Sans / Noto Sans Telugu PDF generation
- **Database:** Dual SQLite / PostgreSQL adapter (`backend/db_adapter.py`, `psycopg==3.3.11`, `psycopg_pool==3.3.4`, `48`-table PostgreSQL schema in `backend/postgresql/`)
- **Target Zero-Cost Hosting:** Vercel Hobby (Frontend) + Render Free Web Service (Backend) + Neon Free PostgreSQL (Database)

---

## Key Features

- **Bilingual Storefront & Admin (`te-IN` / `en-IN`):** Instant language switching without losing cart or checkout state, Telugu Unicode NFC search, and Telugu `*_te` editing workflows for products, categories, delivery areas, CMS pages, and FAQs.
- **Customer Workflows:** Registration, login, cart & checkout drawer, Home Delivery (Medak serviceability) & Store Pickup, simulated COD checkout, order tracking, support tickets, and downloadable Telugu/English PDF invoices & receipts.
- **Physical Store POS & Shared Inventory:** Counter billing (`CASH`, `UPI`, `CARD`) with real-time shared stock deduction and immutable `stock_movements`.
- **RBAC & Security:** Role-based staff permissions, rate limiting, CORS & TrustedHost enforcement, and `SHOPEASE_DEMO_MODE=true` guards blocking live Razorpay and external email/WhatsApp delivery.

---

## Local Setup & Synthetic Demo Data

> **Security Note:** Never commit `.env` files, database files (`*.db`), or credentials.

### 1. Initialize Isolated Synthetic Demo Database (SQLite)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SHOPEASE_ENV = "test"
$env:SHOPEASE_DB_ENGINE = "sqlite"
$env:SHOPEASE_DB_PATH = "$env:TEMP\shopease_demo.db"
.\.venv\Scripts\python.exe seed_demo_data.py --confirm-demo --generate-local-passwords
```

### 2. Run Backend (`SHOPEASE_DEMO_MODE=true`)

```powershell
$env:SHOPEASE_DEMO_MODE = "true"
$env:SHOPEASE_CORS_ORIGINS = "http://localhost:5174"
$env:RAZORPAY_MODE = "test"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
```

### 3. Run Frontend

```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL = "http://127.0.0.1:8001"
npm run dev -- --host localhost --port 5174
```

---

## Free Cloud Deployment Architecture (Phase 11)

- **Database (Neon Free PostgreSQL):** Create database `shopease_academic_demo`, then run `backend/seed_demo_data.py --confirm-demo` with `SHOPEASE_DB_ENGINE=postgresql`, `DATABASE_URL`, and env-provided demo passwords.
- **Backend (Render Free Web Service):** Root `backend`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, with `SHOPEASE_ENV=production`, `SHOPEASE_DEMO_MODE=true`, `SHOPEASE_DB_ENGINE=postgresql`, `DATABASE_URL`, `SHOPEASE_SECRET_KEY`, `SHOPEASE_ALLOWED_HOSTS`, `SHOPEASE_CORS_ORIGINS`, `RAZORPAY_MODE=test`.
- **Frontend (Vercel Hobby):** Root `frontend`, framework `Vite`, build `npm run build`, output `dist`, SPA rewrites in `frontend/vercel.json`, and `VITE_API_BASE_URL=<backend-https-url>`.

---

## Known Limitations

- Free-tier Render services spin down after inactivity (cold-start delay on first request).
- Ephemeral container filesystems do not persist local uploaded images across restarts; bundled/URL assets and on-demand PDFs are used.
- Payments, refunds, and external SMS/Email/WhatsApp notifications are intentionally disabled in `SHOPEASE_DEMO_MODE=true`.
