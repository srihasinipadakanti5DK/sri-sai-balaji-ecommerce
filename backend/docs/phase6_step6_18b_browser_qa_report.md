# Phase 6 — Step 6.18B: Staging Browser QA Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Status:** **COMPLETE** *(All staging customer, admin, POS, invoice/PDF, RBAC, and responsive desktop/tablet/mobile browser checks passed against `backend/staging_shopease.db`. Owner also visually inspected `http://localhost:5174`.)*

---

## 1. Environment & Startup Verification
- **Frontend URL:** `http://localhost:5174` (`VITE_API_BASE_URL=http://127.0.0.1:8001`, task `2563`)
- **Backend URL:** `http://127.0.0.1:8001` (`SHOPEASE_ENV=staging`, `RAZORPAY_MODE=test`, task `2540`)
- **Staging Database:** `C:\Users\sudha\ShopEase\backend\staging_shopease.db`
- **Catalog Verification:** `GET http://127.0.0.1:8001/api/health` (`200`) and `GET http://127.0.0.1:8001/api/products` returned synthetic staging products (`Staging Sunflower Oil`, `Staging Sona Masoori Rice`).

## 2. Passed Browser QA Tests
- **Customer Storefront & Auth (`staging.cust1@test.local`):**
  - Homepage loaded (`HTTP 200`), zero console/CORS errors, search (`"Staging"`) & category filter (`Groceries`) worked.
  - Invalid login (`WrongPassword!`) displayed `"Incorrect email or password"` cleanly.
  - Direct navigation to `/admin` as customer displayed `"403 — Administrator Access Required"` guard.
  - Store Pickup + COD order `SHP-772F3913CF` (`₹130.00`) placed without requiring address.
  - `/orders` `View / Print Invoice` modal & **Download Invoice PDF** (`Invoice-SHP-772F3913CF.pdf`, `2309` bytes, `application/pdf`) passed.
  - `/account`, `/notifications` (`2 unread`), and `/support` (created synthetic ticket `TKT-78AA9935`) passed.
- **Admin Modules, POS & Invoices (`staging.owner@test.local`):**
  - All 17 admin routes loaded cleanly (`/admin`, `/admin/products`, `/admin/variants`, `/admin/categories`, `/admin/inventory`, `/admin/orders`, `/admin/delivery`, `/admin/reports`, `/admin/discounts`, `/admin/notifications`, `/admin/customers`, `/admin/support`, `/admin/settings`, `/admin/content`, `/admin/staff`, `/admin/pos`, `/admin/invoices`).
  - `/admin/pos` synthetic CASH sale `POS-20261209-204537-JRHT` (`₹145.00`) decremented shared staging stock (`25 -> 24`) and downloaded `POS-POS-20261209-204537-JRHT.pdf` (`1889` bytes).
  - `/admin/orders` downloaded `Invoice-SHP-772F3913CF.pdf` (`2309` bytes); `/admin/invoices` verified all 4 tabs, downloaded `INV-SHP-2026-27-000001.pdf` (`2309` bytes), and verified the fixed `Printable Invoice` preview modal.
- **Responsive Viewports:**
  - **Desktop (`1366×768`):** Storefront & `/admin/invoices` passed (`horizontalScrolled = false`).
  - **Tablet (`768×1024`):** Storefront, `/orders`, `/account`, `/support`, `/admin`, `/admin/orders`, `/admin/pos` all passed (`horizontalScrolled = false`).
  - **Mobile (`375×812`):** Storefront, `/orders`, `/account`, `/support` (after fix), `/admin` (sidebar drawer opens/closes), `/admin/orders`, `/admin/pos`, `/admin/invoices` all passed (`horizontalScrolled = false`).

## 3. Defects Discovered & Fixed During Browser QA
1. **[Medium] `/admin/invoices` Preview Modal Missing Line Items & Totals (`frontend/src/components/AdminInvoicesPage.jsx`):** Fixed `setPreviewDoc(...)` prop mapping to pass `reference_number`, `subtotal`, `discount`, `delivery_charge`, `total`, `items`, and `header`. Verified in Chromium (`final_step_12.png`).
2. **[Medium] `/support` Mobile (`375×812`) Horizontal Overflow (`frontend/src/components/CustomerSupportPage.jsx`):** Grid container lacked `gridTemplateColumns: "minmax(0, 1fr)"` / `minWidth: 0`, allowing `.table-wrap` to stretch cards to `448px`. Added `gridTemplateColumns: "minmax(0, 1fr)"` on `<main>` and `minWidth: 0` on `<section className="panel">`. Verified at `375×812` (`width: 360px`, zero document overflow, `final_step_10.png`).

## 4. Automated Regression, Lint & Build Results
- **Backend Automated Suites (isolated temporary SQLite DBs):** **13 / 13 suites passed (`54` passed, `0` failed, `0` skipped)**.
- **Frontend Lint (`oxlint`):** `0` errors (`33` existing non-blocking warnings).
- **Frontend Build (`vite build`):** Succeeded in `354ms`.

## 5. Production Database Preservation (`backend/shopease.db`)
Read-only check confirmed **100% unchanged** against baseline:
- `size=471040` bytes, `mtime=1796818727.5901577`, `44` tables
- `users=5`, `products=6`, `product_variants=6`, `cart_items=2`, `orders=1`, `order_items=1`, `invoices=1`, `payments=0`, `stock_movements=0`, `in_store_sales=0`
- `PRAGMA integrity_check=[('ok',)]`, `PRAGMA foreign_key_check=[]`

## 6. Pending / Outside Phase 6 Scope
- **Phase 7.6 (Razorpay Test-Mode Gateway Checkout, HTTPS Webhook Delivery & Test Refunds):** Blocked until `RAZORPAY_KEY_ID` (`rzp_test_...`), `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, and a public HTTPS staging endpoint are configured.
