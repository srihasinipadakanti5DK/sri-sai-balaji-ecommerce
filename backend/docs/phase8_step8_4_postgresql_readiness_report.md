# Phase 8, Step 8.4 — PostgreSQL Readiness & Security Review Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Status:** Phase 8.4 Complete — SQL Compatibility Implemented and SQLite Regression Verified; Live PostgreSQL Integration Pending.

---

## 1. Test Coverage Boundary Matrix

| Capability | SQLite Tested (Real) | Mocked PostgreSQL Tested | Live PostgreSQL Execution |
|---|---|---|---|
| Default `sqlite` engine & staging DB guard | Yes | N/A | N/A |
| Explicit PG config validation (`DATABASE_URL`, no silent fallback) | Yes | Yes | **NOT RUN** |
| Missing `psycopg` / `psycopg_pool` fail-loudly behavior | Yes | Yes | **NOT RUN** |
| Password redaction (`redact_db_url`) | Yes | N/A | **NOT RUN** |
| `?` -> `%s` scanner (quotes, comments, `$tag$`, `?\|`, `?&`) | Yes | N/A | **NOT RUN** |
| `INSERT ... ON CONFLICT DO NOTHING` + `RETURNING id` | Yes | Yes (`_SpyPGConn`) | **NOT RUN** |
| `insert_returning_id()` replacing `.lastrowid` | Yes | Yes | **NOT RUN** |
| Case-insensitive equality, `ILIKE`, `LOWER()` sort | Yes | Yes (SQL helper output) | **NOT RUN** |
| Asia/Kolkata IST timestamps/dates & date range casting | Yes | Yes (`_norm_day_str`, SQL helpers) | **NOT RUN** |
| Deterministic sorted variant locking & `FOR UPDATE` / `SKIP LOCKED` | Yes (`BEGIN IMMEDIATE`) | Yes (`_SpyPGConn`) | **NOT RUN** |
| `init_db()` skips SQLite `PRAGMA` & DDL in PG mode | N/A | Yes | **NOT RUN** |
| Connection pool open/return/close & `sslmode=require` libpq URI | **NOT RUN** | **NOT RUN** (`psycopg` not installed) | **NOT RUN** |
| Full PostgreSQL schema DDL creation & multi-client concurrency | **NOT RUN** | **NOT RUN** | **NOT RUN** |

---

## 2. Phase G Readiness Checklist

1. **PostgreSQL Engine Configuration:** Validated in `resolve_db_config()`; supports `DATABASE_URL` and `SHOPEASE_TEST_DATABASE_URL` with isolation guard in `test` mode.
2. **Driver Import Behavior:** `PSYCOPG_AVAILABLE` cleanly guards missing `psycopg` / `psycopg_pool` and refuses silent fallback to SQLite.
3. **Connection Pool Configuration:** Configurable `SHOPEASE_PG_POOL_MIN/MAX/TIMEOUT/MAX_IDLE/MAX_LIFETIME`; safe `pool.putconn` rollback reset callback implemented; initialized/closed on FastAPI startup/shutdown.
4. **TLS & Timeouts:** `DATABASE_URL` passes through standard libpq parameters (`?sslmode=require`) and pool timeout settings (`pool_timeout`).
5. **SQL Dialect & Transactions:** Runtime `main.py`, `notifications.py`, and `database.py` SQL queries now use dialect helpers cleanly; `write_transaction`, `savepoint`, `lock_variants_for_update`, and `for_update_clause` are integrated.
6. **Schema Initialization Limitation (Critical):** `database.init_db()` creates SQLite tables only. In PostgreSQL mode, `init_db()` only executes `SELECT 1` and intentionally does **not** run PostgreSQL DDL — therefore PostgreSQL schema creation from `phase8_step8_2_sqlite_postgresql_schema_migration_plan.md` must be executed in a separately approved phase before connecting live endpoints to a PostgreSQL database.

---

## 3. Phase H Security & Reliability Review

- **SQL Injection / Dynamic SQL Safety:** Dynamic clauses in `main.py`, `database.py`, and `db_adapter.py` use parameterized binds (`?` / `%s`) and allow-listed column/sort mappings; `_VALID_IDENT_RE` validates dynamic identifiers for `RETURNING` and `SAVEPOINT` names; `ci_order_by` rejects non-`ASC`/`DESC` directions.
- **Credential & URL Leakage:** `redact_db_url()` masks URL credentials; pool errors/config validation errors avoid dumping passwords.
- **Connection / Transaction Leaks:** `DBConnection.__exit__` and `write_transaction` commit or roll back cleanly and close/release pooled connections in `finally`.
- **Deadlock / Duplicate Risks:** Multi-item checkout, POS, and cancel flows lock `product_variants` in deterministic ascending `id` order; notification outbox uses `ON CONFLICT DO NOTHING` + idempotency keys + `FOR UPDATE SKIP LOCKED` on PG; Razorpay webhooks and document sequences run inside serialized transactions (`FOR UPDATE` / atomic `ON CONFLICT ... DO UPDATE ... RETURNING last_seq`).
- **Unsafe Fallback Prevented:** Both startup and runtime reject misconfigured PostgreSQL configs instead of silently opening SQLite.
