# Phase 8, Step 8.8 — Pre-Launch Production Deployment Dependency Checklist

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)

---

## 1. Database Prerequisites
- [ ] Approve Gates A–C (`psycopg[binary]`, `psycopg-pool`, pin `backend/requirements.txt`)
- [ ] Approve Gate D (Select & provision disposable PG `shopease_disposable_test` first, then managed PG for staging/prod)
- [ ] Approve Gate E (Run `schema.sql`, live Phase 8.6/8.7 adapter + concurrency tests, and synthetic 19-entity live reconciliation)
- [ ] Sync `backend/shopease.db` (`44` tables -> `46` tables) via backed-up migration before production cutover
- [ ] Enable encrypted automated backups + PITR + restore verification test on managed PostgreSQL
- [ ] Configure DB monitoring, statement/idle timeouts, TLS (`sslmode=require`), and least-privilege runtime DB user

## 2. Backend Prerequisites
- [x] `SHOPEASE_SECRET_KEY` fail-closed validation (`>= 32` chars in prod; implemented Phase 7.9)
- [x] Non-wildcard CORS (`SHOPEASE_CORS_ORIGINS`) & `TrustedHostMiddleware` (`SHOPEASE_ALLOWED_HOSTS`)
- [x] SQLite default engine preserved; dual-dialect adapter & deterministic locking (`Phases 8.3–8.4`)
- [ ] Multi-instance shared rate limiting / Cloudflare WAF rules + trusted proxy IP headers
- [ ] Production error/health alerting & `GET /api/health` PostgreSQL connectivity probe check

## 3. Frontend Prerequisites
- [x] HTTPS build guard (`VITE_API_BASE_URL` must use `https://`, no localhost fallback in prod builds)
- [x] `oxlint` 0 errors, clean production bundle, zero secrets in `frontend/src` or `frontend/dist`
- [ ] Deploy static bundle to HTTPS host (e.g., Cloudflare Pages) & run final mobile (`375x812`) + desktop live staging QA

## 4. Payments & Webhooks
- [x] HMAC-SHA256 verification, paise/`INR` validation, `webhook_events` idempotency, `refund.failed` out-of-order guard
- [ ] Complete all 12 Razorpay Test Mode checkout/webhook/refund checks against deployed HTTPS staging backend
- [ ] Razorpay Live KYC approval + switch `RAZORPAY_MODE=live` only after separate owner authorization

## 5. Business Configuration Required From Store Owner (`Confirmed Blank in backend/shopease.db`)
- [ ] Confirmed official store `contact_phone` & `support_email`
- [ ] Confirmed store `operating_hours` & `hours_configured`
- [ ] Confirmed final Medak town & village delivery areas, delivery charges, and free-delivery thresholds
- [ ] Confirmed GST registration (`invoice_gstin`, `invoice_tax_enabled`) decision with accountant
- [ ] Final storefront policies (`delivery_policy`, `pickup_policy`, `cancellation_policy`, `return_policy`, `refund_policy`, `terms_url`, `privacy_policy_url`)
- [ ] Replace placeholder demo catalog/categories with final real Sri Sai Balaji Kirana grocery catalog & stock counts
