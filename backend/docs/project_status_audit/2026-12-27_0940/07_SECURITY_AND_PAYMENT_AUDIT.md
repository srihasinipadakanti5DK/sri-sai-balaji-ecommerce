# 07 — Security and Payment Audit

## 1. Security Implementation Status (Phase 7.9 Verified)

- **Password Hashing:** `hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000)` (`backend/main.py#L614`).
- **Secret Management:** `resolve_secret_key()` fails closed in `SHOPEASE_ENV=production` if `SHOPEASE_SECRET_KEY` is missing, `<32` chars, or a known placeholder. `backend/.env` is Git-ignored and holds test-mode keys only.
- **CORS & Host Protection:** `resolve_cors_origins()` disallows `*` with credentials and requires non-localhost HTTPS origins in production. `TrustedHostMiddleware` (`resolve_allowed_hosts()`) blocks untrusted `Host` headers.
- **Rate Limiting:** `SlidingWindowRateLimiter` protects `/api/auth/login`, `/api/auth/register`, `/api/users/me/change-password`, and `/api/payments/razorpay/create|verify|fail/{order_id}` (`HTTP 429`).
- **SQL Injection & Input Validation:** Parameterized queries (`db_adapter.py`) and Pydantic schemas; `0` raw string-interpolated user inputs found in audited queries.
- **RBAC:** 6 roles and 52–57 granular permissions enforced across admin routes (`test_step6_16_staff_permissions.py`).

## 2. Security Findings by Severity

| Severity | Finding | Location / Evidence | Recommendation |
|---|---|---|---|
| **High** | Process-local in-memory rate limiter is not shared across multiple workers/instances | `backend/main.py` (`SlidingWindowRateLimiter`) | Use Redis-backed rate limiting or Cloudflare WAF rules in multi-worker production |
| **Medium** | `pip-audit` not installed; Python dependency CVEs not scanned | `backend/.venv` (`pip list`) | Run `pip-audit` before production deployment |
| **Medium** | Stateless 24h JWTs cannot be individually revoked on logout before expiry | `backend/main.py`, `AuthContext.jsx` | Add token blocklist/versioning if immediate revocation is required |
| **Medium** | No image `UploadFile` endpoint/object storage (R2) implemented yet | `AdminProductsPage.jsx` | Implement validated R2/S3 upload with MIME/size checks before launch |
| **Low** | `oxlint` reports `33` React compiler/fast-refresh warnings (`0` errors) | `frontend/src/components/` | Clean up `set-state-in-effect` warnings incrementally |
| **Informational** | `backend/.env` uses `SHOPEASE_ENV=staging` and `RAZORPAY_MODE=test`; no server currently running | `backend/.env`, `Get-NetTCPConnection` | Keep staging/test separate from production secret manager |

## 3. Razorpay & Payment Readiness

- **Test-Mode Config:** `backend/.env` has `RAZORPAY_MODE=test`, `RAZORPAY_KEY_ID` (`rzp_test_...`, len 23), `RAZORPAY_KEY_SECRET` (len 24), `RAZORPAY_WEBHOOK_SECRET` (len 13).
- **Automated Mocked Tests:** **PASS** (`test_step7_3_razorpay_audit`: 5/5 passed; `test_step7_4_razorpay_staging_qa`: 3/3 passed in this audit; `test_payment_integration`: 4/4 historical).
- **`refund.failed` Out-of-Order Guard:** Verified fixed in Phase 7.9 (`test_04_refund_out_of_order_webhooks_and_multiple_refunds` passed).
- **Staging Orders 11 & 12:** Preserved intact in `staging_shopease.db` (`(11, 'SHP-105163BFF9', 65.0, 'pending', 'placed')`, `(12, 'SHP-A3A80501A4', 65.0, 'failed', 'placed')`).
- **Gateway Verification Matrix:**
  - Automated mocked payment/webhook/refund tests: **VERIFIED COMPLETE**
  - Actual Razorpay sandbox checkout: **PENDING** (previous QR checkout encountered an error; Cloudflare tunnel shut down)
  - Actual Razorpay webhook delivery: **PENDING** (requires public HTTPS endpoint)
  - Actual Razorpay refund execution: **NOT STARTED**
  - Production (`rzp_live_`) configuration & KYC: **NOT STARTED**
