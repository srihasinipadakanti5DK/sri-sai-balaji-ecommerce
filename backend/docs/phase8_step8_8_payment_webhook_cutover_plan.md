# Phase 8, Step 8.8 — Razorpay Payment & Webhook Cutover Safety Plan

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Current Mode:** `RAZORPAY_MODE=test` (must remain in test mode until full staging verification succeeds)

---

## 1. Handling Payment & Webhook Edge Cases During Cutover

| Scenario | Cutover Safety Control | Expected Outcome |
|---|---|---|
| **Webhooks arriving during cutover freeze** | Put API/webhook endpoint into maintenance `503 Service Unavailable` during SQLite snapshot -> PG switchover (do **not** return `200`). | Razorpay automatically retries unacknowledged webhooks over exponential backoff (up to 24h); once PostgreSQL opens, delayed webhooks land in PG cleanly. |
| **Duplicate webhook deliveries** | `webhook_events.event_id` `UNIQUE` constraint + `FOR UPDATE` row lock inside webhook transaction. | Replay delivers `already_processed=True` with zero duplicate payment updates, receipts, or loyalty awards. |
| **Delayed webhook arriving after cutover** | Carry forward ALL historical `payments`, `orders`, and `webhook_events` rows into PostgreSQL with original `provider_order_id` & `event_id`. | Post-cutover delayed capture finds matching `payments.provider_order_id` and updates PG safely. |
| **Payment captured before cutover, webhook arrives afterward** | Order + `payments` row created in SQLite prior to snapshot transfer to PG; if already reconciled or pending in PG, idempotency keys (`payment_success:order:{id}`, `idx_pay_rcpt_payment`) prevent duplicate marking/receipts. | Single capture state transition, single receipt issued, single loyalty earn (`earn:order:{id}`). |
| **Refund events (`refund.processed` / `refund.failed`) during cutover** | Terminal state guard (`orders.payment_status == 'refunded'` / `refunds.status == 'succeeded'` cannot be downgraded by out-of-order `refund.failed`) + `idx_pay_rcpt_refund` partial unique index. | Refund state remains consistent; duplicate refund receipt prevented. |
| **Failed payments & Pending COD** | Strictly excluded from `online_collected` (`payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed')` only); COD stays `pending` until admin explicit collection. | Pending/failed transactions never inflate collected revenue or issue false paid receipts. |
| **Pending refunds** | Orders in `refund_pending` / `refund_processing` preserve both `orders.payment_status` and `refunds` rows (`provider_refund_id`) across transfer. | Admin follow-up or gateway webhook finishes refund without orphaned state. |

---

## 2. Pre- and Post-Cutover Payment Reconciliation Procedure

1. **Pre-Cutover (Before Lifting SQLite Read-Only Freeze):**
   - Run `compute_payment_and_revenue_reconciliation()` on snapshot copy of `shopease.db` (`reconciled == True`).
   - Export count & `Decimal` sum of `paid`, `pending` COD, `pending` Razorpay, `failed`, and `refund*` payments + `webhook_events` count.
2. **Post-Cutover (Before Opening Traffic on PostgreSQL):**
   - Reconcile PostgreSQL `payments`, `refunds`, `payment_receipts`, `document_sequences`, and `webhook_events` against pre-cutover snapshot (`0.00` variance).
   - Cross-check Razorpay Dashboard captures from `[freeze_start - 1h, cutover_end]` against PostgreSQL `payments` & `webhook_events` before re-enabling checkouts.
   - Never manually mark orders paid or initiate test/live Razorpay API calls during cutover checks.
