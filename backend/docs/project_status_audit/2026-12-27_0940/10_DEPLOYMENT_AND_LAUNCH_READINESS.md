# 10 — Deployment and Launch Readiness (Phases 11 & 12)

## 1. Phase 11 — Production Deployment Readiness (`NOT STARTED`)

- **Step 11.1 (PostgreSQL Migration):** Offline DDL (`47` tables) and migration/reconciliation scripts exist, **but Phase 8 live PostgreSQL verification is incomplete** and `backend/shopease.db` (`44` tables) must be synced with Phase 6.17 tables (`document_sequences`, `payment_receipts`) before cutover.
- **Step 11.2 (Backend Hosting):** `backend/main.py` has fail-closed production guards (`SHOPEASE_ENV=production`, `SHOPEASE_SECRET_KEY`, `TrustedHostMiddleware`, `SHOPEASE_CORS_ORIGINS`), **but no cloud host (Render/Fly) is provisioned**, `requirements.txt` lacks PostgreSQL drivers, and multi-worker rate limiting requires Redis/WAF.
- **Step 11.3 (Frontend Hosting):** `frontend/vite.config.js` and `client.js` enforce HTTPS `VITE_API_BASE_URL` in production builds, **but no Cloudflare Pages project is provisioned** and product images lack object storage (e.g., Cloudflare R2).
- **Step 11.4 (Domain & SSL):** No `.in`/`.com` domain registered, no DNS configured, and no production Razorpay webhook URL registered.
- **Step 11.5 (Monitoring & Backups):** `/api/health` exists; external uptime monitoring, error alerting, and automated PostgreSQL PITR/backups are not provisioned.

## 2. Phase 12 — Commercial Launch Readiness (`NOT STARTED`)

- **Steps 12.1–12.5 (Admin/Customer Acceptance, Soft Launch, Public Launch, Post-Launch):** Local staging workflows were previously QA-tested, **but commercial launch is BLOCKED** by:
  1. Completion of Phase 8 (PostgreSQL live verification) & Phase 9 (Telugu multilingual support).
  2. Real Razorpay Test-Mode checkout/webhook/refund verification on HTTPS + Razorpay Live KYC approval.
  3. Owner business decisions & data entry: serviceable village `delivery_areas`, delivery charges & free-delivery thresholds, delivery timing policy, return/refund policies, real grocery catalog/pricing/stock, GST/tax settings, and loyalty rates (currently disabled by default).
