# Phase 8.2 — Phase F: Disposable PostgreSQL Test Environment Plan

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Current Machine Check:** Neither `psql`, `pg_isready`, PostgreSQL Server, nor `docker` is installed.  
**Status:** **PLANNING COMPLETE — NO CLOUD SERVICE OR LOCAL DATABASE INSTALLED**

---

## 1. Option Comparison (For a Beginner-Maintained Commercial Project)

| Criteria | Option 1: Install PostgreSQL Locally on Windows | Option 2: Disposable Local Docker Postgres Container | Option 3: Separate Disposable Cloud PostgreSQL Test Project (e.g., Neon Free Branch/Project) *(Recommended)* |
|---|---|---|---|
| **Cost** | $0 | $0 (requires Docker Desktop on Windows) | **$0** (Neon permanent free tier: 1 GB, 100 CU-hrs/mo, no credit card required) |
| **Data Isolation** | Shared local OS service; risk of reusing DB across runs unless scripted cleanly | Very high (each run creates/destroys a fresh container) | **High** (isolated disposable test project/branch, separate from future production PG account/project) |
| **Setup Difficulty (Beginner)** | Moderate (Windows installer, service management, PATH, port `5432`, password setup) | Moderate–Hard on Windows (WSL2 + Docker Desktop RAM/CPU overhead) | **Very Easy** (browser sign-up, 1-click disposable branch/reset, zero local OS/WSL2 install) |
| **Cleanup / Reset** | Manual `DROP DATABASE` / `DROP SCHEMA` | `docker rm -f` (instant) | **1-click branch reset** or `DROP SCHEMA ... CASCADE` in test teardown |
| **Security & Prod Safety** | Never touches `shopease.db`; offline | Never touches `shopease.db`; offline | Completely separate from `shopease.db` and `staging_shopease.db`; SSL (`sslmode=require`) matches real production cloud PG |
| **Connection Limits** | High (default 100 local) | High (100+ configurable) | Pooler supported; ~100 CU-hrs/mo sufficient for CI/test runs |
| **Test Repeatability** | Good | Best | Very good (mirrors real network/SSL/pool behavior of cloud deployment) |
| **Prod Connection Risk** | Zero if no prod PG exists locally | Zero | **Very Low** when strict `SHOPEASE_ENV=test` + non-prod URL guards are enforced |

### Recommendation
- **Recommended Choice:** **Option 3 (Separate Disposable Cloud PostgreSQL Test Project on Neon Free Tier)** if the store owner prefers zero Windows/Docker setup and wants tests to match real cloud TLS/PgBouncer behavior; **Option 1 (Local PostgreSQL Windows Installer)** is the best offline alternative if zero internet dependency during coding is preferred.

---

## 2. Mandatory Test Safety Configuration Design (Not Yet Created)

When a disposable PostgreSQL test environment is approved later:
1. **Separate Environment Variable:** Use `SHOPEASE_TEST_DATABASE_URL` (never `DATABASE_URL` or production credentials) paired with `SHOPEASE_ENV=test`.
2. **Fail-Closed Test Guard:**
   - Refuse to run PostgreSQL test suites unless `SHOPEASE_ENV == "test"`.
   - Refuse to connect if the database name/host contains `"prod"` or matches `DATABASE_URL` (or `shopease.db` / `staging_shopease.db`).
   - Never fall back silently to `shopease.db` or `staging_shopease.db` when `SHOPEASE_TEST_DATABASE_URL` is missing (explicitly skip with clear `NOT TESTED — SHOPEASE_TEST_DATABASE_URL not configured` or fail fast).
3. **Ephemeral Per-Suite Schema Isolation:**
   - Each test suite creates a unique schema `CREATE SCHEMA test_<suite>_<pid>`, sets `search_path` for that test session, runs clean DDL, runs tests, and drops `DROP SCHEMA test_<suite>_<pid> CASCADE` inside `try/finally` (`tearDownClass`).
4. **Backup Before Migration Dry-Runs:**
   - When dry-running SQLite -> PostgreSQL migration against a **copy** of `staging_shopease.db` or `shopease.db`, always clone the `.db` file to `%TEMP%` first and read the clone (`?mode=ro`) — never mutate the source `.db` file.
