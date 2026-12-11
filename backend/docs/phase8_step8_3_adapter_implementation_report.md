# Phase 8, Step 8.3 — Database Adapter Implementation Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Scope:** Dual Database Adapter Implementation (`SQLite` + optional `PostgreSQL`)  
**Status:** SQLite Adapter Implementation Complete – PostgreSQL Integration Pending

---

## 1. Files Created and Modified

| File | Role | Summary of Changes |
|---|---|---|
| `backend/db_adapter.py` | Created | Implemented the unified database compatibility layer supporting SQLite (default) and optional PostgreSQL via `psycopg` / `psycopg_pool`. |
| `backend/database.py` | Modified | Integrated `db_adapter` into `get_connection()`, `init_db()`, `next_document_number()`, `execute()`, and exposed `get_db_config()`, `get_db_engine()`, `init_db_pool()`, `close_db_pool()`, and `ping_db()`. Added runtime staging guard inside `get_connection()`. |
| `backend/main.py` | Modified | Imported `init_db_pool`, `close_db_pool`, `get_db_engine`, and `ping_db`; wired `init_db_pool()` into `@app.on_event("startup")` and added `@app.on_event("shutdown")` calling `close_db_pool()`. |
| `backend/notifications.py` | Modified | Removed direct `sqlite3` type dependencies, replaced `INSERT OR IGNORE` in `get_or_create_preferences()` with portable `ON CONFLICT (user_id) DO NOTHING`, and computed retry backoff timestamps (`next_attempt_at`) in Python UTC instead of SQLite `datetime('now', ...)`. |
| `backend/tests/test_step8_3_db_adapter.py` | Created | Added 9 isolated unit tests covering engine selection, URL redaction, missing `psycopg` fail-loudly behavior, SQLite CRUD, transactions/savepoints, error classification, placeholder scanning, dialect helpers, mocked PostgreSQL execution, notifications backoff, and app lifecycle hooks. |

Untouched protected files:
- `backend/shopease.db` (unchanged: size `471040` bytes, integrity `ok`, FK check clean)
- `backend/staging_shopease.db` (unchanged: size `524288` bytes, Orders 11 & 12 preserved)
- `backend/.env`, `backend/.env.example`, `backend/requirements.txt` (untouched)
- Running staging daemons `task-2784` (`127.0.0.1:8001`) and `task-2563` (`http://localhost:5174`) left untouched.

---

## 2. Core Capabilities Implemented in `backend/db_adapter.py`

1. **Explicit Engine Selection (`resolve_db_config`, `DBConfig`)**
   - Defaults to SQLite unless `SHOPEASE_DB_ENGINE=postgresql` or an explicit `postgresql://` / `postgres://` URL is set without `SHOPEASE_DB_ENGINE=sqlite`.
   - Uses `SHOPEASE_TEST_DATABASE_URL` when `SHOPEASE_ENV=test` (when provided).
   - Fails explicitly with `RuntimeError` if an unsupported engine, missing PostgreSQL URL, invalid URL scheme, or missing `psycopg`/`psycopg_pool` dependency is encountered — never falls back silently to SQLite.
   - Provides `redact_db_url()` to mask embedded credentials in diagnostics.

2. **Connection & Pool Lifecycle (`DBConnection`, `DBCursor`, `CompatDictRow`, `_PoolRegistry`, `open_connection`, `init_pool`, `close_pool`)**
   - Preserves `sqlite3.Row` / `CompatDictRow` semantics (key lookup, positional indexing, `dict(row)`).
   - Maps `BEGIN IMMEDIATE` to `BEGIN` on PostgreSQL.
   - Manages optional `psycopg_pool.ConnectionPool` initialization and clean shutdown.

3. **State-Machine Placeholder Conversion (`convert_qmark_to_percent_s`)**
   - Translates SQLite `?` bind markers to PostgreSQL `%s` while preserving `'...'` single-quoted literals, `"..."` double-quoted identifiers, `--` line comments, `/* ... */` block comments, `$tag$...$tag$` dollar-quoted strings, and PostgreSQL JSONB `?|` / `?&` operators.

4. **Transactions, Helpers & Error Classification**
   - `insert_returning_id()`, `write_transaction()`, `savepoint()`
   - Dialect helpers: `ci_eq()`, `ilike()`, `ist_date_expr()`, `date_col_expr()`, `for_update_clause()`, `lock_variants_for_update()`
   - Unified exception helpers: `is_integrity_error()`, `is_unique_violation()`, `is_foreign_key_violation()`, `is_check_violation()`, `is_operational_error()`, supporting both SQLite exceptions and Psycopg exception classes / SQLSTATE codes (`23505`, `23503`, `23514`, `23*`, `08*`, `57P01`–`57P03`).
   - `ping_connection()` health probe helper.

---

## 3. PostgreSQL Compatibility Adjustments

- `database.init_db()`: Guards SQLite `PRAGMA` statements and SQLite DDL so PostgreSQL mode only performs a `SELECT 1` connectivity check rather than executing SQLite pragmas.
- `database.next_document_number()`: Uses atomic `INSERT ... ON CONFLICT (doc_key, financial_year) DO UPDATE SET last_seq = ... RETURNING last_seq` when `conn.engine == "postgresql"`, while preserving existing SQLite sequence logic.
- `database.execute()`: Uses `db_adapter.insert_returning_id()` for PostgreSQL `INSERT` statements so `lastrowid` semantics remain consistent.
