# Phase 8, Step 8.8 — Production Cutover Runbook (`PLAN ONLY — NOT EXECUTED`)

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Precondition:** Execute ONLY after live disposable PostgreSQL testing (Gates A–E), HTTPS staging QA, and business owner sign-off.

---

## 1. Before Cutover

| Step | Owner / Role | Action & Verification |
|---|---|---|
| 1.1 | Technical Operator | Confirm all Phase 8.6/8.7 live PostgreSQL tests and synthetic migration reconciliation passed (`0` failures). |
| 1.2 | Store Owner | Schedule low-traffic maintenance window (~30–60 min); notify store counter staff & place maintenance notice on storefront. |
| 1.3 | Technical Operator | Run pre-freeze read-only reconciliation on `backend/shopease.db`: `PRAGMA integrity_check` = `ok`, `PRAGMA foreign_key_check` = `[]`, inventory & financial baseline sums logged. |
| 1.4 | Admin / Operator | Freeze writes cleanly: set `allow_new_orders=false`, stop physical POS billing, drain or pause `notification_outbox` processing workers, and put API checkout/POS/webhook endpoints into maintenance `503` (so Razorpay retries captured webhooks automatically rather than dropping or double-processing them). |
| 1.5 | Technical Operator | Flush SQLite WAL checkpoint and take a full immutable offline backup (`shopease_pre_pg_cutover_<timestamp>.db`) verified by matching `SHA-256` checksum. |
| 1.6 | Technical Operator | Sync legacy `shopease.db` (`44` -> `46` tables) on a backed-up staging copy first, then approved production copy (`document_sequences`, `payment_receipts`, `invoices` snapshot columns, `wishlist_items.created_at`). Re-verify `integrity_check` & `foreign_key_check`. |

---

## 2. During Cutover

| Step | Owner / Role | Action & Verification |
|---|---|---|
| 2.1 | Technical Operator | Record final pre-export SQLite `SHA-256` & `collect_sqlite_reconciliation_metrics()`. |
| 2.2 | Migration Role | Apply `schema.sql` (`47` tables, `41` explicit indexes) on target production PostgreSQL (`sslmode=require`); verify `schema_migrations` version `8.5.001`. |
| 2.3 | Migration Role | Run strict 4-tier FK-ordered data import inside a single atomic transaction (`Decimal` numeric conversion, zero silent skips). |
| 2.4 | Migration Role | Run `setval()` sequence synchronization across all `42` `IDENTITY_TABLES`; confirm `document_sequences.last_seq` matches SQLite strictly. |
| 2.5 | Technical Operator | Validate PostgreSQL `pg_catalog` indexes & FK constraints; execute `reconcile_snapshots()`, `compute_variant_inventory_reconciliation()`, and `compute_payment_and_revenue_reconciliation()` parity checks (**mandatory Go/No-Go gate**). |
| 2.6 | Technical Operator | Switch backend env (`SHOPEASE_DB_ENGINE=postgresql`, pooled least-privilege `DATABASE_URL` with `?sslmode=require`), restart backend, verify `GET /api/health` + `ping_db()`, and confirm frontend connects to HTTPS API cleanly. |

---

## 3. After Cutover Verification (Before Lifting Maintenance Notice)

| Area | Verified By | Verification Checklist |
|---|---|---|
| Auth & RBAC | Tech Operator + Store Owner | Customer login, Admin/Staff login, permission guard enforcement |
| Storefront & Cart | Store Owner | Product browsing, variant selection, delivery area lookup, add/update cart |
| Checkout (COD & Pickup) | Tech Operator | Reversible internal sanity check (if permitted) verifying checkout, order tracking, & stock deduction |
| Online Razorpay | Tech Operator | Verify read-only order/payment display & test webhook readiness (keep `RAZORPAY_MODE=test` on staging first; live keys only after live KYC + verification) |
| Physical POS & Inventory | Counter Staff / Owner | POS catalog search, counter billing stock deduction, stock movements view, cancellation restore |
| Documents & Ops | Admin / Store Owner | Invoice PDF download, POS/payment receipts download, reports (`Asia/Kolkata` dates), notifications outbox, support tickets |
| Traffic Open | Store Owner + Operator | Re-enable `allow_new_orders=true`, lift maintenance `503`, monitor logs & PostgreSQL pool metrics continuously for 60 min |
