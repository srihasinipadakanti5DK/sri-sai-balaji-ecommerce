# Phase 8, Step 8.8 — Disaster Recovery & Split-Brain Rollback Plan (`NOT EXECUTED`)

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)

---

## 1. Rollback Authority & Triggers

- **Who Can Authorize Rollback:** Technical Operator + Store Owner jointly (emergency freeze can be triggered immediately by either if data corruption, silent duplicate billing, or checkout failure is observed).
- **Mandatory Rollback Triggers:**
  1. Any `reconcile_snapshots()`, `compute_variant_inventory_reconciliation()`, or `compute_payment_and_revenue_reconciliation()` mismatch at cutover.
  2. Post-cutover `5xx` errors, DB constraint failures, pool timeouts, or broken invoice/receipt PDF generation.
  3. Unreconciled payment state or duplicate document numbers (`invoices`, `payment_receipts`, `pos_receipts`).

---

## 2. Why Reverting the Database Connection String Alone Is UNSAFE

If **any** customer checkout, POS sale, cancellation, payment capture, refund, or invoice sequence wrote to PostgreSQL after cutover, switching `DATABASE_URL` / `SHOPEASE_DB_ENGINE` back to SQLite without delta reconciliation will:
- Lose customer orders and POS sales recorded during the PostgreSQL window.
- Desync `product_variants.stock` (risking overselling already-purchased items).
- Reuse `document_sequences` numbers already issued on PostgreSQL (**duplicate invoice/receipt numbers**).
- Cause duplicate payment receipt or loyalty award divergence.

---

## 3. 10-Step Safe Rollback & Post-Cutover Reconciliation Procedure

1. **Freeze Writes Immediately:** Enable maintenance `503` (`allow_new_orders=false`, halt POS billing & webhooks).
2. **Preserve Failed PG Evidence:** Never drop/wipe the PostgreSQL database; capture `pg_dump` snapshot + logs immediately.
3. **Check Delta Transactions:** Compare PostgreSQL `MAX(id)` / `created_at >= cutover_timestamp` across `orders`, `payments`, `refunds`, `webhook_events`, `in_store_sales`, `stock_movements`, `invoices`, `payment_receipts`, `document_sequences`, `loyalty_ledger`, `users`.
4. **If `0` PG Writes Occurred:** Verify pre-cutover `shopease.db` `SHA-256`, restore application config to SQLite, run read-only health & catalog checks, then lift maintenance mode.
5. **If `> 0` PG Writes Occurred (Delta Re-Apply):** Working on a verified copy of `shopease.db`, export all post-cutover PostgreSQL rows chronologically and apply them inside a SQLite transaction, explicitly checking `sale_reference`, `order_number`, `event_id`, `invoice_number`, and `receipt_number` uniqueness.
6. **Prevent Duplicate Payments & Receipts:** Reconcile every Razorpay capture/refund webhook timestamp against `webhook_events` and `payment_receipts` (`receipt_type + payment_id/refund_id/order_id`) so zero duplicate receipts or double loyalty awards exist.
7. **Prevent Duplicate Order Numbers & Document Sequences:** Set `document_sequences.last_seq = MAX(sqlite.last_seq, pg.last_seq)` for every `doc_key` / `financial_year`.
8. **Reconcile Inventory Stock:** Recompute variant closing stock (`compute_variant_inventory_reconciliation()`) from combined `stock_movements` history (`opening + additions - deductions == closing`).
9. **Verify Restored System:** Run `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, `compute_payment_and_revenue_reconciliation()`, and `/api/health` read-only checks.
10. **Resume & Communicate:** Re-open storefront orders (`allow_new_orders=true`), process any queued Razorpay webhooks (`503` retries), confirm counter POS billing readiness with store staff, and log incident post-mortem.
