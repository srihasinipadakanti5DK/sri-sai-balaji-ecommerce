# Phase 8, Step 8.4 — SQL Compatibility Implementation Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Status:** Phase 8.4 Complete — SQL Compatibility Implemented and SQLite Regression Verified; Live PostgreSQL Integration Pending.

---

## 1. Files Modified / Added

| File | Action | Summary of Implementation |
|---|---|---|
| `backend/db_adapter.py` | Modified | Added `insert_on_conflict_nothing_returning_id()`, `ci_order_by()`, `ist_timestamp_expr()`, `timestamp_param_expr()`, and `date_param_expr()`. |
| `backend/main.py` | Modified | Replaced all 5 `INSERT OR IGNORE`, all 15 `.lastrowid`, all 14 `COLLATE NOCASE`, all 11 `LIKE ?`, `IST_DATE_EXPR` (`22` usages + definition), loyalty IST timestamp query, and 6 `date()` filters with `db_adapter` helpers; normalized report day values (`_norm_day_str`); added deterministic `lock_variants_for_update()` and PostgreSQL `FOR UPDATE` row locking on critical checkout, POS, cancel, payment verify, and webhook paths. |
| `backend/notifications.py` | Modified | Replaced remaining `INSERT OR IGNORE` and `.lastrowid` calls with `ON CONFLICT DO NOTHING`, `insert_returning_id()`, and `insert_on_conflict_nothing_returning_id()`; added `FOR UPDATE SKIP LOCKED` on PostgreSQL outbox claim queries. |
| `backend/tests/test_step8_4_sql_compatibility.py` | Created | Added 8 isolated tests verifying conflict handling, outbox locking, dialect helpers, loyalty expiry, product case-insensitive search/sort, deterministic variant locking ordering, PostgreSQL `init_db()` DDL guard, fail-loudly startup, and static AST/regex runtime audit. |

`backend/database.py` (including runtime staging guard in `get_connection()`, PostgreSQL `init_db()` skip-SQLite-DDL guard, `next_document_number()` dual dialect, and `execute()` `insert_returning_id`) and `backend/tests/test_step8_3_db_adapter.py` remain integrated and passing.

---

## 2. Key Technical Details

1. **Conflict Handling (`ON CONFLICT DO NOTHING`)**
   - Avoided mechanical conversion of `INSERT OR REPLACE` (none existed in runtime SQL; all 7 runtime `INSERT OR IGNORE` calls were in `main.py` categories/wishlist and `notifications.py` outbox).
   - Converted all 7 to explicit `ON CONFLICT DO NOTHING`, supported on SQLite 3.24+ (verified version `3.50.4` in `.venv`) and PostgreSQL 9.5+.
   - For `notifications.py` in-app outbox insert requiring the new row ID for `notification_delivery_logs`, implemented `db_adapter.insert_on_conflict_nothing_returning_id()` returning `Optional[int]`.

2. **Inserted Primary Keys (`.lastrowid` Removal)**
   - Psycopg 3 cursors return `cursor.lastrowid = None`. All 17 `.lastrowid` references across `main.py` and `notifications.py` were replaced with `db_adapter.insert_returning_id()` / `insert_on_conflict_nothing_returning_id()`.

3. **Case-Insensitive Matching & Ordering**
   - Replaced all 9 `= ? COLLATE NOCASE` predicates with `_ci_eq(col)` and all 5 `ORDER BY ... COLLATE NOCASE ASC` clauses with `_ci_order(col, "ASC")`.
   - Replaced all 11 user/admin search `LIKE ?` predicates with `_ilike(col)` (`ILIKE %s` on PG, `LIKE ?` on SQLite).

4. **Asia/Kolkata IST & Calendar Date Semantics**
   - Replaced `IST_DATE_EXPR` and its 22 report query usages with `_ist_date(col)` (`db_adapter.ist_date_expr`) plus `_norm_day_str()` so both SQLite `str` and PostgreSQL `datetime.date` return exact `'YYYY-MM-DD'` strings.
   - Preserved loyalty expiry IST comparison using `_ist_ts('created_at') >= _ts_param()`.

5. **Concurrency & Locking Preservation**
   - Added `db_adapter.lock_variants_for_update()` (sorted ascending `variant_id`) inside online checkout, physical POS sales, customer order cancellation, and admin order cancellation.
   - Appended PostgreSQL `FOR UPDATE` (`FOR UPDATE OF pv` inside `apply_variant_stock_movement`, `FOR UPDATE` inside order/payment/refund/webhook locks) and `FOR UPDATE SKIP LOCKED` on PostgreSQL notification outbox claim queries, leaving SQLite `BEGIN IMMEDIATE` behavior unchanged.
