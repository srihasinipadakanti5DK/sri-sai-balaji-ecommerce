# Phase 8, Step 8.7 — PostgreSQL Compatibility & Operational Readiness Audit

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Status:** **Phase 8.7 Partially Complete — PostgreSQL Migration Planning and Offline Verification Complete; Live PostgreSQL Rehearsal Pending.**

> Status classification used throughout: **Implemented** | **Tested successfully (SQLite/Offline)** | **Tested with mocks** | **Skipped** | **Not tested (Live PG)** | **Awaiting approval**.

---

## 1. Phase A Gate & Preflight Verification

- **Gates A–E Status:** `psycopg` (`NOT_INSTALLED`), `psycopg_pool` (`NOT_INSTALLED`), `psql`/`pg_isready`/`docker` (`None`), `backend/requirements.txt` untouched, no disposable PostgreSQL database provisioned -> **Awaiting approval**.
- **SQLite Default:** Verified `database.get_db_engine() == "sqlite"` by default (`Implemented` + `Tested successfully`).
- **Protected DB Integrity:** `backend/shopease.db` and `backend/staging_shopease.db` SHA-256 verified unchanged; zero migrations attempted.

---

## 2. Phase B — Compatibility Audit Across All 18 Critical Workflows

| # | Workflow | SQLite Behavior | PostgreSQL Design & Implementation | Transaction / Locking | Potential Risks & Test Status |
|---|---|---|---|---|---|
| 1 | Customer registration & login | `users` `email=? COLLATE NOCASE`; `execute()` `lastrowid` | `_ci_eq('email')` (`LOWER(email)=LOWER(%s)`), `idx_users_email_lower`, `insert_returning_id()` | Auto-commit single write (`execute`) | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 2 | Product & category management | `INSERT OR IGNORE categories`, `COLLATE NOCASE` sort, `cur.lastrowid` | `ON CONFLICT DO NOTHING`, `idx_categories_name_lower`, `_ci_order()`, `insert_returning_id()` | `BEGIN IMMEDIATE` -> `BEGIN` | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 3 | Product variant management | `cur.lastrowid`, `is_default=0` update, active guard | `insert_returning_id()`, `SMALLINT CHECK(0,1)` flags | `BEGIN IMMEDIATE` -> `BEGIN` | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 4 | Cart create & update | Functional unique index `(user_id, product_id, COALESCE(variant_id, 0))` | Identical expression index `idx_cart_user_product_variant` + `ON CONFLICT ... DO UPDATE` | Single-row upsert / `execute()` | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 5 | Online checkout & stock deduction | `BEGIN IMMEDIATE` serializes writers; `stock >= qty` update | `BEGIN` + deterministic sorted `lock_variants_for_update()` + `FOR UPDATE OF pv` + `insert_returning_id()` | Sorted `variant_id` row lock (`FOR UPDATE`) | Verify multi-worker checkout contention in live PG (`Not tested (Live PG)`) |
| 6 | Order cancellation & stock restore | `BEGIN IMMEDIATE`; `order_status` guard + stock restore | `orders ... FOR UPDATE` + sorted `lock_variants_for_update()` | Order row lock + sorted variant locks | `Implemented`, `Tested with mocks`, `Not tested (Live PG)` |
| 7 | Physical POS sales & deduction | `sale_reference` unique idempotency + stock deduction | `BEGIN` + `lock_variants_for_update()` + `insert_returning_id()` + `UNIQUE(sale_reference)` | Sorted variant locks + `sale_reference` unique check | `Implemented`, `Tested with mocks`, `Not tested (Live PG)` |
| 8 | Restock, adjustment & returns | `apply_variant_stock_movement` + partial unique index for returns | `FOR UPDATE OF pv` + `idx_stock_movements_return_ref` partial unique index | Variant row lock + partial unique index | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 9 | Razorpay create & verify | Reuses `created` payment row; `verify` sets `paid` inside tx | `orders ... FOR UPDATE` on verify; `float(order["total"])` arithmetic before `* 100` | `orders ... FOR UPDATE` + status checks | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 10 | Razorpay webhook idempotency | `webhook_events.event_id` UNIQUE + payment/order update | `UNIQUE(event_id)` + `payments ... FOR UPDATE` + `orders ... FOR UPDATE` | Row-level lock + unique `event_id` | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 11 | Refund state transitions | `processing`/`succeeded` duplicate guard + `refund.failed` out-of-order guard | `refunds ... FOR UPDATE` + `orders ... FOR UPDATE` + `insert_returning_id()` | Row-level lock + terminal-state guard | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 12 | Invoice & receipt numbering | `next_document_number()` SQLite insert-ignore + update | Atomic `INSERT ... ON CONFLICT (doc_key, financial_year) DO UPDATE ... RETURNING last_seq` | Atomic PG upsert prevents duplicate sequence | `Implemented`, `Tested with mocks`, `Not tested (Live PG)` |
| 13 | Discount redemption | Atomic `UPDATE discounts ... WHERE used_count < max_uses` + unique promo check | `_ci_eq('code')`, `idx_discounts_code_lower`, `UNIQUE`, atomic SQL `used_count < max_uses` check | Single SQL conditional update + rollback on error | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 14 | Loyalty earning & reversal | `loyalty_ledger.reference_key` UNIQUE (`earn:order:*`, `redeem:*`) + IST expiry | `_ist_ts('created_at') >= _ts_param()`, `UNIQUE(reference_key)`, `NUMERIC(12,4)` rates | Unique `reference_key` idempotency | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 15 | Notification outbox processing | `BEGIN IMMEDIATE` claim + SQLite backoff | `FOR UPDATE SKIP LOCKED` claim + Python UTC backoff + `insert_on_conflict_nothing_returning_id()` | `SKIP LOCKED` prevents double delivery | `Implemented`, `Tested with mocks`, `Not tested (Live PG)` |
| 16 | Customer support | `support_tickets` + `support_ticket_messages` `lastrowid` | `insert_returning_id()`, `_ilike()` search, `SMALLINT` `is_internal_note` | Ownership check + `BEGIN` tx | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 17 | Staff roles & permissions | RBAC `roles`, `permissions`, `user_roles`, `rbac_audit_logs` | `role_permissions` & `user_roles` FKs, `insert_returning_id()`, `ON CONFLICT` | `BEGIN` + active-owner count check | `Implemented`, `Tested successfully (SQLite)`, `Not tested (Live PG)` |
| 18 | Sales & revenue reports | `IST_DATE_EXPR`, `GROUP BY`, `ROUND(SUM(...), 2)` | `_ist_date()` (`AT TIME ZONE 'Asia/Kolkata'::date`), `_norm_day_str()`, `ROUND(numeric, 2)`, `_ilike()` | Read-only snapshots; `GROUP BY` PG-strict verified | `Implemented` & verified SQL; `Not tested (Live PG)` |

*(Additional static check confirmed all `9` `GROUP BY` queries in `main.py` follow strict PostgreSQL functional dependency / column-listing rules, zero literal `%` exist in SQL strings, and `NUMERIC(12, 2)` enables exact `ROUND(numeric, 2)` in PostgreSQL.)*

---

## 3. Phase H — Operational & Performance Readiness Assessment (`Awaiting approval`)

- **Connection Pool Sizing:** `db_adapter` defaults `pool_min=2`, `pool_max=10`, `pool_timeout=10s`, `pool_max_idle=300s`, `pool_max_lifetime=1800s`. Must tune below managed PostgreSQL connection limits (e.g., PgBouncer / Neon pooler in production).
- **Multi-Instance Safety & Rate Limiting:** Current `SlidingWindowRateLimiter` in `main.py` is process-local in memory (`Awaiting approval`: requires Cloudflare WAF rate limits or Redis-backed distributed limiter before scaling beyond 1 backend worker).
- **Outbox Worker Behavior:** `FOR UPDATE SKIP LOCKED` makes multi-worker outbox polling safe without double-sending.
- **Security & Ops:** Requires TLS (`sslmode=require`), least-privilege app DB role (separate from DDL/migration role), automated PITR/daily snapshots, weekly off-site `pg_dump`, and log credential redaction via `redact_db_url()`.
