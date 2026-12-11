# Phase 7 — Step 7.6E: Cloudflare Temporary HTTPS Tunnel Preflight Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Stage:** Phase A & Phase B Complete — **AWAITING EXPLICIT APPROVAL TO START TUNNEL**

---

## 1. Running Tasks & Process Inspection
- **Staging Backend (`task-2784`):** `RUNNING`
  - Bind address & port: `127.0.0.1:8001`
  - `SHOPEASE_ENV`: `staging`
  - `SHOPEASE_DB_PATH`: `C:\Users\sudha\ShopEase\backend\staging_shopease.db`
  - `SHOPEASE_CORS_ORIGINS`: `http://localhost:5174`
  - `RAZORPAY_MODE`: `test`
- **Staging Frontend (`task-2563`):** `RUNNING` on `http://localhost:5174` (will **not** be exposed publicly).
- **Production Backend / Port 8000:** Not running and not targeted.

## 2. Configuration & Database Isolation (No Secrets Printed)
- `backend/.env` exists: **PASS**
- `RAZORPAY_MODE` equals `test`: **PASS**
- `RAZORPAY_KEY_ID` present & `rzp_test_` prefix: **PASS**
- `RAZORPAY_KEY_SECRET` present: **PASS**
- `RAZORPAY_WEBHOOK_SECRET` present: **PASS**
- `SHOPEASE_ENV` equals `staging`: **PASS**
- `SHOPEASE_DB_PATH` resolves to `C:\Users\sudha\ShopEase\backend\staging_shopease.db`: **PASS**
- **Production Database (`backend/shopease.db`):** **PASS (Unchanged & Healthy)** — `size=471040`, `mtime=1796818727.5901577`, `45` tables, `PRAGMA integrity_check=[('ok',)]`, `PRAGMA foreign_key_check=[]`.

## 3. Cloudflare Utility Check
- **Executable:** `C:\Program Files (x86)\cloudflared\cloudflared.exe`
- **Version:** `cloudflared version 2026.12.0 (built 2026-12-03T06:32 UTC)`
- **Running Tunnel Processes:** `0` (`TUNNEL_PROCESSES=0`)

## 4. Webhook Endpoint Security & Event Audit (`backend/main.py`)
- **Route:** `POST /api/payments/razorpay/webhook` (`backend/main.py:2563`)
- **Signature & Secret Validation:** Requires `RAZORPAY_WEBHOOK_SECRET` (`503` if missing), requires `X-Razorpay-Signature` (`400` if missing), and verifies HMAC-SHA256 signature via `hmac.compare_digest` (`400` if invalid).
- **Replay & Payload Protection:** Deduplicates `event_id` in `webhook_events` inside `BEGIN IMMEDIATE`, and validates `payment.captured` paise amount against `orders.total` and `INR` currency.
- **Exact Supported Razorpay Webhook Event Names:**
  1. `payment.captured`
  2. `payment.failed`
  3. `refund.processed`
  4. `refund.failed`

## 5. Health Endpoint Verification
- **Request:** `GET http://127.0.0.1:8001/api/health`
- **Response:** `{"status":"success","message":"Sri Sai Balaji Kirana and General Stores backend is running"}` (**PASS**)

## 6. Proposed Command (Phase B — Awaiting Approval)
```powershell
C:\Program Files (x86)\cloudflared\cloudflared.exe tunnel --url http://127.0.0.1:8001
```
This creates a temporary public `trycloudflare.com` HTTPS URL forwarding traffic **only** to `http://127.0.0.1:8001` (the staging backend). Port `5174` and `backend/shopease.db` will not be exposed.
