# 02 — Project Architecture and Environment

## 1. Directory Structure

- **Project Root / Git Root:** `C:\Users\sudha\ShopEase`
- **Backend (`backend/`):**
  - Core modules: `main.py` (188 routes), `database.py`, `db_adapter.py`, `notifications.py`, `pdf_generator.py`, `staging_setup.py`, `migrate_addresses.py`
  - Environment & deps: `.env` (untracked), `.env.example` (tracked), `requirements.txt` (tracked), `.venv/` (untracked)
  - Databases: `shopease.db` (+ `-shm`/`-wal`), `staging_shopease.db` (+ `-shm`/`-wal`), 18 timestamped `shopease_backup_*.db` files in `backend/`, plus `backend/backups/shopease_backup_phase6_17_20261209_193639.db`
  - PostgreSQL prep (`backend/postgresql/`): `schema.sql`, `seed_reference_data.sql`, `init_postgres_schema.py`, `migrate_sqlite_to_postgres.py`
  - Tests (`backend/tests/`): 27 `test_*.py` suites + `postgres_test_config.py`
  - Documentation (`backend/docs/`): 90+ markdown reports (prior to this audit)
- **Frontend (`frontend/`):**
  - `src/`: `App.jsx`, `main.jsx`, `api/client.js`, `context/AuthContext.jsx`, `utils/razorpay.js`, `styles/` (`admin.css`, `storefront.css`), `components/` (28 `.jsx` files)
  - Build/deps: `package.json`, `package-lock.json`, `vite.config.js`, `.oxlintrc.json`, `node_modules/` (untracked), `dist/` (untracked)

## 2. Installed Versions vs. Declared Dependencies

| Component | Declared | Installed / Detected | Status |
|---|---|---|---|
| OS | Windows | `Microsoft Windows NT 10.0.26300.0` | Verified |
| Python (`backend/.venv`) | Python 3 | `Python 3.14.2` | Verified |
| FastAPI | `fastapi==0.165.2` | `0.165.2` | Exact match |
| Uvicorn | `uvicorn==0.55.0` | `0.55.0` | Exact match |
| Pydantic / Starlette | *(transitive)* | `pydantic 2.14.4`, `starlette 1.10.0` | Installed |
| SQLite | stdlib `sqlite3` | Python 3.14 stdlib | Verified |
| `psycopg` / `psycopg_pool` | *Not in `requirements.txt`* | **NOT INSTALLED** | Missing (Gates A–C) |
| PostgreSQL Server / Client | *External* | **NOT INSTALLED** (`C:\Program Files\PostgreSQL` absent) | Missing (Gate D) |
| Docker | *Optional* | **NOT INSTALLED** (`C:\Program Files\Docker` absent) | Missing |
| Node.js / npm | Vite/React | `v26.14.0` / `npm 11.21.3` (`npm.cmd`) | Verified (`npm.ps1` blocked by PS policy) |
| React / React DOM | `^19.3.1` | Declared in `package.json` | Verified |
| Vite / oxlint | `^8.4.0` / `^1.94.0` | Declared in `package.json` | Verified (`oxlint` executed) |
| Git | — | `2.51.0.windows.2` | Verified |

## 3. Actual Application Architecture

```mermaid
flowchart LR
    U["Customer / Staff Browser"] -->|"HTTP / HTTPS"| FE["React 19 + Vite SPA (frontend/src)"]
    FE -->|"REST JSON + Bearer JWT (api/client.js)"| BE["FastAPI App (backend/main.py - 188 routes)"]
    BE -->|"Auth & RBAC (PBKDF2 + HS256 JWT)"| SEC["Security Layer (CORS, TrustedHost, RateLimiter)"]
    BE -->|"Notifications"| NOTIF["notifications.py (In-app + Outbox)"]
    BE -->|"Invoices & Receipts"| PDF["pdf_generator.py (Pure-Python Latin-1 PDF)"]
    BE -->|"Test Mode Checkout & Webhooks"| RZP["Razorpay Gateway (razorpay.js + HMAC-SHA256)"]
    BE -->|"Dual DB Adapter"| DBA["db_adapter.py (SQLite active / PG prepared)"]
    DBA -->|"Active Dev/Staging"| SQLITE["SQLite (shopease.db / staging_shopease.db)"]
    DBA -.->|"Prepared, Pending Gates A-E"| PG["PostgreSQL (schema.sql - Not Provisioned)"]
```

- **Frontend:** Custom `AppRouter` (`window.location.pathname`), `AuthContext` (JWT in `localStorage`), `apiRequest()` centralized fetch client, no third-party UI/router/i18n library.
- **Backend:** Monolithic `backend/main.py` with Pydantic request models, `database.py` schema & query helpers, `db_adapter.py` SQLite/PostgreSQL abstraction, `notifications.py` template/outbox engine, `pdf_generator.py` pure-Python Type1 PDF builder.
