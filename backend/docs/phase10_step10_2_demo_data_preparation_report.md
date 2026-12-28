# Phase 10, Step 10.2 — Synthetic Demonstration Data Preparation Report

**Project:** Sri Sai Balaji Kirana and General Stores — ShopEase  
**Date:** 2026-12-28  
**Scope:** Academic demonstration dataset preparation (NOT commercial operation)

---

## 1. Reusable Seed Mechanism & Existing Fixtures Reused

- **Seed Script:** [backend/seed_demo_data.py](file:///C:/Users/sudha/ShopEase/backend/seed_demo_data.py)
- **Reused Application Mechanisms:**
  - `database.init_db()` (all `47` application tables, RBAC roles/permissions, `22` `te-IN` `notification_template_translations`, CMS pages, FAQs, `store_settings`, `invoice_settings`, `document_sequences`).
  - `db_adapter.insert_returning_id()` (SQLite + PostgreSQL compatible).
  - `main.hash_password()` and `notifications.enqueue_notification()`.
- **PostgreSQL Compatibility Status:** Source-level compatible via `db_adapter` and `ON CONFLICT` clauses; **not** executed against live PostgreSQL during Step 10.2 (SQLite isolated verification only).

---

## 2. Isolated Demo Database & Safeguards

- **Verified Demo DB Path:** `C:\Users\sudha\.gemini\antigravity\brain\dbdb3719-9ac2-47de-b611-27a115d96905\scratch\shopease_academic_demo.db`
- **Isolation Safeguards:**
  - `_validate_safe_target()` refuses `shopease.db`, `staging_shopease.db`, empty `SHOPEASE_DB_PATH`, or any PostgreSQL URL containing production tokens (`prod`, `production`, `live`, `primary`, `shopease_real`).
  - Idempotent: checks `demo_admin@shopease-demo.local` and returns `{"status": "already_seeded"}` on repeat runs.
  - Academic demo notice persisted in `store_settings` (`delivery_info_notice`):
    `"Academic demonstration project. Orders and payments are simulated. No actual purchases or deliveries are processed."`

---

## 3. Seeded Synthetic Entity Counts

| Entity | Count | Details |
|---|---:|---|
| `users` | 5 | 1 Demo Admin (`admin`), 1 Demo POS Staff (`admin` + `pos_cashier` role), 3 fictional customers (`te-IN` & `en-IN`) |
| `categories` | 9 | 3 baseline + 6 bilingual (`te-IN`/`en-IN`) Kirana categories |
| `products` / `product_variants` | 25 / 25 | 5 baseline + 20 bilingual Telugu/English Kirana groceries |
| `delivery_areas` | 3 | Medak Town (`502110`), Ramayampet (`502101`), Toopran (`502334`) with `area_name_te` |
| `discounts` | 1 | `DEMO10` (10% off above ₹100) |
| `orders` / `invoices` | 1 / 1 | `ORD-DEMO-0001` (COD, `confirmed`) & `INV-DEMO-0001` |
| `in_store_sales` | 1 | `POS-DEMO-0001` (`CASH`) |
| `stock_movements` | 22 | 20 initial restocks + 1 `online_sale` (`-2`) + 1 `in_store_sale` (`-1`) |
| `support_tickets` / `notifications` | 1 / 1 | `TKT-DEMO-0001` (Telugu) & 1 Telugu `order_placed` notification |

---

## 4. Seed Execution & Credential Setup Instructions

Never hardcode or commit passwords. Set environment variables before running:

```powershell
$env:SHOPEASE_ENV="test"
$env:SHOPEASE_DB_ENGINE="sqlite"
$env:SHOPEASE_DB_PATH="C:\path\to\isolated_demo.db"
$env:DEMO_ADMIN_PASSWORD="<choose-admin-password>"
$env:DEMO_STAFF_PASSWORD="<choose-staff-password>"
$env:DEMO_CUSTOMER_PASSWORD="<choose-customer-password>"
& ".\backend\.venv\Scripts\python.exe" backend\seed_demo_data.py
```

For quick local-only ephemeral passwords without setting env vars, pass `--generate-local-passwords`.

---

## 5. Verification & Remaining Public Demo Safety Requirements

- **First run:** `{'status': 'seeded', 'products': 20, 'categories': 6}`.
- **Second run (idempotency):** `{'status': 'already_seeded'}`.
- **Integrity & FK:** `PRAGMA integrity_check` = `ok`; `PRAGMA foreign_key_check` = `0`.
- **Protected DB refusal:** Confirmed `RuntimeError: REFUSED: '...\shopease.db' is a protected database.`
- **Protected Resources:** `shopease.db` (`E7CB...`), `staging_shopease.db` (`DFB8...`), `requirements.txt` (`9E36...`), and Git (`main` @ `5cfcf74`) unchanged.
- **Remaining Public Demo Safety (for Step 10.3 & Phase 11):** Disable/leave unset Razorpay live keys (`RAZORPAY_MODE=test`), keep external SMS/Email/WhatsApp providers unconfigured/disabled, and configure `SHOPEASE_CORS_ORIGINS` + `SHOPEASE_SECRET_KEY`.

**Final Step 10.2 Status:** **COMPLETE — READY FOR STEP 10.3**
