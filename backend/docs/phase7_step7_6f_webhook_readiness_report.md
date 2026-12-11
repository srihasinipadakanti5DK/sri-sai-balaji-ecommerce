# Phase 7 — Step 7.6F: Razorpay Test Mode Webhook Configuration & Readiness Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Status:** **READY FOR MANUAL RAZORPAY DASHBOARD CONFIGURATION (User Confirmation: PENDING)**

---

## 1. Staging Environment & Tunnel Checks (Step A)
- **Staging Backend (`task-2784`):** `RUNNING` on `127.0.0.1:8001` (`SHOPEASE_ENV=staging`, `SHOPEASE_DB_PATH=C:\Users\sudha\ShopEase\backend\staging_shopease.db`, `RAZORPAY_MODE=test`).
- **Staging Frontend (`task-2563`):** `RUNNING` locally on `http://localhost:5174` (not exposed through Cloudflare).
- **Cloudflare Quick Tunnel (`task-2824`):** `RUNNING`, destination `http://127.0.0.1:8001`.
- **HTTPS Base URL:** `https://movies-liberty-levels-rated.trycloudflare.com`
- **Webhook URL:** `https://movies-liberty-levels-rated.trycloudflare.com/api/payments/razorpay/webhook`
- **Local Health Check (`GET http://127.0.0.1:8001/api/health`):** **HTTP 200** — `{"status":"success","message":"Sri Sai Balaji Kirana and General Stores backend is running"}`
- **Public HTTPS Health Check (`GET https://movies-liberty-levels-rated.trycloudflare.com/api/health`):** **HTTP 200** — `{"status":"success","message":"Sri Sai Balaji Kirana and General Stores backend is running"}`
- **Credential Presence (No Secrets Printed):** `RAZORPAY_MODE=test` (**PASS**), `RAZORPAY_KEY_ID` present with `rzp_test_` prefix (**PASS**), `RAZORPAY_KEY_SECRET` present (**PASS**), `RAZORPAY_WEBHOOK_SECRET` present (**PASS**).

## 2. Production Database Preservation (`backend/shopease.db`)
- **Status:** **PASS (Unchanged & Healthy)**
- `size=471040` bytes, `mtime=1796818727.5901577`, `45` tables
- `PRAGMA integrity_check`: `[('ok',)]`
- `PRAGMA foreign_key_check`: `[]`
- Row counts: `users=5`, `products=6`, `orders=1`, `invoices=1`, `payments=0`, `stock_movements=0`

## 3. Webhook Implementation Code Audit (`backend/main.py` & `backend/database.py`)
- **Route:** `POST /api/payments/razorpay/webhook` (`backend/main.py:2563`)
- **Secret Loading:** Loads `RAZORPAY_WEBHOOK_SECRET` from environment (`503` if unconfigured).
- **HMAC-SHA256 & Constant-Time Comparison:** Requires `X-Razorpay-Signature` (`400` if missing), computes SHA-256 HMAC over `raw_body`, and compares with `hmac.compare_digest()` (`400` if invalid).
- **Duplicate Event Protection:** Runs inside `conn.execute("BEGIN IMMEDIATE")`, deduplicating `event_id` (`x_razorpay_event_id` or `{event_type}:{payload_hash}`) against `webhook_events(event_id TEXT NOT NULL UNIQUE)` (`backend/database.py:274-281`) and returning `already_processed: true` on repeats.
- **`payment.captured` Validation & Updates:** Requires `order_id` and `id`, skips cancelled or already-paid orders, verifies `amount` in paise equals `int(round(float(ord_row["total"]) * 100))` and `pay_row["amount"] == ord_row["total"]`, verifies `currency == "INR"`, marks payment `paid` (`signature_verified=1`) and order `paid`, issues `online_payment` receipt, awards loyalty points, and enqueues idempotent notifications.
- **`payment.failed` Out-of-Order Safety:** Checks `pay_row["status"] != "paid"` and updates `orders` with `WHERE id=? AND payment_status<>'paid'`, so late `payment.failed` events cannot downgrade a paid order.
- **`refund.processed` & `refund.failed`:** Matches `refunds.provider_refund_id`, updates `refunds.status` (`succeeded`/`failed`) and `orders.payment_status` (`refunded`/`refund_failed`), and on `refund.processed` issues `refund_confirmation` receipt and reverses order loyalty points. *(Note: `refund.failed` does not currently guard against overwriting an already-`succeeded` refund if delivered out of order after `refund.processed`.)*
- **Transaction Safety & Inventory Preservation:** All mutations commit atomically inside `BEGIN IMMEDIATE` with `rollback()` on errors; webhook never modifies `product_variants.stock`.
- **Verified Supported Event Names:**
  - `payment.captured`
  - `payment.failed`
  - `refund.processed`
  - `refund.failed`

## 4. Razorpay Test Mode Dashboard Configuration Instructions (Manual)
1. Open the Razorpay Dashboard and switch the mode toggle to **TEST MODE**.
2. Go to **Account & Settings -> Webhooks -> + Add New Webhook**.
3. Enter Webhook URL: `https://movies-liberty-levels-rated.trycloudflare.com/api/payments/razorpay/webhook`
4. Enter your existing `RAZORPAY_WEBHOOK_SECRET` from local `C:\Users\sudha\ShopEase\backend\.env` *(do not paste secrets in chat)*.
5. Select these 4 events: `payment.captured`, `payment.failed`, `refund.processed`, `refund.failed`.
6. Save and verify the webhook appears in the Test Mode webhooks list.

## 5. User Confirmation Status & Remaining Blockers
- **User Confirmation:** **PENDING** (awaiting user confirmation that the webhook is saved in Razorpay Test Mode dashboard).
- **Remaining Blocker:** Manual dashboard webhook registration must be confirmed before executing **Phase 7.6G** (controlled Razorpay Test Mode checkout, signature verification, `payment.captured`, failed payment, duplicate webhook, invalid signature, inventory, and order status tests on `staging_shopease.db`).
