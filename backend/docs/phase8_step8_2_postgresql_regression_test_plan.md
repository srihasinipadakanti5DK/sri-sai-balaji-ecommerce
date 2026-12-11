# Phase 8.2 — Phases G & H: PostgreSQL Regression Test Strategy & Security/Dependency Audit Plan

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Status:** **PLANNING COMPLETE — ZERO NEW PACKAGES INSTALLED; NO POSTGRES TESTS RUN YET**

---

## 1. Phase G — PostgreSQL Regression Test Strategy

> **Honesty Rule:** No PostgreSQL test has been executed yet because neither `psycopg` nor a PostgreSQL instance is installed. SQLite regression (`21/21` suites, `79/79` tests) remains the latest verified suite.

### A. Adapter Unit & Contract Tests (Engine: Disposable PostgreSQL & Isolated SQLite)
| Test Case | Engine(s) | Concurrency | Expected Behavior & Cleanup |
|---|---|---|---|
| Connection create & pool release | PG + SQLite | No | Returns healthy connection; `close()` returns connection to pool without leaks |
| Parameter scanner (`?` -> `%s`) | PG + SQLite | No | Ignores `'?'` inside quoted SQL literals/comments; converts real placeholders safely |
| `DictRow` & named aggregates | PG + SQLite | No | `row["col"]` behaves identically; zero `KeyError`/tuple mismatch |
| Generated ID (`RETURNING id`) | PG + SQLite | No | `insert_returning_id()` returns exact integer ID for every table |
| Commit, Rollback & Savepoint | PG + SQLite | No | Failed SQL inside `SAVEPOINT` rolls back cleanly to savepoint without aborting outer PG tx |
| Integrity error mapping | PG + SQLite | No | `UniqueViolation`, `ForeignKeyViolation`, `CheckViolation` map cleanly to `409`/`400` without leaking SQL/URLs |
| Connection/Pool failure handling | PG (mocked failure) | No | Returns `HTTP 503` without crashing app or logging DB password |

### B. Business Workflow & Concurrency Tests (Engine: Disposable PostgreSQL)
| Workflow Suite | Fixtures | Concurrency Tested? | Expected Behavior & Cleanup |
|---|---|---|---|
| Registration, Login & Case-Insensitive Email | Isolated users in ephemeral PG schema | Yes (2 simultaneous identical emails) | First succeeds `201`, second gets `409`; login is case-insensitive (`LOWER(email)`) |
| Product & Variant CRUD | Synthetic category/product/variants | No | SKU uniqueness (`409`), MRP >= price (`422`), numeric decimal precision exact |
| Cart & Checkout Serviceability | `502110` Medak & `560001` unserviceable | No | `560001` rejected `409`; `502110` & `store_pickup` succeed `201` |
| **Concurrent Last-Unit Checkout** | Variant with `stock = 1`, 2 customer threads | **YES (2+ parallel threads via Barrier)** | Exactly **1** succeeds (`201`), **1** fails (`409 Insufficient stock`), final stock = `0`, `stock_movements` has 1 row |
| **Concurrent POS vs Online Sale** | Variant with `stock = 1`, 1 POS + 1 online checkout | **YES (2 parallel threads)** | Shared inventory prevents overselling (`stock = 0`); `sale_reference UNIQUE` blocks duplicate POS |
| Order Cancel & Stock Restoration | Concurrent cancel clicks on same order | **YES (2 parallel cancel calls)** | Stock restored **once**, repeat returns `409` |
| Inventory Returns & Limits | Source sale/order qty = 2; concurrent returns | **YES** | Partial unique index `idx_stock_movements_return_ref` + `FOR UPDATE` prevent over-return & duplicate `return_reference` |
| Razorpay Verify + Webhook Race | Concurrent `/verify` + `payment.captured` | **YES (2 parallel calls)** | Order marked `paid` once, `payment_receipts` has **1** receipt, loyalty awarded **once** |
| Out-of-Order & Duplicate Refunds | `refund.processed` -> `refund.failed`; dupes; multi-refund | No | `succeeded` refund and `refunded` order never downgraded; `webhook_events` idempotent |
| **Discount Usage Limits** | Coupon `max_uses = 1`, 2 parallel checkouts | **YES (2 parallel threads)** | Exactly **1** checkout applies discount; second is rejected cleanly |
| **Loyalty Earn & Reversal** | Paid order -> cancel/refund | No | `loyalty_ledger.reference_key UNIQUE` prevents double earn or double reversal |
| **Concurrent Invoice & Receipt Numbering** | 5 parallel checkouts / POS sales | **YES (5 parallel threads)** | `document_sequences` generates 5 distinct gap-free sequential `INV-...` / `PAY-...` numbers |
| **Concurrent Outbox Workers** | 3 pending outbox entries, 2 parallel workers | **YES (`SKIP LOCKED`)** | Each notification claimed and sent **at most once**; `next_attempt_at` exponential backoff sets UTC timestamp cleanly |
| RBAC Permissions & Last Owner Guard | 2 admins deactivating 2 last owners | **YES** | Last active `owner` cannot be deactivated |
| Reports & Revenue Totals (`IST`) | Orders across UTC midnight (`18:30Z` = next day `IST`) | No | `(created_at AT TIME ZONE 'Asia/Kolkata')::date` buckets orders accurately in IST; `Decimal`/`NUMERIC` totals match SQLite |

### C. SQLite Regression Preservation
- All `21` existing SQLite test suites (`tests/test_*.py`, `79/79` tests) continue running in isolated temporary SQLite databases (`SHOPEASE_ENV=test`, `SHOPEASE_DB_PATH=<temp>`), and must pass `100%` alongside every adapter refactor.

---

## 2. Phase H — Dependency & Security Audit Plan

### A. Pending `pip-audit` Backend Dependency Audit
- **Current Status:** `pip-audit` is **not installed** in `backend/.venv`.
- **Exact Install & Audit Commands (Requires Explicit Approval First):**
  ```powershell
  C:\Users\sudha\ShopEase\backend\.venv\Scripts\python.exe -m pip install pip-audit
  C:\Users\sudha\ShopEase\backend\.venv\Scripts\python.exe -m pip_audit -r C:\Users\sudha\ShopEase\backend\requirements.txt
  C:\Users\sudha\ShopEase\backend\.venv\Scripts\python.exe -m pip_audit
  ```

### B. Psycopg 3 Dependency Evaluation (`Requires Approval Before Installing`)
- **`psycopg[binary]` (`>=3.2`):** Recommended for both Windows local testing and Render/Fly Linux containers — includes prebuilt `libpq` wheels so no C compiler or `pg_config` is needed on Windows! *(Pin exact tested version in `requirements.txt` after approval.)*
- **`psycopg_pool` (`>=3.2`):** Recommended alongside `psycopg[binary]` for production connection pooling (`min_size=2`, `max_size=10`), avoiding per-request TCP/TLS handshake overhead and staying safely below Neon/Render base `max_connections` (~100).

### C. Production Database & Infrastructure Security Controls
- **TLS & Credentials:** Require `sslmode=require` in `DATABASE_URL`; store only in cloud secret manager; never log `DATABASE_URL` or passwords.
- **Least-Privilege DB Roles:** Runtime app user granted `SELECT, INSERT, UPDATE, DELETE` on application tables + `USAGE, SELECT` on sequences — no `SUPERUSER` or `DROP TABLE` privileges in runtime requests; separate admin/migration role for DDL cutover.
- **Multi-Instance Rate Limiting & Proxy Headers:** Remember `task-2784` still runs pre-Phase-7.9 code; once Phase 7.9 is restarted/deployed, single-instance Uvicorn should run with `--no-proxy-headers` (or strict `--forwarded-allow-ips=<proxy-ip>`), and multi-worker deployments must use Cloudflare WAF Rate Limiting rules or Redis-backed limiting.
- **Backups & Monitoring:** Encrypted automated daily snapshots + PITR, periodic test restores, and `/api/health` readiness check executing `SELECT 1` against PostgreSQL.
