# Phase 7 — Step 7.1: Backend API Testing and Coverage Audit Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Scope:** Complete FastAPI endpoint discovery, test coverage audit, RBAC/ownership/validation/rollback/webhook/inventory verification, and regression execution on isolated temporary SQLite databases.  
**Production Database Safety:** `backend/shopease.db` was not modified (read-only verification confirmed `size=471040` bytes, `mtime=1796818727.5901577`, 44 tables, `PRAGMA foreign_key_check=[]`, `PRAGMA integrity_check=[('ok',)]`).

---

## 1. API Endpoint Inventory & Categorization

Total FastAPI `APIRoute` method-path pairs discovered in `backend/main.py`: **173**

| Category | Route Count |
|---|---:|
| Admin Management (Products, Variants, Categories, Orders, Staff/RBAC, Customers, Settings, Content, Discounts, Delivery Areas) | 71 |
| Customer & Public Storefront (Products, Cart, Checkout, Orders, Profile, Addresses, Wishlist, Store Info, Health) | 46 |
| Notifications (Customer & Admin) | 18 |
| Support Desk (Customer & Admin) | 10 |
| Payments & Refunds (Customer, Admin, Razorpay Webhook) | 9 |
| POS & Counter Sales | 5 |
| Inventory Management | 5 |
| Reports & Analytics | 5 |
| Authentication (`/api/auth/register`, `/api/auth/login`, `/api/auth/logout`) | 3 |
| Invoices & Receipts | 1 |
| **Total** | **173** |

---

## 2. Coverage Audit & New Audit Test Suite

Static regex matching across `backend/tests/test_*.py` matched **167 / 173** routes directly by literal path, and the remaining **6** routes (`/api/admin/customers/{customer_id}/{orders,addresses,payments,loyalty,discounts,notifications}`) are exercised in `backend/tests/test_step6_13_customers_support.py` via a loop over those sub-paths, yielding **173 / 173 (100%)** route coverage across the suite.

New isolated audit suite added: `backend/tests/test_step7_1_api_coverage_audit.py` (**3 tests, all passing**):
1. `test_01_auth_logout_password_change_and_permissions`:
   - `POST /api/auth/logout`
   - `PUT /api/users/me/password` (verifies old password fails and new password succeeds)
   - `GET /api/admin/permissions` (admin allowed, unauthenticated `401`, customer `403`)
   - `POST /api/admin/roles` & `GET /api/admin/audit-logs`
2. `test_02_addresses_cart_delivery_areas_and_discount_previews`:
   - `GET /api/addresses/{id}`, `PUT /api/addresses/{id}`, `DELETE /api/addresses/{id}`
   - `POST /api/cart/items` (`201`), `GET /api/cart` (`200`), `PUT /api/cart/items/{id}`, `DELETE /api/cart/items/{id}`, `DELETE /api/cart`
   - `GET /api/delivery-areas/check`, `GET /api/delivery-areas/active`, `GET /api/admin/delivery-areas/{id}`
   - `GET /api/discounts/available`, `POST /api/discounts/preview`, `POST /api/admin/pos/preview-discounts`
3. `test_03_orders_tracking_refunds_notifications_users_and_rollback`:
   - **Transaction rollback:** Adds 5 units to cart while stock is 20, adjusts stock down by `-18` (leaving 2), calls `POST /api/orders/checkout` -> `409 Conflict`, and verifies `orders` and `invoices` row counts remain unchanged before restoring stock and clearing cart.
   - **Order ownership & status/tracking:** Customer B cannot access Customer A's order (`GET /api/orders/{id}` -> `404`), `GET /api/orders/{id}/tracking`, `POST /api/admin/orders/{id}/tracking` (admin vs customer `403`), `GET /api/admin/refunds`, `POST /api/admin/users/{id}/revoke-tokens`, `PUT /api/admin/users/{id}/deactivate`, `GET /api/admin/users`
   - **Notifications & preferences:** `GET/PUT /api/notifications/preferences`, `PATCH /api/notifications/{id}/read`, `POST /api/notifications/read-all`, `POST /api/admin/notifications/retry-failed`
   - **Online + POS shared inventory consistency:** Restock `20` -> online checkout `2` -> POS in-store sale `3` -> confirms remaining variant stock is `15`.

---

## 3. Duplicate, Legacy & Inconsistent Endpoints Identified (Preserved for Compatibility)

No routes were removed to preserve backward compatibility:
1. `PUT /api/users/me` and `PUT /api/users/me/profile` — duplicate profile update endpoints.
2. Legacy `POST /api/products`, `PUT /api/products/{product_id}`, `DELETE /api/products/{product_id}` alongside `/api/admin/products*`.
3. `GET /api/admin/users` & `PUT /api/admin/users/{user_id}/deactivate` alongside `GET /api/admin/customers` & `PATCH /api/admin/customers/{customer_id}/status`.
4. `GET /api/admin/loyalty/customers/{user_id}` and `GET /api/admin/customers/{customer_id}/loyalty`.

---

## 4. Backend Regression Suite Results (Isolated Temporary SQLite DBs)

All 17 `backend/tests/test_*.py` suites were executed using fresh temporary `$env:TEMP` SQLite databases (`SHOPEASE_DB_PATH`):

| Suite | Result | Tests |
|---|---|---|
| `tests.test_grocery_products` | OK | 3 passed |
| `tests.test_payment_integration` | OK | 4 passed |
| `tests.test_phase4_migration` | OK | 1 passed |
| `tests.test_phase5_integration` | OK | 5 passed |
| `tests.test_phase5_inventory` | OK | 3 passed |
| `tests.test_phase5_migration` | OK | 1 passed |
| `tests.test_step6_10_reports` | OK | 3 passed |
| `tests.test_step6_11_discounts_loyalty` | OK | 7 passed |
| `tests.test_step6_12_notifications` | OK | 6 passed |
| `tests.test_step6_13_customers_support` | OK | 4 passed |
| `tests.test_step6_14_store_settings` | OK | 3 passed |
| `tests.test_step6_15_homepage_content` | OK | 4 passed |
| `tests.test_step6_16_staff_permissions` | OK | 3 passed |
| `tests.test_step6_17_invoices_receipts` | OK | 2 passed |
| `tests.test_step7_1_api_coverage_audit` | OK | 3 passed |
| `tests.test_variant_checkout_flow` | OK | 3 passed |
| `tests.test_order_management` *(legacy Phase 2)* | FAILED (5 failures) | 5 failed (`409 != 201`) |

- **Self-contained modern suites (16 / 16):** **55 / 55 tests passed** (`0` failures, `0` errors).
- **Legacy `tests.test_order_management` note:** Written in Phase 2 before Phase 6.9 delivery-area serviceability, it expects an external uvicorn server on `http://127.0.0.1:8006` and uses `"postal_code": "560001"` (Bengaluru), which is rejected with `409` because only Medak Town (`502110`) is seeded as an active delivery area.

---

## 5. Remaining Risks & Recommendations

1. **Legacy test alignment:** `tests/test_order_management.py` should either be updated to use a serviceable PIN (`502110`) or `store_pickup` and self-host its test server, or be retired in favor of the Phase 4–7 suites.
2. **Duplicate endpoint consolidation (future):** Consider deprecating legacy `/api/products*` write routes and duplicate `/api/users/me` / `/api/admin/users` aliases once frontend callers are verified not to depend on them.
3. **Production readiness:** Real browser E2E, live/sandbox Razorpay credential configuration, TLS/reverse proxy hardening, and production secret management remain for subsequent Phase 7 steps.
