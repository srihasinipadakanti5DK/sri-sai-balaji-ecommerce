# Phase 8.2: Environment Audit, Adapter Strategy & SQLite-to-PostgreSQL Compatibility Inventory

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Stage:** Phase A & Phase B Complete — **READ-ONLY AUDIT; AWAITING APPROVALS**

---

## 1. Phase A — Current Environment, Staging Version & Dependency Audit

### A1. Running Services & Ports
- **Staging Backend (`task-2784`):** `RUNNING` on `127.0.0.1:8001` (`SHOPEASE_ENV=staging`, `SHOPEASE_DB_PATH=C:\Users\sudha\ShopEase\backend\staging_shopease.db`, `RAZORPAY_MODE=test`, started `2026-12-10T05:43:20Z`).
- **Staging Frontend (`task-2563`):** `RUNNING` on `http://localhost:5174/` (`VITE_API_BASE_URL=http://127.0.0.1:8001`, HTTP `200`).
- **Cloudflare Tunnel (`task-2824`):** Remains **STOPPED** (not running).
- **Local PostgreSQL / Docker Check:** Neither `psql`, `pg_isready`, nor `docker` is currently installed on this Windows host.

### A2. Running Backend Version Verification
- Live HTTP probe to `http://127.0.0.1:8001/api/health` with `Host: evil.attacker.invalid` returned **HTTP 200** (`{"status":"success","message":"Sri Sai Balaji Kirana and General Stores backend is running"}`), and `task-2784` started at `05:43:20Z` prior to the Phase 7.9 edits to `backend/main.py` (`mtime=1796889163.0459304`).
- **Finding:** `task-2784` is still running **pre-Phase-7.9 code** in memory (without `resolve_secret_key()`, `TrustedHostMiddleware`, tightened CORS, `SlidingWindowRateLimiter`, or the `refund.failed` out-of-order guard).
- **Action Required (`Pending Approval`):** Stop and restart `task-2784` (with `--no-proxy-headers`) so the staging backend runs the Phase 7.9 hardened code.

### A3. Dependency Security Audit
- **`pip-audit`:** **Not installed** (`No module named pip_audit`, exit `1`). Backend dependency vulnerability audit remains **PENDING** (`Requires approval` to install `pip-audit` inside `backend/.venv`).
- **Backend `requirements.txt`:** `fastapi==0.165.2`, `uvicorn==0.55.0` (15 packages installed in `.venv`, zero PostgreSQL drivers installed yet).
- **Frontend `package.json` / `package-lock.json`:** `react ^19.3.1`, `react-dom ^19.3.1` (dev: `vite ^8.4.0`, `@vitejs/plugin-react ^6.3.0`, `oxlint ^1.94.0`). Earlier Phase 7.9 `npm audit` reported **0 vulnerabilities**.

---

## 2. Phase B1 — Database Adapter Architecture Comparison

| Approach | Rewrite Effort | Inventory & Payment Safety | Dual-DB (SQLite Tests + PG Prod) | Beginner Maintainability | Verdict |
|---|---|---|---|---|---|
| **1. Lightweight Custom Adapter (`sqlite3` + raw `psycopg`)** | Low | Manual row locking helpers required | Good | Medium (custom dialect translation) | Viable, best combined with Option 4 |
| **2. SQLAlchemy Core** | High (~420 execute sites / 1,174 params) | Strong | Good | Moderate learning curve | Excessive rewrite for current phase |
| **3. SQLAlchemy ORM** | Very High (all endpoints + dict schemas) | Risk of subtle detached/lazy session bugs | Good | Steepest learning curve | Rejected — unnecessary risk |
| **4. Psycopg 3 + Small Compatibility Layer (`Recommended`)** | **Low–Moderate (focused, incremental)** | **Strong (`psycopg_pool` + explicit `SELECT ... FOR UPDATE` + atomic transactions)** | **Excellent (`sqlite3` isolated tests preserved + PG disposable/prod DB)** | **High (readable SQL, no hidden ORM behavior)** | **RECOMMENDED** |

### Why **Psycopg 3 (`psycopg[binary]` + `psycopg_pool`) + Small Compatibility Layer** is Recommended
1. Preserves all existing `sqlite3` isolated automated tests (`21/21` suites, `79/79` tests) and existing SQLite development files without breaking `backend/shopease.db` or `staging_shopease.db`.
2. Keeps plain, transparent SQL so a beginner developer can read every query and debug payments/inventory directly.
3. Supports PostgreSQL native row-level locks (`SELECT ... FOR UPDATE` on `product_variants`, `orders`, `payments`, `refunds`, `document_sequences`), connection pooling (`psycopg_pool.ConnectionPool`), `INSERT ... RETURNING id`, and `ON CONFLICT DO NOTHING`.

---

## 3. Phase B2 — Complete SQLite Compatibility Inventory (Current Codebase)

Audited across all 29 Python files under `backend/` (excluding `.venv`). **Core Application Totals** (`database.py`, `main.py`, `notifications.py`, `migrate_addresses.py`, `staging_setup.py`):

| Pattern | `database.py` | `main.py` | `notifications.py` | `staging_setup.py` / `migrate_addresses.py` | Core Total | PostgreSQL Migration Strategy |
|---|---:|---:|---:|---:|---:|---|
| `?` parameter placeholders | 75 | 1,027 | 53 | 19 / 0 | **1,174** | Translate `?` -> `%s` outside string literals in compatibility layer (or standardize) |
| `(conn\|db\|c).execute(` | 183 | 204 | 26 | 0 / 7 | **420** | Route through unified connection/cursor wrapper with `.fetchone()` dict rows |
| `CURRENT_TIMESTAMP` | 55 | 46 | 7 | 0 / 1 | **109** | Works in PG; normalize schema timestamp types (`TIMESTAMPTZ` / ISO text) |
| `AUTOINCREMENT` | 44 | 0 | 0 | 0 / 1 | **45** | PG `GENERATED BY DEFAULT AS IDENTITY` + `setval()` post-import |
| `BEGIN IMMEDIATE` | 1 | 32 | 2 | 0 / 1 | **36** | PG `BEGIN` + explicit `SELECT ... FOR UPDATE` on contended rows |
| `LIKE` (case-insensitive in SQLite ASCII) | 0 | 34 | 0 | 0 / 0 | **34** | Replace with `ILIKE` in PG or portable `LOWER(col) LIKE LOWER(?)` |
| `PRAGMA ` statements | 18 | 0 | 0 | 2 / 2 | **22** | Replace schema introspection with `information_schema` / migration tracking table |
| `INSERT OR IGNORE` | 12 | 5 | 3 | 0 / 0 | **20** | PG `INSERT INTO ... ON CONFLICT DO NOTHING` (via portable helper/dialect SQL) |
| `COLLATE NOCASE` | 3 | 14 | 0 | 1 / 0 | **18** | PG `LOWER(col)` expressions + `UNIQUE (LOWER(email))` index |
| `date(...)` SQL calls | 0 | 18 | 0 | 0 / 0 | **18** | Notice `main.py:5049,5052,5448,5451,7069,7072` `date(col) >= date(?)` -> `(col)::date` in PG |
| `.lastrowid` | 1 | 15 | 2 | 0 / 0 | **18** | PG `INSERT ... RETURNING id` wrapped into `execute()` returning `{"lastrowid": ...}` |
| `sqlite3` imports/refs | 3 | 0 | 4 | 0 / 2 | **9** | Isolate `sqlite3` imports inside adapter module only |
| `datetime(...)` / `strftime(...)` SQL | 0 | 3 (`datetime` 2, `strftime` 1) | 1 (`datetime`) | 0 / 0 | **4** | `main.py:3913` `IST_DATE_EXPR` -> PG `(col::timestamptz AT TIME ZONE 'Asia/Kolkata')::date`; `notifications.py:553` compute retry timestamp in Python |
| `sqlite_master` | 2 | 0 | 0 | 0 / 0 | **2** | Replace with `information_schema.tables` on PG |
| `.executemany(` / `row_factory` | 2 (1 each) | 0 | 0 | 0 / 0 | **2** | Abstract in adapter (`dict_row` factory in `psycopg`) |

*(Additionally, `backend/tests/` contains direct `sqlite3` setup/verification helpers in 17 test files that can continue targeting isolated SQLite DBs while dedicated PostgreSQL parity tests exercise the PostgreSQL adapter against a disposable PostgreSQL test DB.)*

---

## 4. Approvals Needed Before Next Execution Step

1. **Restart Staging Backend `task-2784`?** (Required so `127.0.0.1:8001` loads Phase 7.9 security hardening; currently verified running pre-7.9 code.)
2. **Install `pip-audit` in `backend/.venv`?** (`pip install pip-audit` — required to complete the backend dependency vulnerability audit.)
3. **Approve Adapter Strategy & PostgreSQL Driver / Disposable DB Setup?**
   - Strategy: **Psycopg 3 (`psycopg[binary]`, `psycopg_pool`) + Small Compatibility Layer**.
   - Packages needed when ready to build & test PostgreSQL: `psycopg[binary]`, `psycopg_pool` in `backend/.venv`, plus let us know how you prefer to provide a **disposable PostgreSQL test database** (e.g., local PostgreSQL/Docker install vs. a free disposable Neon branch/test URL since neither `psql` nor `docker` is currently installed on this PC).
