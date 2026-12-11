# Phase 8, Step 8.7 — SQLite Regression & Verification Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Status:** **Phase 8.7 Partially Complete — PostgreSQL Migration Planning and Offline Verification Complete; Live PostgreSQL Rehearsal Pending.**

---

## 1. Python Compilation & Initial-vs-Final Test Outcomes

- **`compileall -q`:** `COMPILE_EXIT=0` across all backend modules, `postgresql/`, and test files.
- **Step 8.7 Rehearsal Tests (`tests.test_step8_7_migration_rehearsal`):**
  - *Initial run:* `6` passed/skipped, **1 FAIL** (`test_04_dry_run_plan_and_decimal_metrics_on_synthetic_db`: `AssertionError: 144 != 9` because `database.init_db()` initializes `135` units across 5 sample variants + `9` units from our synthetic test variant).
  - *Fix & final rerun:* Updated `test_04` assertion to `144` (`135 + 9`); final rerun passed (`Ran 7 tests in 0.277s — OK (skipped=1)`: `6` offline passed, `1` live PG test skipped).

---

## 2. Full Isolated Backend Regression (`26` Suites)

Executed via isolated per-suite temporary SQLite databases (`SHOPEASE_ENV=test`, `RAZORPAY_MODE=test`):

- **Total Suites:** `26` | **Suites Exiting 0:** `26` | **Suites Failed:** `0`
- **Total Tests Discovered:** **`117`**
  - **Actually Passed:** **`113`**
  - **Failed:** **`0`**
  - **Skipped (Live PG Gates A–E Pending — NOT counted as passed):** **`4`** (`2` in `test_step8_5_postgres_connection`, `1` in `test_step8_5_postgres_schema`, `1` in `test_step8_7_migration_rehearsal`)

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Pre-existing + Phase 8.3 & 8.4 (`23` suites) | 96 | 0 | 0 |
| `test_step8_5_postgres_connection` (`7` total) | 5 | 0 | 2 |
| `test_step8_5_postgres_schema` (`7` total) | 6 | 0 | 1 |
| `test_step8_7_migration_rehearsal` (`7` total) | 6 | 0 | 1 |
| **TOTAL (`26` suites)** | **113** | **0** | **4** |

---

## 3. Frontend Verification & Protected Baselines

- **`npm run lint` (`oxlint`):** `LINT_EXIT=0` (`0` errors, `33` warnings).
- **`npm run build` (`VITE_API_BASE_URL=https://api.srisai-balaji-example.invalid` placeholder):** `HTTPS_BUILD_EXIT=0` (cleanly built in `377ms`).
- **Frontend Secret & DB URL Scan:** `SECRET_SCAN_HITS: 0`.
- **Protected Databases Verified Identical Before == After:**
  - `backend/shopease.db`: `size=471040`, `sha256=e7cb35858c3105744a4421b5ed875dce6bc6b8e3e09f064b7477ac00a3b0b50d`, `tables=44`, `ic=[('ok',)]`, `fk=[]` (`users=5, products=6, product_variants=6, orders=1, payments=0, invoices=1, in_store_sales=0, stock_movements=0`).
  - `backend/staging_shopease.db`: `size=524288`, `sha256=0d67956dc311bf8e3ff2bbf9ee2127ee19aaaa5666cf889ca6cf7cc0f38fd8c3`, `tables=46`, `ic=[('ok',)]`, `fk=[]`, Order `11` (`SHP-105163BFF9`, `pending`/`placed`, Payment `12` `created` `65.0`), Order `12` (`SHP-A3A80501A4`, `failed`/`placed`, Payment `13` `failed` `65.0`) intact.
  - `backend/.env`, `backend/.env.example`, `backend/requirements.txt` SHA-256 unchanged; running daemons `task-2784` & `task-2563` untouched; tunnel stopped.
