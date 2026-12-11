# Sri Sai Balaji Kirana and General Stores — Full-Stack E-Commerce Platform

Full-stack e-commerce, store operations, and physical counter POS application for **Sri Sai Balaji Kirana and General Stores** (Medak, Telangana – 502110), internally codenamed **ShopEase**.

## Project Overview

This platform unifies online grocery and general-store shopping with in-store physical counter billing on top of a shared inventory and order backend:

- **Online Storefront:** Customer browsing, variant selection, delivery-area serviceability checks, cart & checkout, COD and Razorpay online payments, order tracking, invoices, and support.
- **Physical Store Operations:** Counter billing POS with shared online/offline stock deduction, role-based staff access, inventory movements, discounts, loyalty rewards, reports, and printable receipts.

## Technology Stack

- **Frontend:** React, Vite (`frontend/`)
- **Backend:** FastAPI, Python (`backend/`)
- **Development / Staging Database:** SQLite
- **Production Database Preparation:** PostgreSQL compatibility layer (`backend/db_adapter.py`), DDL & reference seeds (`backend/postgresql/`), and SQLite-to-PostgreSQL migration & reconciliation tools
- **Payments:** Razorpay test-mode integration (with Cash on Delivery and POS CASH/UPI/CARD support)
- **Version Control:** Git & private GitHub repository

## Main Features

- **Customer Storefront:** Responsive storefront, category navigation, search, and featured catalog
- **Product Catalogue & Variants:** Multi-variant grocery SKUs (unit, MRP, selling price, variant stock)
- **Shopping Cart & Checkout:** Persistent cart, saved addresses, area-wise delivery charges, free-delivery thresholds
- **Home Delivery & Store Pickup:** Dedicated workflows and status transitions for delivery vs. counter pickup
- **Shared Inventory:** Real-time stock tracking across online orders and physical POS sales with restock, adjustment, and return audit logs
- **POS Counter Billing:** Fast physical-store checkout supporting CASH, UPI, and CARD payments
- **Online Order Management:** Order confirmation, packing, dispatch/pickup readiness, delivery notes, and cancellations
- **Role-Based Staff Permissions (RBAC):** Owner, Manager, Inventory Staff, Order Staff, POS Cashier, and Support Staff roles with granular permissions
- **Discounts & Loyalty Rewards:** Product/variant/bill discounts and loyalty point earning/redemption
- **Payment & Refund Workflows:** Razorpay order creation, HMAC signature verification, webhooks, COD collection tracking, and admin refunds
- **Invoices & Receipts:** Printable/PDF GST-ready customer invoices, payment receipts, refund receipts, and POS receipts
- **Customer Support & Notifications:** Customer support tickets, order status notifications, outbox tracking, and templates
- **Business Reports:** Channel-wise sales, revenue, payment breakdown, and inventory/order reporting

## Repository Structure

```text
ShopEase/
├── backend/
│   ├── main.py                  # FastAPI application and endpoints
│   ├── database.py              # Schema initialization & query helpers
│   ├── db_adapter.py            # Dual SQLite / PostgreSQL compatibility layer
│   ├── notifications.py         # Notification triggers and outbox service
│   ├── pdf_generator.py         # Invoice & receipt PDF generator
│   ├── staging_setup.py         # Isolated staging fixture initializer
│   ├── requirements.txt         # Backend Python dependencies
│   ├── .env.example             # Non-secret environment variable template
│   ├── postgresql/              # PostgreSQL schema, seed data & migration scripts
│   ├── tests/                   # Automated unittest/TestClient suites
│   └── docs/                    # Phase completion, QA, audit, and recovery reports
├── frontend/
│   ├── src/                     # React components, context, API client, and styles
│   ├── public/                  # Static public assets
│   ├── package.json             # Frontend scripts and dependencies
│   └── vite.config.js           # Vite build configuration
├── .gitignore
└── README.md
```

## Local Development Setup

> **Security Note:** Never commit `backend/.env`, real Razorpay keys, JWT secrets, or `.db` database files. Use `backend/.env.example` as a template with your own local staging/test values.

### 1. Backend Setup (Staging Mode)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
# Copy .env.example to .env and configure local staging/test values (never use live credentials locally)
copy .env.example .env
```

Initialize an isolated staging database and start the FastAPI server on `127.0.0.1:8001`:

```powershell
$env:PYTHONPATH = "C:\Users\sudha\ShopEase\backend"
$env:SHOPEASE_ENV = "staging"
$env:SHOPEASE_DB_PATH = "C:\Users\sudha\ShopEase\backend\staging_shopease.db"
$env:SHOPEASE_CORS_ORIGINS = "http://localhost:5174"
$env:RAZORPAY_MODE = "test"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
```

### 2. Frontend Setup

```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL = "http://127.0.0.1:8001"
npm run dev -- --host localhost --port 5174
```

Open `http://localhost:5174` in your browser.

### 3. Running Automated Tests

Tests run against isolated temporary SQLite databases (and skip live PostgreSQL checks unless a disposable test target is configured):

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Project Status

- **Current Status:** Active development / staging recovery complete; **production deployment is NOT complete**.
- **Databases:** Local SQLite development/staging databases are excluded from version control. PostgreSQL migration scripts (`backend/postgresql/`) have been prepared and validated offline, while live PostgreSQL execution and production deployment remain pending.
- **Payments:** Razorpay integration is configured for **TEST MODE** verification only; end-to-end live Razorpay checkout and webhook verification against the public production deployment have not yet been completed.
