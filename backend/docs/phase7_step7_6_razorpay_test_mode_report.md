# Phase 7 — Step 7.6: Real Razorpay Test-Mode Checkout, Webhook, Refund & Reconciliation Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Status:** **BLOCKED — REAL RAZORPAY TEST-MODE CREDENTIALS & PUBLIC HTTPS STAGING ENDPOINT NOT CONFIGURED**  
*(Do not start Step 7.7 or production deployment until these staging prerequisites are configured and verified.)*

---

## 1. Pre-Execution Credential & Infrastructure Check
- `backend/.env` exists: **False**
- `RAZORPAY_MODE`: unset (defaults to `test` in `backend/main.py`)
- `RAZORPAY_KEY_ID`: **unset**
- `RAZORPAY_KEY_SECRET`: **unset**
- `RAZORPAY_WEBHOOK_SECRET`: **unset**
- Public HTTPS staging endpoint: **not configured** (local staging runs on `http://127.0.0.1:8001` and `http://localhost:5174`).

Because real test-mode credentials cannot be fabricated and secrets must never be pasted into chat or committed to source code, **real Razorpay Checkout popup, real Razorpay test-mode payment verification, real HTTPS webhook delivery, and real Razorpay test-mode refunds could not be executed**.

---

## 2. Production Database Preservation (`backend/shopease.db`)
Read-only check confirmed **100% match** with Step 7.5 baseline:
- **Size:** `471040` bytes
- **Modified timestamp (`mtime`):** `1796818727.5901577`
- **Counts:** `users=5`, `products=6`, `orders=1`, `payments=0`, `stock_movements=0`
- **`PRAGMA integrity_check`:** `[('ok',)]`
- **`PRAGMA foreign_key_check`:** `[]`

---

## 3. How to Unblock Step 7.6 Safely (Without Sharing Secrets in Chat)
1. In your Razorpay Dashboard (**Test Mode**):
   - Generate/retrieve your **Test Key ID** (`rzp_test_...`) and **Test Key Secret**.
   - Create a Test Mode webhook pointing to `https://<your-staging-https-host>/api/payments/razorpay/webhook` subscribed to `payment.captured`, `payment.failed`, `refund.processed`, and `refund.failed`, and note the **Webhook Secret**.
2. Set those values **only in your local/staging backend runtime environment** (never paste them into chat or commit them):
   - `SHOPEASE_ENV=staging`
   - `SHOPEASE_DB_PATH=C:\Users\sudha\ShopEase\backend\staging_shopease.db`
   - `SHOPEASE_CORS_ORIGINS=http://localhost:5174`
   - `RAZORPAY_MODE=test`
   - `RAZORPAY_KEY_ID=<your rzp_test_ key>`
   - `RAZORPAY_KEY_SECRET=<your test secret>`
   - `RAZORPAY_WEBHOOK_SECRET=<your test webhook secret>`
3. Once set in your terminal/staging host, let me know they are configured (without pasting the values) so we can run the real Razorpay test-mode checkout, webhook, refund, and reconciliation verification against `staging_shopease.db`.
