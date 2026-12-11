# Phase 8, Step 8.5 — Disposable PostgreSQL Database Setup & Guard Design

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Modules Created:**
- [postgres_test_config.py](file:///C:/Users/sudha/ShopEase/backend/tests/postgres_test_config.py)
- [init_postgres_schema.py](file:///C:/Users/sudha/ShopEase/backend/postgresql/init_postgres_schema.py)

---

## 1. Environment Separation & Safety Rules

1. **No Implicit `.env` Reads:**
   - `postgres_test_config.get_disposable_pg_target_from_env()` reads ONLY `SHOPEASE_PG_DISPOSABLE_TEST_URL` and **never** reads `DATABASE_URL` or `backend/.env` implicitly.
2. **Environment Classification (`classify_target_environment`):**
   - `local_disposable`: `localhost` / `127.0.0.1` / `::1` AND database name contains a recognized disposable token (`test`, `disposable`, `scratch`, `qa`, `sandbox`, `ci_pg`, `ephemeral`) with zero forbidden production tokens (`prod`, `production`, `live`, `primary`, `main_db`, `shopease_real`, `billing_live`).
   - `cloud_disposable`: Remote host ONLY when `SHOPEASE_PG_CLOUD_DISPOSABLE_APPROVED=true` is explicitly set AND the database name carries a disposable token (never assumes a newly created cloud database is disposable by default).
   - `production`: Rejected immediately (`RuntimeError`).
3. **Razorpay Safety Guard:**
   - Refuses test execution whenever `RAZORPAY_MODE=live`.
4. **Credential Redaction:**
   - All URL error and status messages pass through `mask_postgres_url()` (`db_adapter.redact_db_url()`), masking usernames/passwords with `***`.
5. **Runtime Server Identity Verification (`verify_disposable_postgres_identity`):**
   - Queries `SELECT current_database() AS db_name` upon connecting and verifies the connected database matches the validated disposable database name and disposable naming policy before applying any DDL or tests.
6. **Explicit Separate Schema Initialization:**
   - `database.init_db()` in application startup skips SQLite DDL/PRAGMAs on PostgreSQL and only pings `SELECT 1`.
   - `init_postgres_schema.initialize_disposable_postgres_schema()` requires `confirm_disposable=True`, validates `schema.sql` and `seed_reference_data.sql` cleanly, enforces `schema_migrations` version `8.5.001`, and refuses execution if `psycopg` is unavailable.

---

## 2. Current Provisioning Status

- **Local PostgreSQL / Docker / Cloud Disposable DB:** Not installed or provisioned (awaiting explicit user decision under Section 16 Approval Gates A–E).
