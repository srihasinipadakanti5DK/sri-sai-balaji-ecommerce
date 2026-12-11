# Phase 8: Production Deployment, Migration, Backup & Operations Roadmap

**Business:** Sri Sai Balaji Kirana and General Stores (Medak, Telangana – 502110)  
**Internal Project:** ShopEase (`C:\Users\sudha\ShopEase`)  
**Status:** **PLANNING COMPLETE — ZERO DEPLOYMENT OR MIGRATION ACTIONS EXECUTED**

---

## 1. Strict Environment & Secrets Design (`Proposed` — Never Commit Secrets)

Keep `backend/.env` local-only and Git-ignored. Configure production values strictly in your hosting provider's secret manager:

| Variable | Target | Purpose & Rule |
|---|---|---|
| `SHOPEASE_ENV=production` | Backend | Enables fail-closed secret, CORS, and `TrustedHostMiddleware` validation |
| `SHOPEASE_SECRET_KEY` | Backend | 64+ char random string (`secrets.token_urlsafe(48)`); never shared or printed |
| `DATABASE_URL` | Backend | Managed PostgreSQL URL (`sslmode=require`; use pooled URL for runtime, direct URL for migrations) |
| `SHOPEASE_CORS_ORIGINS` | Backend | Exact HTTPS storefront domain(s), e.g. `https://<yourdomain>,https://www.<yourdomain>` |
| `SHOPEASE_ALLOWED_HOSTS` | Backend | Exact API hostname(s), e.g. `api.<yourdomain>` (no `*`, no `localhost`) |
| `RAZORPAY_MODE` | Backend | Keep `test` during deployed HTTPS staging QA; switch to `live` only after all 12 Razorpay checks pass |
| `RAZORPAY_KEY_ID` / `KEY_SECRET` / `WEBHOOK_SECRET` | Backend | Stored only in backend secret manager; never placed in frontend build |
| `VITE_API_BASE_URL` | Frontend Build | Explicit `https://api.<yourdomain>` injected at Cloudflare Pages build time |
| `R2_*` / `SMTP_*` / `SMS_*` / `WHATSAPP_*` | Backend | Configured only when object storage & external notifications are approved |

---

## 2. Git Branching & Safe CI/CD Deployment Pipeline (`Proposed`)

- **Private Repository Setup (`Requires owner GitHub/GitLab account`):** Keep repository **private**; verify `.gitignore` blocks `.env`, `*.db`, `*.db-wal`, `*.db-shm`, backups, and `.venv/`.
- **Branch Strategy:**
  - `main`: Protected production branch (deploys to production **only** via reviewed PRs + manual release approval / Git tag e.g. `v1.0.0`).
  - `staging`: Pre-production branch auto-deploys to staging backend & staging Cloudflare Pages preview (connected to staging Postgres + Razorpay `test` mode).
  - `feature/*`: Local development & CI checks (`oxlint`, `vite build`, Python isolated `unittest` collection, `pip-audit`).
- **Release Gate Checklist:** Every production release runs automated CI tests -> database pre-release snapshot -> schema migration (forward-only, tested on staging first) -> backend deploy -> `/api/health` smoke check -> frontend deploy -> rollback tag preserved.

---

## 3. SQLite-to-PostgreSQL Migration Execution Plan (`Requires technical implementation & approval`)

### Phase A — Schema & Code Preparation (Disposable Test DB Only)
1. Implement PostgreSQL + SQLite dual/unified DB adapter (`psycopg[binary]` + `psycopg_pool`) converting `?` -> `%s`, `AUTOINCREMENT` -> `IDENTITY`, `BEGIN IMMEDIATE` -> `SELECT ... FOR UPDATE`, `INSERT OR IGNORE` -> `ON CONFLICT DO NOTHING`, `COLLATE NOCASE` -> `LOWER()`/functional indexes, and `lastrowid` -> `RETURNING id`.
2. Sync `shopease.db` baseline (`45` tables) with Phase 6.17 tables (`document_sequences`, `payment_receipts` = `47` tables) via safe additive migration after a timestamped backup.
3. Run the entire 21-suite automated test collection against a **disposable PostgreSQL test database** to prove parity before touching real data.

### Phase B — Production Data Cutover (Zero Data Loss, Low Downtime)
1. **Maintenance Freeze:** Enable `allow_new_orders=false` and pause storefront checkouts/POS sync briefly; take a timestamped backup of `backend/shopease.db`.
2. **Schema Create:** Apply clean PostgreSQL schema + constraints + indexes (without data).
3. **Ordered Table Copy (Respecting Foreign Keys):**
   - Tier 1: `roles`, `permissions`, `role_permissions`, `users`, `user_roles`, `store_settings`, `homepage_content`, `delivery_areas`, `categories`
   - Tier 2: `products`, `product_variants`, `addresses`, `discounts`, `loyalty_accounts`
   - Tier 3: `orders`, `order_items`, `order_tracking`, `payments`, `refunds`, `webhook_events`, `invoices`, `invoice_items`, `payment_receipts`, `document_sequences`
   - Tier 4: `in_store_sales`, `in_store_sale_items`, `stock_movements`, `loyalty_transactions`, `notifications`, `notification_preferences`, `notification_templates`, `notification_outbox`, `notification_delivery_logs`, `support_tickets`, `support_messages`, `store_settings_audit`, `rbac_audit_logs`.
4. **Sequence Reset:** Run `setval(pg_get_serial_sequence(table, 'id'), COALESCE(MAX(id), 1))` on all identity columns.
5. **Validation Queries:** Verify exact per-table row counts, `SUM(orders.total)`, `SUM(product_variants.stock)`, zero orphaned FKs, and read/render checks on existing orders & invoices.
6. **Rollback Strategy:** Retain `backend/shopease.db` untouched offline; if validation fails, revert traffic/cutover and re-verify before opening orders.

---

## 4. Backup, Monitoring & Disaster Recovery Plan (`Proposed`)

- **Database Backups:**
  - Automated daily encrypted PostgreSQL snapshots (`>= 7–30` days retention) + Point-in-Time Recovery (PITR) on Render Paid Postgres / Neon Launch+.
  - Secondary encrypted logical `pg_dump` export pushed weekly to off-site Cloudflare R2 bucket.
  - **Verification Rule:** Do not mark backups operational until a quarterly/pre-launch test restore into a disposable database succeeds end-to-end.
- **Recovery Targets (Small-Store Practical Targets):**
  - **RPO (Max Data Loss):** `< 5 minutes` with PITR (or `<= 24 hours` with daily snapshots).
  - **RTO (Max Restore Time):** `< 30 minutes` via provider snapshot restore + rollback deploy tag.
- **Application Monitoring:**
  - External uptime monitor polling `GET /api/health` every 1–5 min (and verifying DB connectivity).
  - Structured JSON logs (no PII/secrets/JWTs) with alerts on `5xx` spikes, webhook signature/processing failures, `notification_outbox` `permanently_failed` items, and negative/mismatch stock checks.

---

## 5. Razorpay Post-Deploy Staging-to-Live Verification Sequence

1. Deploy hardened backend (`SHOPEASE_ENV=staging`, `RAZORPAY_MODE=test`) and frontend on real HTTPS staging URLs (`api-staging.<yourdomain>` / `staging.<yourdomain>`).
2. Register `https://api-staging.<yourdomain>/api/payments/razorpay/webhook` in Razorpay **Test Mode** Dashboard.
3. Run and verify all **12 gateway scenarios**: test credentials, webhook secret, HTTPS checkout, signature verification, `payment.captured` webhook, `payment.failed` webhook, `refund.processed`, `refund.failed`, duplicate/out-of-order events, receipts & invoice states, single stock deduction, and Razorpay Dashboard vs DB reconciliation.
4. **Only after 12/12 pass:** Complete Razorpay Live KYC onboarding, switch production env to `RAZORPAY_MODE=live` + `rzp_live_` keys + production webhook URL, verify one controlled low-value check, and monitor logs.

---

## 6. Step-by-Step Implementation Sequence & Approval Gates

| Step | Action | Category | Status |
|---|---|---|---|
| **8.0** | Restart local staging backend `task-2784` to load Phase 7.9 hardening | `Requires approval` | Pending |
| **8.1** | Decide & approve Multilingual (`te-IN`/`en-IN`, PDF Option A vs B) + `pip-audit` | `Requires approval` | Pending |
| **8.2** | Refactor SQLite SQL -> PostgreSQL adapter & validate on disposable Postgres DB | `Requires technical implementation & approval` | Pending |
| **8.3** | Add Cloudflare R2 image upload API + distributed/WAF rate-limiting config | `Requires technical implementation & approval` | Pending |
| **8.4** | Register `.in`/`.com` domain + set up Cloudflare DNS, Pages, Fly/Render & Postgres | `Requires purchase & owner approval` | Pending |
| **8.5** | Enter confirmed `store_settings`, `delivery_areas`, policies & real grocery inventory | `Requires business information` | Pending |
| **8.6** | Deploy to HTTPS staging & pass all 12 Razorpay Test-Mode checkout/webhook checks | `Requires approval` | Pending |
| **8.7** | Backup, migrate `shopease.db` -> prod Postgres, verify integrity, enable Razorpay Live | `Requires approval` | Pending |

### Rollback Summary
- Application issues: 1-click redeploy of previous tagged Git release on Render/Fly and Cloudflare Pages.
- Database/migration issues: enable `allow_new_orders=false`, restore pre-migration PostgreSQL snapshot (or retain verified offline `shopease.db`), validate `SUM`/row counts, then reopen orders.
