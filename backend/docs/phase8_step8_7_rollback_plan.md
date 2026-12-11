# Phase 8, Step 8.7 — Migration Rollback & Split-Brain Prevention Plan

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)

---

## 1. Why Switching `DATABASE_URL` Alone Is NOT a Safe Rollback Plan

If traffic has already opened against PostgreSQL and **even one customer checkout, POS sale, Razorpay payment verification, webhook capture, refund, or invoice sequence** wrote to PostgreSQL:
- Simply reverting `DATABASE_URL` back to `backend/shopease.db` would **silently orphan every post-cutover order, payment, stock deduction, and sequential invoice number** written to PostgreSQL.
- Worse: SQLite would still think that stock is unsold and the next invoice/receipt number from `document_sequences` was never used, creating **split-brain duplicate invoice numbers, overselling, and unrecorded paid customer orders**.

---

## 2. Explicit Triggers Requiring Rollback

Trigger an immediate controlled rollback if ANY of the following occurs:
1. Pre-open reconciliation (`reconcile_snapshots`) fails on any table count, financial `Decimal` sum, stock sum, or status distribution.
2. Post-cutover `5xx` database errors, pool exhaustion, foreign-key errors, `Decimal`/type runtime crashes, or broken invoice/receipt PDF generation affect live requests.
3. Razorpay signature/webhook verification fails due to database lock or sequence conflict.
4. Unresolved performance stalls exceed pool timeout under normal store usage.

---

## 3. Safe Rollback Procedure (Zero Lost Orders / Payments)

### Case A — Failure Detected BEFORE Opening Public Traffic (`0` Post-Cutover Writes)
1. Keep `allow_new_orders = false` / maintenance mode active.
2. Leave the failed PostgreSQL snapshot intact (or snapshot logs) for root-cause inspection.
3. Verify `backend/shopease.db` checksum still equals pre-migration `SHA-256`.
4. Point application configuration back to SQLite and run read-only smoke verification before lifting maintenance mode.

### Case B — Failure Detected AFTER Live Writes Occurred on PostgreSQL
1. **Stop Writes Immediately:** Enable maintenance freeze (`allow_new_orders = false`, return `503` on non-idempotent checkout/POS/payment write routes; Razorpay webhooks returning `503` stay safely queued for retry rather than getting lost or acked into the wrong DB).
2. **Preserve PostgreSQL State:** Do **not** drop or truncate the PostgreSQL database. Take an immediate logical snapshot (`pg_dump`) of PostgreSQL for audit preservation.
3. **Export Post-Cutover Delta Records (Anti-Duplicate Reconciliation):**
   - Identify every row created or modified in PostgreSQL after `cutover_timestamp`: new `users`, `orders`, `order_items`, `order_tracking`, `payments`, `refunds`, `webhook_events`, `invoices`, `payment_receipts`, `document_sequences`, `in_store_sales`, `stock_movements`, `loyalty_ledger`, `notifications`.
   - Re-apply those post-cutover transactions chronologically into a tested copy of `shopease.db` (recomputing `product_variants.stock` and advancing `document_sequences.last_seq` to `MAX` so numbers never repeat).
4. **Reconcile Razorpay Webhooks & Payments Window:**
   - Compare Razorpay Dashboard payment/refund captures during `[cutover_start, maintenance_freeze]` against `payments`, `refunds`, and `webhook_events` so no captured customer payment goes unmarked or double-processed.
5. **Validate & Resume Service:** Run integrity (`integrity_check`, `foreign_key_check`), inventory balance, and order/payment totals checks on the reconciled SQLite database before switching traffic back and re-enabling orders (`allow_new_orders = true`).
