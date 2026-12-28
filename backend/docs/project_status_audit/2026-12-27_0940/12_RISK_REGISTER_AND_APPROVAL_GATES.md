# 12 — Risk Register and Approval Gates

| Risk ID | Description | Severity | Affected Module | Evidence | Mitigation | Approval Required | Blocking? |
|---|---|---|---|---|---|---|---|
| **R-01** | Live PostgreSQL compatibility & 19-entity migration unverified (`5` tests skipped) | **Critical** | Database / Phase 8 | `psycopg` & PG server absent; `5` skipped tests | Approve Gates A–E & run against `shopease_disposable_test` | Yes (Gates A–E) | **Blocking** |
| **R-02** | Actual Razorpay sandbox checkout, webhook delivery & refund unverified end-to-end | **High** | Payments / Phase 7 | Mocked tests pass; Orders 11 & 12 `pending`/`failed`; tunnel closed | Complete 12-point Razorpay Test-Mode QA on HTTPS staging | Yes (Post-deploy QA) | **Blocking** |
| **R-03** | `backend/pdf_generator.py` (`latin-1` Type1) cannot render Telugu Unicode | **High** | Invoices / Phase 9 | `pdf_generator.py#L14` | Choose Option A (TTF+shaping dep) or Option B (HTML print Telugu + EN PDF) | Yes (Owner choice) | **Blocking (Phase 9)** |
| **R-04** | `backend/shopease.db` (`44` tables) missing Phase 6.17 `payment_receipts` & `document_sequences` | **Medium** | Database | Read-only SQLite inspection | Backed-up additive migration before Phase 11 cutover | Yes | **Blocking (Phase 11)** |
| **R-05** | In-memory rate limiter is single-process only; `pip-audit` not run | **Medium** | Security / Hosting | `main.py` (`SlidingWindowRateLimiter`); `pip list` | Add Redis/Cloudflare WAF rate limiting & run `pip-audit` | Yes | **Blocking (Phase 11)** |
| **R-06** | Local staging servers (`5174`, `8001`) stopped; no live browser check possible in audit | **Low** | Staging Env | `Get-NetTCPConnection` returned empty | Separately approved staging restart if local QA needed | Yes (if needed) | Non-blocking |
| **R-07** | Owner business policies, delivery areas, pricing & real inventory not finalized | **High** | Store Ops / Phase 12 | `delivery_areas=1`, `loyalty_settings=(0,0)` | Collect & enter confirmed store data before launch | Yes (Owner input) | **Blocking (Phase 12)** |
