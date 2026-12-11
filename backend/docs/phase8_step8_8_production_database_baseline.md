# Phase 8, Step 8.8 — Production Database Baseline Audit (`backend/shopease.db`)

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Inspection Mode:** Strictly read-only SQLite URI (`?mode=ro`) — zero modifications performed. Zero PII printed.

---

## 1. Phase A Prerequisite Verification Matrix

| Requirement | Status | Evidence |
|---|---|---|
| PostgreSQL driver installed (`psycopg`) | **BLOCKED** | Not installed (awaiting Gate A) |
| PostgreSQL connection pool installed (`psycopg_pool`) | **BLOCKED** | Not installed (awaiting Gate B) |
| Requirements pinned (`backend/requirements.txt`) | **BLOCKED** | Unchanged (`sha256` matches baseline; awaiting Gate C) |
| Disposable PostgreSQL provisioned | **BLOCKED** | No local PG, Docker, or Neon DB provisioned (awaiting Gate D) |
| Schema successfully executed (live PG) | **NOT VERIFIED** | Static DDL checks `VERIFIED`; live PG execution `NOT RUN` (awaiting Gate E) |
| Live adapter tests passed | **NOT VERIFIED** | Offline/mock checks `VERIFIED`; live PG tests **SKIPPED** (awaiting Gates A–E) |
| Synthetic workflows passed (live PG) | **NOT VERIFIED** | Offline SQLite workflow checks `VERIFIED`; live PG **NOT RUN** |
| Migration rehearsal completed | **PARTIALLY VERIFIED** | Offline rehearsal & synthetic reconciliation `VERIFIED`; live PG transfer **BLOCKED** |
| SQLite regression passed | **VERIFIED** | `27` isolated suites (`118` passed, `0` failed, `5` live PG skipped) |
| Rollback plan documented | **VERIFIED** | Documented in Phase 8.7 and expanded in Phase 8.8 |

---

## 2. File & Integrity Metrics (`backend/shopease.db`)

- **SQLite Version:** `3.50.4`
- **File Size:** `471,040` bytes (`mtime = 1796818727.5901577`)
- **SHA-256:** `e7cb35858c3105744a4421b5ed875dce6bc6b8e3e09f064b7477ac00a3b0b50d`
- **`PRAGMA integrity_check`:** `ok`
- **`PRAGMA foreign_key_check`:** `[]` (0 violations)
- **Table & Index Count:** `44` user tables (`45` incl. `sqlite_sequence`), `32` explicit SQL indexes (`56` total incl. SQLite autoindexes).
- **Timestamp Format Observed:** UTC ISO text `YYYY-MM-DD HH:MM:SS` (e.g., `2026-12-08 07:59:13`).

---

## 3. Aggregate Record Counts (All `44` Tables — No PII Printed)

| Category | Tables & Aggregate Row Counts |
|---|---|
| **Customers & Auth (`5`)** | `users`: `5` (`customer=5`, `admin=0`), `roles`: `6`, `permissions`: `52`, `role_permissions`: `124`, `user_roles`: `0`, `rbac_audit_logs`: `0` |
| **Catalog & Inventory (`6`)** | `products`: `6` (`all active`), `categories`: `3`, `product_variants`: `6` (`SUM(stock)=210`), `stock_movements`: `0`, `in_store_sales`: `0`, `in_store_sale_items`: `0` |
| **Customer Activity (`5`)** | `addresses`: `4`, `cart_items`: `2`, `wishlist_items`: `0`, `orders`: `1` (`cancelled` / `pending`), `order_items`: `1`, `order_tracking`: `2` |
| **Financial & Documents (`4`)** | `payments`: `0`, `refunds`: `0`, `webhook_events`: `0`, `invoices`: `1` (`10`-column pre-6.17 format), `pos_receipts`: `0` *(Missing tables: `document_sequences`, `payment_receipts`)* |
| **Operations (`7`)** | `delivery_areas`: `1`, `store_settings`: `46`, `store_settings_audit`: `0`, `discounts`: `0`, `discount_targets`: `0`, `discount_redemptions`: `0`, `loyalty_settings`: `1`, `loyalty_ledger`: `0` |
| **Comms & Support (`9`)** | `notifications`: `0`, `notification_preferences`: `0`, `notification_templates`: `22`, `notification_outbox`: `0`, `notification_delivery_logs`: `0`, `notification_announcements`: `0`, `support_tickets`: `0`, `support_ticket_messages`: `0`, `admin_customer_notes`: `0` |
| **Website Content (`4`)** | `homepage_content`: `7`, `homepage_banners`: `0`, `content_pages`: `7`, `faqs`: `5` |

### Critical Findings Before Production Migration
1. **Schema Gap on `shopease.db`:** `shopease.db` has `44` application tables (missing Phase 6.17 `document_sequences` & `payment_receipts`, pre-snapshot `invoices`, `wishlist_items` without `created_at`, `52` vs `57` permissions, `46` vs `51` store settings). An approved backed-up additive SQLite schema sync must execute before migrating `shopease.db` into the 47-table PostgreSQL schema.
2. **Unconfigured Business `store_settings` Keys (`15` blank):** `contact_phone`, `support_email`, `invoice_contact`, `invoice_gstin`, `invoice_terms`, `logo_url`, `website_url`, `delivery_policy`, `pickup_policy`, `cancellation_policy`, `return_policy`, `refund_policy`, `privacy_policy_url`, `terms_url`, `store_processing_notice`.
3. **Monetary Columns Still `REAL` in SQLite:** All `39` monetary/price fields currently stored as SQLite `REAL` will convert explicitly via `Decimal` into PostgreSQL `NUMERIC(12, 2)`.

*(Staging baseline `backend/staging_shopease.db` verified unchanged: `size=524288`, `sha256=0d67956dc311bf8e3ff2bbf9ee2127ee19aaaa5666cf889ca6cf7cc0f38fd8c3`, `orders_11_12`: Order 11 `SHP-105163BFF9` `pending`/`placed`, Order 12 `SHP-A3A80501A4` `failed`/`placed`.)*
