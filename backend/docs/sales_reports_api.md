# Sri Sai Balaji Kirana and General Stores — Sales & Revenue Reports API

**Store:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Authorization:** All endpoints in this document require administrator authentication (`require_admin`). Unauthenticated requests return `401`; non-admin authenticated users return `403`.

---

## 1. Timezone & Date Filtering (`Asia/Kolkata`)
- SQLite `CURRENT_TIMESTAMP` stores UTC timestamps (`YYYY-MM-DD HH:MM:SS`).
- All report queries convert UTC timestamps to `Asia/Kolkata` (`IST`, `UTC+05:30`) using:
  `date(datetime(<col>, '+5 hours', '+30 minutes'))`
- Query parameters `start_date` and `end_date` accept `YYYY-MM-DD` (inclusive). Invalid dates or `start_date > end_date` return `422`.

---

## 2. Financial Definitions & Formulas (No Double-Counting)
1. **Valid Online Sales Value (`online_sales_value`):**  
   `SUM(orders.total)` where `order_status <> 'cancelled'`.  
   `orders.total` already includes `delivery_charge`, so `online_delivery_charges` (`SUM(orders.delivery_charge)` where `order_status <> 'cancelled'`) is reported separately and never added twice.
2. **Physical Counter Sales Value (`physical_sales_value`):**  
   `SUM(in_store_sales.total_amount)` across `CASH`, `UPI`, and `CARD` counter sales.
3. **Combined Sales Value (`total_combined_sales_value`):**  
   `online_sales_value + physical_sales_value` (cancelled orders excluded).
4. **Actual Amount Collected (`actual_amount_collected`):**  
   - **Online (`online_collected`):** `SUM(orders.total)` where `payment_status IN ('paid', 'refund_pending', 'refund_processing', 'refunded', 'refund_failed')`. Pending COD, pending Razorpay, and failed payments are **excluded**.
   - **Physical (`physical_collected`):** `physical_sales_value` (collected at counter).
   - **Combined:** `online_collected + physical_collected`.
5. **Pending COD (`pending_cod_amount`):**  
   `SUM(orders.total)` where `order_status <> 'cancelled' AND payment_method = 'COD' AND payment_status = 'pending'`.
6. **Refunds:**  
   - `successful_refunds`: `SUM(refunds.amount)` where `refunds.status = 'succeeded'`.
   - `pending_refunds`: `SUM(refunds.amount)` where `status IN ('refund_pending', 'processing')` plus `orders.total` for `payment_status = 'refund_pending'` orders without a `refunds` row yet.
   - `failed_refunds`: `SUM(refunds.amount)` where `refunds.status = 'failed'`.
   - Inventory `return` stock movements do **not** create financial refunds.
7. **Net Collected Revenue (`net_collected_revenue`):**  
   `actual_amount_collected - successful_refunds`.
8. **Average Order / Sale Value (`average_order_value`):**  
   `total_combined_sales_value / (valid_online_orders + total_physical_sales)` (or `0.0` when `0`).

---

## 3. Endpoints

- `GET /api/admin/reports/summary`  
  Query: `start_date`, `end_date`, `source` (`all|online|physical`), `payment_method` (`COD|RAZORPAY|CASH|UPI|CARD`).  
  Returns `summary` for the requested filters plus `periods.today`, `periods.this_week`, and `periods.this_month` (in IST).
- `GET /api/admin/reports/sales-trend`  
  Query: `start_date`, `end_date`, `source`, `payment_method`.  
  Returns daily aggregated rows (`date`, `online_orders`, `online_sales`, `physical_sales_count`, `physical_sales`, `combined_sales`, `collected_amount`).
- `GET /api/admin/reports/online-sales`  
  Query: `start_date`, `end_date`, `search`, `order_status`, `payment_status`, `payment_method`, `fulfillment_type`, `limit` (`1..200`), `offset`.  
  Returns paginated historical online orders with `amount_collected` and `refunded_amount`.
- `GET /api/admin/inventory/in-store-sales`  
  Query: `start_date`, `end_date`, `search`, `payment_method` (`CASH|UPI|CARD`), `limit`, `offset`.  
  Returns paginated physical counter sales from `in_store_sales` with item/unit counts.
- `GET /api/admin/inventory/in-store-sales/{sale_id}`  
  Returns stored historical `sale` and `items` from `in_store_sales` and `in_store_sale_items`.
- `GET /api/admin/reports/product-sales`  
  Query: `start_date`, `end_date`, `search`, `category`, `sort` (`qty_desc|value_desc`).  
  Aggregates `order_items` (non-cancelled orders) and `in_store_sale_items` separately per variant, using historical `line_total` snapshots and joining `product_variants.stock` strictly as `current_stock`.
- `GET /api/admin/reports/payment-breakdown`  
  Query: `start_date`, `end_date`.  
  Returns `collected_amount`, `pending_amount`, `failed_amount`, and `refunded_amount` grouped by channel and payment method.
