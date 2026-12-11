# Phase 8, Step 8.8 — Production PostgreSQL Security & Multi-Instance Checklist

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Phase Status:** Planning & Offline Review (`No cloud resources, Redis, or DB users created`)

---

## 1. Database Connection & Credential Hygiene

| Control | Current State / Requirement | Status |
|---|---|---|
| Credentials in Environment Only | `backend/.env` stays local-only & `.gitignore`d; production uses platform secret manager (`DATABASE_URL`, `SHOPEASE_SECRET_KEY`, `RAZORPAY_*`) | **Ready in code (`secrets` audit verified)** |
| TLS Requirement | Production PostgreSQL connection string MUST enforce `?sslmode=require` (or `verify-full`) | **Required at provisioning** |
| Least-Privilege Role Separation | Separate **migration role** (owns schema/DDL, used only during deploy/migration) from **runtime app role** (limited to `SELECT, INSERT, UPDATE, DELETE` + sequence `USAGE`, zero `DROP`/`ALTER`) | **Required before production cutover** |
| Network Access Restriction | Restrict PG inbound firewall/allowlist to backend runtime IPs / VPC / SSL+credential auth; never expose PG port `5432` openly | **Required at provisioning** |
| Log Redaction | `db_adapter.redact_db_url()` masks usernames/passwords in config errors; never log `DATABASE_URL` or auth tokens | **Implemented & verified (`test_step8_3`)** |

---

## 2. Pool, Timeout & Multi-Instance Reliability

- **Connection Pool Limits:** `SHOPEASE_PG_POOL_MIN=2`, `SHOPEASE_PG_POOL_MAX=10`, `SHOPEASE_PG_POOL_TIMEOUT=10.0`, `max_idle=300.0`, `max_lifetime=1800.0`. Tune `pool_max * worker_count < pg_max_connections` (or route through PgBouncer/Neon pooler).
- **Query & Transaction Timeouts:** Configure server/session defaults (`statement_timeout = '15s'`, `idle_in_transaction_session_timeout = '30s'`) in PostgreSQL role settings to prevent hung transactions holding row locks (`FOR UPDATE`).
- **Backups & Monitoring:** Enable automated daily encrypted snapshots + PITR retention (`>= 7–30 days`), weekly off-site `pg_dump`, alert rules on `5xx`, pool timeouts, failed logins, and `notification_outbox` `permanently_failed` items.
- **Multi-Instance Rate Limiting Limitation (Important):** Phase 7.9 `SlidingWindowRateLimiter` stores request counters in process-local RAM (`main.py`). If running **>1 backend instance/worker** in production, rate limits do not synchronize across workers unless backed by **Cloudflare WAF Rate Limiting rules and/or Redis** (requires separate approval; no Redis added in Phase 8.8).
