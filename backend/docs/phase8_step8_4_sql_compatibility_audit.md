# Phase 8, Step 8.4 — Complete SQLite-Specific SQL Compatibility Audit

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Phase:** Phase 8.4 — Phase A & B Audit  
**Inspected Modules:** `backend/db_adapter.py`, `backend/database.py`, `backend/main.py`, `backend/notifications.py`, `backend/pdf_generator.py`, `backend/staging_setup.py`

---

## 1. Phase A Verification of Phase 8.3 Adapter

1. **SQLite Default & Engine Selection:** `resolve_db_config()` defaults to `sqlite` when `SHOPEASE_DB_ENGINE` and PostgreSQL `DATABASE_URL` are unset, preserving SQLite behavior cleanly.
2. **Fail-Loudly Policy:** Invalid `SHOPEASE_DB_ENGINE`, missing `DATABASE_URL`, invalid URL schemes, or `SHOPEASE_DB_ENGINE=postgresql` without `psycopg`/`psycopg_pool` raise explicit `RuntimeError` with zero silent fallback to SQLite.
3. **Secret Masking:** `redact_db_url()` masks usernames/passwords while preserving scheme/host/port/path.
4. **Pool & App Lifecycle:** `startup()` calls `init_db_pool()` + `init_db()`; `shutdown()` calls `close_db_pool()`.
5. **Placeholder Translation & Error Classification:** `convert_qmark_to_percent_s()` skips single/double-quoted strings, line/block comments, `$tag$` blocks, and PG JSONB `?|` / `?&`. `sqlstate` classification handles PG `23*`, `23505`, `23503`, `23514`, `08*`, and `57P01`–`57P03`.
6. **Gaps Confirmed Prior to Phase 8.4 Fixes:**
   - `main.py` still contained `5` `INSERT OR IGNORE`, `14` `COLLATE NOCASE`, `15` `.lastrowid` usages (which return `None` in Psycopg 3), `11` case-insensitive `LIKE ?` search clauses, `23` `IST_DATE_EXPR` (`date(datetime(...))`) usages, `1` direct `datetime(created_at, '+5 hours', '+30 minutes')` loyalty expiry check, and `6` `date()`/`DATE()` report/list filters.
   - `notifications.py` still contained `2` `INSERT OR IGNORE INTO notification_outbox` statements, `2` `.lastrowid` usages in `enqueue_notification()`, and outbox claim `SELECT ... LIMIT ?` without `FOR UPDATE SKIP LOCKED` on PostgreSQL.
   - `main.py` checkout, POS, cancel, payment verification, refund, and webhook transactions did not yet invoke `lock_variants_for_update()` / `FOR UPDATE` row locking on PostgreSQL.

---

## 2. Complete Classified Backend SQLite Inventory

Classification key:
1. SQLite-only and fixed with dual-dialect alternative
2. Already handled by `db_adapter`
3. Safe on both engines
4. Test-only / SQLite-init / staging-utility only
5. Deferred to Phase 8.5+ PostgreSQL schema DDL migration

| Module | Location / Pattern | SQLite-Specific Behavior | PostgreSQL Equivalent | Class & Disposition |
|---|---|---|---|---|
| `main.py` | `L1127, L1148, L1257, L1291, L1550` (`INSERT OR IGNORE`, 5 sites) | Silently skips conflict on `categories(name)` / `wishlist_items(user_id,product_id)` | `INSERT INTO ... VALUES(...) ON CONFLICT DO NOTHING` | **1 -> Implemented** in Phase 8.4 (`ON CONFLICT DO NOTHING` works on SQLite 3.24+ & PG 9.5+) |
| `notifications.py` | `L343, L377` (`INSERT OR IGNORE` in `notification_outbox`) | Duplicate-safe outbox enqueue via `rowcount`/`lastrowid` | `ON CONFLICT DO NOTHING` + `RETURNING id` (`insert_on_conflict_nothing_returning_id`) | **1 -> Implemented** in Phase 8.4 |
| `main.py` | 15 `.lastrowid` usages (`stock_movements`, `products`, `product_variants`, `orders`, `refunds`, `in_store_sales`, `discounts`, `notification_announcements`, `support_tickets`, `support_ticket_messages`, `users`, `payment_receipts`) | `cursor.lastrowid` returns inserted row PK | `INSERT ... RETURNING id` via `db_adapter.insert_returning_id()` | **1 -> Implemented** in Phase 8.4 (0 `.lastrowid` remaining) |
| `notifications.py` | `L339, L354` (`.lastrowid` for `notifications` & `notification_outbox`) | `cursor.lastrowid` after `INSERT` | `insert_returning_id()` / `insert_on_conflict_nothing_returning_id()` | **1 -> Implemented** in Phase 8.4 (0 `.lastrowid` remaining) |
| `main.py` | 9 equality `COLLATE NOCASE` predicates (`users.email`, `categories.name`, `discounts.code`) | Case-insensitive equality via SQLite collation | `_ci_eq(col)` -> `LOWER(col) = LOWER(%s)` | **1 -> Implemented** in Phase 8.4 |
| `main.py` | 5 `ORDER BY ... COLLATE NOCASE ASC` clauses (`products.name`, `categories.name`, `delivery_areas.area_name`) | Case-insensitive alphabetical ordering | `_ci_order(col, 'ASC')` -> `LOWER(col) ASC, col ASC` | **1 -> Implemented** in Phase 8.4 |
| `main.py` | 11 `LIKE ?` search predicates (`products`, `orders`, `in_store_sales`, `notifications`, `customers`, `support_tickets`, `staff`, `invoices`, `pos_receipts`, `payment_receipts`) | SQLite `LIKE` is ASCII case-insensitive; PG `LIKE` is case-sensitive | `_ilike(col)` -> `col ILIKE %s` | **1 -> Implemented** in Phase 8.4 |
| `main.py` | `L1762` (`datetime(created_at, '+5 hours', '+30 minutes') >= ?`) | SQLite datetime modifier for loyalty point expiry in IST | `_ist_ts('created_at') >= _ts_param()` (`AT TIME ZONE 'Asia/Kolkata'::timestamp`) | **1 -> Implemented** in Phase 8.4 |
| `main.py` | `L3921` (`IST_DATE_EXPR`) + 22 usages across summary, sales trend, online sales, POS sales, product sales, payment breakdown | `date(datetime(col, '+5 hours', '+30 minutes'))` | `_ist_date(col)` -> `((col)::timestamptz AT TIME ZONE 'Asia/Kolkata')::date` + `_norm_day_str()` | **1 -> Implemented** in Phase 8.4 (`IST_DATE_EXPR` removed) |
| `main.py` | 6 `date()`/`DATE()` query filters (`notifications` `L5057/5060`, `customers` `L5456/5459`, `invoices` `L7077/7080`) | `date(col) >= date(?)` | `_date_col(col) >= _date_param()` (`(col)::date >= (%s)::date`) | **1 -> Implemented** in Phase 8.4 |
| `main.py` & `notifications.py` | 34 `BEGIN IMMEDIATE` statements | SQLite write lock escalation | Mapped to `BEGIN` in `DBConnection._prepare_sql()` | **2 -> Handled by `db_adapter`** |
| `notifications.py` | `L286–L396` (`SAVEPOINT` / `RELEASE SAVEPOINT` / `ROLLBACK TO SAVEPOINT`) | Nested savepoints inside caller transaction | Identical SQL syntax in PostgreSQL | **3 -> Safe on both engines** |
| `main.py` | `L1492, L2505, L7450` (`ON CONFLICT (...) DO UPDATE SET ...`) | Cart & settings upsert | Supported on PostgreSQL when matching unique index/constraint exists | **3 & 5 -> Safe syntax; PG expression index required in Phase 8.5 schema** |
| `main.py` & `notifications.py` | Critical transactions (`apply_variant_stock_movement`, `checkout`, `cancel`, `admin_in_store_sale`, `verify_razorpay_payment`, `razorpay_webhook`, `admin_update_tracking`, `process_notification_outbox`) | Single-writer `BEGIN IMMEDIATE` serialization | Deterministic `lock_variants_for_update()` (sorted `variant_id`), `FOR UPDATE`, and `FOR UPDATE SKIP LOCKED` on PG | **1 -> Implemented** in Phase 8.4 |
| `database.py` | `init_db()`: `PRAGMA` (17 sites), `sqlite_master` (2), `AUTOINCREMENT` (44), `COLLATE NOCASE` DDL (3), `INSERT OR IGNORE` seed (12) | SQLite schema creation & incremental column checks | Guarded by `if get_db_engine() == "postgresql":` connectivity check; PG DDL belongs to dedicated schema migration | **4 & 5 -> SQLite-init only; PG schema deferred to Phase 8.5** |
| `database.py` | `next_document_number()` & `execute()` | Dual-branch (`ON CONFLICT ... RETURNING last_seq` on PG; SQLite upsert on SQLite) | Atomic `ON CONFLICT (doc_key, financial_year) DO UPDATE ... RETURNING last_seq` | **2 -> Handled by `database.py` + `db_adapter`** |
| `staging_setup.py` | `L34` (`COLLATE NOCASE`), `L76–77` (`PRAGMA`) | SQLite local staging fixture helper | Staging SQLite-only CLI utility | **4 -> SQLite staging utility only** |
| `pdf_generator.py` | None | Pure PDF rendering (no SQL) | N/A | **3 -> Engine-agnostic** |

Note: Checked all string literals in `main.py` and `notifications.py` via Python AST scan — **0** unescaped literal `%` characters exist inside any SQL string.
