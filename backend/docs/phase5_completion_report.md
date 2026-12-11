# Sri Sai Balaji Kirana and General Stores — Phase 5 Completion Report (Shared Inventory Management)

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Stack:** Python + FastAPI, SQLite, React + Vite (backend only in Phase 5)

---

## 1. Completed Steps (2A–2F)
- **Step 1:** Read-only inspection of all stock queries, legacy risks, and shared inventory design.
- **Step 2A:** Safe additive migration adding `product_variants.low_stock_threshold` (default `5`), `stock_movements` (`ON DELETE RESTRICT` on `product_id`/`variant_id`), `in_store_sales` (`UNIQUE(sale_reference)`), and `in_store_sale_items` (`ON DELETE RESTRICT` on `sale_id`, `product_id`, `variant_id`).
- **Step 2B:** Implemented `apply_variant_stock_movement()`, all 6 Admin Inventory APIs, online checkout/cancellation movement integration, and removed legacy `products.stock` writes.
- **Step 2C:** HTTP integration verification, end-to-end stock calculation (`20 + 1 - 2 - 3 - 1 + 1 = 16`), concurrent idempotency tests, and DB partial unique index `idx_stock_movements_return_ref`.
- **Step 2D:** Replaced `notes LIKE` with structured `source_type` and `source_reference` columns + `idx_stock_movements_source`.
- **Step 2E:** Final read-only code & isolated DB integrity audit (`PASS` across all categories, 0 critical/high/medium defects).
- **Step 2F:** Created [inventory_api.md](inventory_api.md), [inventory_testing.md](inventory_testing.md), closed 3 low-priority test gaps, and completed full regression + read-only DB verification.

---

## 2. Database Architecture & Backups
- **Authoritative Stock Source:** `product_variants.stock` is the sole source of truth. Legacy `products.stock` is never overwritten by updates, and product API responses derive `stock` from active variants.
- **Latest Real DB Backup:** `backend/shopease_backup_phase5_2d_20261208_205228.db` (alongside earlier step backups `2a`, `2a_audit`, `2b`, `2c`).

---

## 3. Inventory APIs & Transaction Protections
1. `POST /api/admin/inventory/in-store-sale` — `BEGIN IMMEDIATE`, `UNIQUE(sale_reference)` idempotency, server-side pricing, atomic deduction + `in_store_sale` movement, separate from online delivery orders.
2. `POST /api/admin/inventory/restock` — `BEGIN IMMEDIATE`, `restock` movement, optional `supplier_reference`.
3. `POST /api/admin/inventory/adjust` — `BEGIN IMMEDIATE`, `adjustment` movement, rejects zero change (`422`) and negative stock (`409`).
4. `POST /api/admin/inventory/return` — `BEGIN IMMEDIATE`, requires `is_sellable=true`, `idx_stock_movements_return_ref` uniqueness, exact `(source_type, source_reference)` cumulative check.
5. `GET /api/admin/inventory/movements` — Parameterized filters (`variant_id`, `product_id`, `movement_type`, `date_from`, `date_to`, `limit`, `offset`).
6. `GET /api/admin/inventory/low-stock` — `out_of_stock` and `approaching_low_stock` derived from `product_variants.stock <= low_stock_threshold` (aligned with `GET /api/admin/dashboard`).

---

## 4. Automated Test & Edge-Case Summary (Isolated Temp DBs)
All suites ran and passed with `0` failures and `0` skipped tests:
- `test_phase5_integration.py` (including new `test_05` covering legacy `variant_id IS NULL` cancellation, duplicate `variant_id` `422` in counter sale, and `date_from`/`date_to` filters): **5 passed**
- `test_phase5_inventory.py`: **3 passed**
- `test_phase5_migration.py`: **1 passed**
- `test_variant_checkout_flow.py`: **3 passed**
- `test_grocery_products.py`: **2 passed**
- `test_payment_integration.py`: **4 passed**

*(Python `ResourceWarning` notices for unclosed `HTTPError` / `sqlite3.Connection` objects during GC in `unittest` are benign and do not affect test assertions.)*

---

## 5. Limitations & Non-Production Disclaimer
- **Razorpay live payments, production hosting, and production security certification are NOT complete.** Razorpay integration was tested in mocked test mode only.
- Frontend UI integration for grocery products, variants, checkout, and admin inventory has not started yet (Phase 6).
