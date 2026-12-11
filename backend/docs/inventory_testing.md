# Sri Sai Balaji Kirana and General Stores — Shared Inventory Testing Guide

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Backend:** FastAPI + Python (`backend/main.py`)  
**Swagger UI:** `http://127.0.0.1:8000/docs`

---

## 1. Starting the FastAPI Backend (Windows PowerShell)

```powershell
cd c:\Users\sudha\ShopEase\backend
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload
```

Open Swagger UI in your browser: `http://127.0.0.1:8000/docs`.

---

## 2. Authenticating as Admin in Swagger UI

1. Call `POST /api/auth/login` with your admin email and password (never store or hardcode real credentials in code or docs).
2. Copy the `access_token` from the response.
3. Click **Authorize** at the top right of `/docs`, paste the token into the Bearer auth field, and click **Authorize**.

---

## 3. Manual Swagger Testing Procedures

### A. Check Stock Before & After a Physical Counter Sale
1. Call `GET /api/products/{product_id}` and note the target variant's `stock` (e.g., `20`).
2. Call `POST /api/admin/inventory/in-store-sale`:
   ```json
   {
     "sale_reference": "POS-TEST-001",
     "payment_method": "CASH",
     "customer_name": "Walk-in Customer",
     "notes": "Counter 1",
     "items": [
       { "variant_id": 1, "product_id": 1, "quantity": 3 }
     ]
   }
   ```
   - Expect `201 Created`, `already_recorded: false`, and server-calculated `total_amount`.
3. Call `GET /api/products/{product_id}` again and confirm variant `stock` decreased by `3` (`17`).
4. **Duplicate identical request:** Resubmit the exact same payload (`POS-TEST-001`) → Expect `201 Created` with `already_recorded: true` and stock still `17`.
5. **Conflicting request:** Resubmit `POS-TEST-001` with a different quantity or payment method → Expect `409 Conflict`.

### B. Restock (`POST /api/admin/inventory/restock`)
```json
{
  "variant_id": 1,
  "quantity": 10,
  "reason": "Supplier delivery",
  "supplier_reference": "SUP-001",
  "notes": "Morning batch"
}
```
- Expect `200 OK` with `stock_before` and `stock_after` increased by `10`.

### C. Stock Adjustment (`POST /api/admin/inventory/adjust`)
```json
{
  "variant_id": 1,
  "quantity_change": -1,
  "reason": "Damaged packet",
  "notes": "Torn during shelf stacking"
}
```
- Expect `200 OK`. Attempting a negative adjustment larger than current stock returns `409 Conflict`. Passing `0` returns `422`.

### D. Sellable Return (`POST /api/admin/inventory/return`)
```json
{
  "variant_id": 1,
  "quantity": 1,
  "reason": "Unopened pack returned",
  "return_reference": "RET-TEST-001",
  "source_type": "in_store_sale",
  "source_reference": "POS-TEST-001",
  "is_sellable": true
}
```
- Expect `200 OK` and `stock_after = stock_before + 1`.
- Resubmitting `RET-TEST-001` returns `409 Conflict`.
- Setting `is_sellable: false` returns `409 Conflict` without adding stock.

### E. Movement History & Date Filters (`GET /api/admin/inventory/movements`)
- Filter by `variant_id`, `product_id`, `movement_type`, `date_from`, `date_to`, `limit`, and `offset`.
- Example: `/api/admin/inventory/movements?variant_id=1&date_from=2026-12-01%2000:00:00&date_to=2026-12-31%2023:59:59&limit=20&offset=0`.

### F. Low-Stock Alerts (`GET /api/admin/inventory/low-stock` & `GET /api/admin/dashboard`)
- Call `GET /api/admin/inventory/low-stock` to inspect `out_of_stock` (`stock == 0`) and `approaching_low_stock` (`0 < stock <= low_stock_threshold`).
- Confirm `GET /api/admin/dashboard` returns matching `low_stock_products`.

### G. Shared Stock Between Online Orders and Physical Sales
1. Note a variant's `stock`.
2. Complete an online `POST /api/orders/checkout` for `2` units → verify variant `stock` drops by `2` and `online_sale` appears in `/api/admin/inventory/movements`.
3. Record a physical sale for `3` units → verify the same variant's `stock` drops by another `3` and `in_store_sale` appears in `/api/admin/inventory/movements`.

---

## 4. Running the Automated Test Suites (Isolated Temporary DBs)

Never run automated tests against `backend/shopease.db`. Use `SHOPEASE_DB_PATH` pointing to a temporary file:

```powershell
$tmpDb = Join-Path $env:TEMP ("shopease_test_" + [guid]::NewGuid().ToString("N") + ".db")
$env:SHOPEASE_DB_PATH = $tmpDb
try {
  backend\.venv\Scripts\python.exe backend\tests\test_phase5_integration.py
  Remove-Item $tmpDb -Force -ErrorAction SilentlyContinue
  backend\.venv\Scripts\python.exe backend\tests\test_phase5_inventory.py
  Remove-Item $tmpDb -Force -ErrorAction SilentlyContinue
  backend\.venv\Scripts\python.exe backend\tests\test_variant_checkout_flow.py
  Remove-Item $tmpDb -Force -ErrorAction SilentlyContinue
  backend\.venv\Scripts\python.exe backend\tests\test_grocery_products.py
  Remove-Item $tmpDb -Force -ErrorAction SilentlyContinue
  backend\.venv\Scripts\python.exe backend\tests\test_payment_integration.py
} finally {
  Remove-Item $tmpDb -Force -ErrorAction SilentlyContinue
  Remove-Item Env:SHOPEASE_DB_PATH -ErrorAction SilentlyContinue
}
backend\.venv\Scripts\python.exe backend\tests\test_phase5_migration.py
```
