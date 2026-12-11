# Phase 8, Step 8.3 — PostgreSQL Readiness & Remaining Items Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Assessment Status:** SQLite Adapter Implementation Complete – PostgreSQL Integration Pending

---

## 1. Current Environment Capabilities

| Dependency / Tool | Status | Notes |
|---|---|---|
| `psycopg` | NOT INSTALLED | `db_adapter.PSYCOPG_AVAILABLE` is `False`; requesting `SHOPEASE_DB_ENGINE=postgresql` fails explicitly without falling back to SQLite. |
| `psycopg_pool` | NOT INSTALLED | Pool management (`_PoolRegistry`) implemented and guarded until approved package installation. |
| PostgreSQL Server / `psql` / `docker` | NOT INSTALLED | No local or containerized PostgreSQL instance is currently running. |
| Live PostgreSQL Execution Tests | **NOT RUN** | Mocked unit tests verified query conversion, dialect helpers, `RETURNING`, `ON CONFLICT`, and SQLSTATE mapping; live database execution requires a real PostgreSQL instance. |

---

## 2. What Is Ready Now

1. `backend/db_adapter.py` provides:
   - Engine selection (`resolve_db_config`) and pool management (`init_pool`, `close_pool`, `open_connection`)
   - Connection wrapper (`DBConnection`, `DBCursor`, `CompatDictRow`)
   - State-machine `?` -> `%s` converter (`convert_qmark_to_percent_s`)
   - PostgreSQL `INSERT ... RETURNING` helper (`insert_returning_id`)
   - Transaction / savepoint helpers (`write_transaction`, `savepoint`)
   - Dialect helpers (`ci_eq`, `ilike`, `ist_date_expr`, `date_col_expr`, `for_update_clause`, `lock_variants_for_update`)
   - SQLSTATE & exception classification helpers (`is_integrity_error`, `is_unique_violation`, `is_foreign_key_violation`, `is_check_violation`, `is_operational_error`)
2. `backend/database.py` routes connections through `db_adapter`, supports PostgreSQL atomic `ON CONFLICT ... RETURNING last_seq` in `next_document_number()`, and guards `init_db()` against SQLite `PRAGMA`/DDL on PostgreSQL.
3. `backend/main.py` initializes and closes the pool cleanly on FastAPI startup/shutdown.
4. `backend/notifications.py` computes retry backoff timestamps cleanly in Python UTC and uses portable `ON CONFLICT (user_id) DO NOTHING` for notification preferences.

---

## 3. Remaining Work Requiring Explicit User Approval (Next Sub-Phases)

Before live PostgreSQL integration and data migration can run, the following separate steps must be explicitly approved:

1. **Dependency Installation (not yet run):** Approve adding/installing `psycopg[binary]` and `psycopg-pool` in `backend/requirements.txt` and `backend/.venv`.
2. **PostgreSQL Dialect Alignment in Remaining `main.py` / `notifications.py` SQL Queries:** Audit and migrate remaining SQLite-specific SQL expressions inside `backend/main.py` and `backend/notifications.py` (such as `IST_DATE_EXPR`, `COLLATE NOCASE` / `LIKE` queries, `INSERT OR IGNORE` / `INSERT OR REPLACE` statements, and `datetime('now', ...)` expressions) to use `db_adapter` dialect helpers when running under PostgreSQL.
3. **Disposable PostgreSQL Test Server & Schema Migration:** Provision a disposable PostgreSQL test database, create the PostgreSQL DDL schema per `phase8_step8_2_sqlite_postgresql_schema_migration_plan.md`, and run live PostgreSQL + SQLite dual-engine regression tests (replacing `NOT RUN` status with real execution results).
