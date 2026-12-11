# Phase 8, Step 8.7 — Production Migration Runbook (`PLAN ONLY — NOT EXECUTED`)

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Precondition:** Execute ONLY after live disposable PostgreSQL testing (Phase 8.6 / 8.7 live rehearsal) and HTTPS staging QA succeed.

---

## 1. Before Migration (Preparation & Write Freeze)

1. **Verify Live Staging / Rehearsal Gate:** Confirm 100% pass of disposable PostgreSQL rehearsal, concurrency tests, and Razorpay staging webhook verification.
2. **Schedule Maintenance Window:** Communicate brief store downtime window to owner/store operators; avoid active counter peak hours or pending POS batches.
3. **Verify Pre-Freeze Integrity on `backend/shopease.db`:**
   - Run read-only `PRAGMA integrity_check` (`ok`), `PRAGMA foreign_key_check` (`[]`), and inventory audit (`product_variants.stock >= 0`).
4. **Enable Write Freeze:**
   - Set storefront order placement disabled (`allow_new_orders = false`) and pause backend write traffic / admin POS billing cleanly so no new orders, stock movements, or invoices occur during snapshot export.
   - Note any in-flight Razorpay webhooks: if Razorpay sends `payment.captured` during maintenance, returning `503` causes Razorpay's automatic exponential webhook retry schedule (`up to 24h`) to re-deliver once maintenance ends — **never** ack `200` if DB write is frozen!
5. **Create Full Timestamped Offline Backup:**
   - Checkpoint SQLite WAL cleanly, copy `backend/shopease.db` to an immutable timestamped backup with recorded `SHA-256` hash (`shopease_pre_pg_YYYYMMDD_HHMMSS.db`).
6. **Legacy Schema Sync (On Backup Copy First, Then Approved Production Prep):**
   - If `shopease.db` still lacks Phase 6.17 `document_sequences`, `payment_receipts`, or `invoices` snapshot columns (`44` tables vs `46`), run the backed-up additive SQLite reconciliation first and re-verify `PRAGMA integrity_check` & `PRAGMA foreign_key_check`.

---

## 2. Migration Execution

1. **Provision & Verify Target Production PostgreSQL:**
   - Confirm SSL/TLS (`?sslmode=require`), dedicated least-privilege runtime DB user vs migration DB user, automated backups + PITR enabled, and confirm target DB identity (`SELECT current_database()`).
2. **Apply DDL Schema (`schema.sql`) + Seed Checks (`seed_reference_data.sql`):**
   - Execute `schema.sql` inside migration role; verify all `47` tables (`46` app + `schema_migrations`) exist.
   - Note: For real data cutover, transfer `shopease.db` rows (including existing `roles`, `permissions`, `store_settings`, `delivery_areas`) directly without duplicating auto-generated IDs!
3. **4-Tier FK-Ordered Data Transfer:**
   - Run export/import in strict parent-before-child order (`Tier 1 -> Tier 2 -> Tier 3 -> Tier 4`) inside a single atomic transaction (abort cleanly on any constraint/row error; never skip rows silently).
   - Convert monetary fields using `Decimal(..., "0.01")` (`ROUND_HALF_UP`).
4. **Identity Sequence Synchronization:**
   - Run `setval(pg_get_serial_sequence(table, 'id'), ...)` across all `42` identity tables (`IDENTITY_TABLES`).
   - Verify `document_sequences.last_seq` matches SQLite max document sequence strictly.
5. **Automated Reconciliation Checks (Mandatory Go/No-Go Gate):**
   - `reconcile_snapshots(sqlite_metrics, postgres_metrics)["matched"] == True`:
     - Exact per-table `COUNT(*)` equality for all `46` tables
     - Exact `Decimal` sum equality: `orders.total`, `payments.amount`, `refunds.amount`, `in_store_sales.total_amount`, `invoices.grand_total_snapshot`
     - Exact `SUM(product_variants.stock)` & `SUM(loyalty_ledger.points_change)`
     - Exact `orders.order_status` & `payments.status` distributions

---

## 3. After Migration (Post-Cutover Verification)

1. Point backend runtime configuration to PostgreSQL (`SHOPEASE_DB_ENGINE=postgresql`, pooled `DATABASE_URL` with `sslmode=require`) and start backend health check (`GET /api/health` + `ping_db()`).
2. **Smoke Tests (Read-Only First):** Verify storefront catalog, category filters, delivery areas, existing historical orders, invoices PDF download, POS history, and RBAC login.
3. **Controlled Write Checks (Before Re-Opening Public Orders):** Create and verify/cancel one reversible internal test check or verify admin audit log write cleanly without affecting real inventory.
4. **Re-enable Traffic & Monitor:** Restore `allow_new_orders = true`, verify Razorpay webhook delivery resumes cleanly (`200 OK` on any queued retry events), monitor 5xx/pool logs for 30 minutes, and archive verified SQLite backup offline.
