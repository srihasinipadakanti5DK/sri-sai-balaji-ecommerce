# Phase 8, Step 8.6 — PostgreSQL Read-Only Preflight & Environment Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Status:** **Phase 8.6 Partially Complete — PostgreSQL Setup and Live Execution Pending User Approval.**

---

## 1. Phase A — Read-Only Environment Audit

| Component | Detected Value | Status |
|---|---|---|
| Python (`backend/.venv`) | `3.14.2` | Active |
| `psycopg` / `psycopg_pool` | `NOT_INSTALLED` | Blocked pending Gates A & B |
| `psql` / `pg_isready` / `postgres` | `None` (not on `PATH`, `C:\Program Files\PostgreSQL` does not exist) | Not installed |
| `docker` / `docker-compose` | `None` (`C:\Program Files\Docker\Docker\resources\bin` does not exist) | Not installed |
| `winget` | Available (`C:\Users\sudha\AppData\Local\Microsoft\WindowsApps\winget.EXE`) | Can assist approved local install |
| `backend/postgresql/schema.sql` | Prepared (47 tables, 41 explicit indexes) | Validated offline |
| `backend/postgresql/seed_reference_data.sql` | Prepared (reference data only) | Validated offline |
| `backend/postgresql/init_postgres_schema.py` | Verified explicit safety & dry-run guards | Validated offline |
| `backend/tests/postgres_test_config.py` | Verified disposable-only guard & password masking | Validated offline |

---

## 2. Preflight Refusal Verification Results

Executed read-only against `postgres_test_config` and `init_postgres_schema`:
- Refused `sqlite:///shopease.db` (`RuntimeError`)
- Refused `postgresql://u:p@localhost:5432/shopease_prod` (`RuntimeError`)
- Refused unexpected DB name `unexpected_db` (`RuntimeError`)
- Refused empty URL / implicit `.env` fallback (`RuntimeError`)
- Refused invalid URL scheme `http://...` (`RuntimeError`)
- Rejected destructive / SQLite-only statements (`DROP TABLE`, `TRUNCATE`, `PRAGMA`)
- Rejected missing `schema_migrations` version `8.5.001` (`RuntimeError`)
- `test_step8_5_postgres_connection` + `test_step8_5_postgres_schema`: `Ran 14 tests in 0.232s — OK (skipped=3)` (`11` offline safety/static checks passed, `3` live PostgreSQL tests explicitly skipped pending approvals).

---

## 3. Protected Databases & Environment Baselines

- `backend/shopease.db`: `size=471040`, `mtime=1796818727.5901577`, `sha256_16=e7cb35858c310574` (untouched).
- `backend/staging_shopease.db`: `size=524288`, `mtime=1796881494.9666634`, `sha256_16=0d67956dc311bf8e` (untouched).
- `backend/.env` (`sha256_16=4a45343ffe942a6d`), `backend/.env.example` (`200d534e3ba63750`), `backend/requirements.txt` (`d5ec2942f85ab100`) untouched.
- Background staging tasks `task-2784` (`127.0.0.1:8001`) and `task-2563` (`localhost:5174`) running untouched; Cloudflare tunnel stopped.

---

## 4. Next Steps Pending User Selection & Approvals

Awaiting separate explicit user approval for:
1. Disposable PostgreSQL provider selection (**Option 1: Local PostgreSQL**, **Option 2: Docker PostgreSQL**, or **Option 3: Neon disposable cloud database**).
2. **Gate A:** Install `psycopg[binary]` into `backend/.venv`.
3. **Gate B:** Install `psycopg-pool` into `backend/.venv`.
4. **Gate C:** Pin installed versions in `backend/requirements.txt`.
5. **Gate D:** Provision/connect the approved disposable PostgreSQL server/container (`shopease_disposable_test`).
6. **Gate E:** Execute `schema.sql`, `seed_reference_data.sql`, and live Phase G/H synthetic tests against that disposable database only.
