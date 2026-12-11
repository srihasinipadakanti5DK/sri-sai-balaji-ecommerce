# Sri Sai Balaji Kirana and General Stores — Invoices, Payment Receipts & POS Receipts API

## 1. Data Model (`backend/database.py`)
- **`invoices`**: Stores `order_id` (unique), `invoice_number` (unique), `issued_at`, `document_type` (`retail_invoice` / `gst_tax_invoice`), immutable business snapshots (`business_name_snapshot`, `business_address_snapshot`, `business_contact_snapshot`, `gstin_snapshot`, `state_snapshot`, `state_code_snapshot`, `footer_snapshot`, `terms_snapshot`), immutable customer snapshots (`customer_name_snapshot`, `customer_address_snapshot`, `customer_phone_snapshot`), and immutable financial snapshots (`subtotal_snapshot`, `discount_snapshot`, `delivery_charge_snapshot`, `tax_amount_snapshot`, `grand_total_snapshot`, `payment_status_snapshot`, `fulfillment_type_snapshot`, `is_gst_invoice`).
- **`payment_receipts`**: Stores `receipt_number` (unique), `receipt_type` (`online_payment`, `cod_collection`, `pos_payment`, `refund_confirmation`), `order_id`, `in_store_sale_id`, `payment_id`, `refund_id`, `user_id`, `amount`, `currency`, `payment_method`, `provider_reference`, `status`, `issued_at`. Protected by unique partial indexes so duplicate receipts cannot be issued.
- **`pos_receipts`**: Stores immutable counter receipt snapshots for `in_store_sales` (`ON DELETE RESTRICT`).
- **`document_sequences`**: Stores `(doc_key, financial_year, last_seq)` for sequential, `BEGIN IMMEDIATE`-safe numbering across Indian financial years (`YYYY-YY` or `YYYY`).

## 2. Tax & Numbering Rules
- **Non-GST by default:** `invoice_gstin` is empty and `invoice_tax_enabled` is `false` by default. Invoices are labeled `Customer Retail Invoice` unless both `invoice_tax_enabled=true` and a valid 15-character `invoice_gstin` are configured.
- **Payment & Refund Receipt Rules:**
  - Razorpay `online_payment` receipts are issued only on verified signature (`/verify/{order_id}`) or validated `payment.captured` webhook.
  - COD `cod_collection` receipts are issued only when admin marks COD `collected` (`/api/admin/payments/cod/{order_id}`).
  - `refund_confirmation` receipts are issued only when refund status is confirmed `succeeded` (never for `pending`/`processing`/`failed`).
  - `pos_payment` receipts are issued on completed POS sales.

## 3. Endpoints & Permissions
### Customer Endpoints (`get_current_user`, strictly scoped to `user["id"]`)
- `GET /api/invoices` — List own invoices
- `GET /api/invoices/{invoice_id}` — View own invoice detail
- `GET /api/invoices/{invoice_id}/pdf` — Download own invoice A4 PDF
- `GET /api/orders/{order_id}/invoice` — View own order invoice
- `GET /api/orders/{order_id}/invoice/pdf` — Download own order invoice A4 PDF
- `GET /api/receipts` — List own payment/refund receipts
- `GET /api/receipts/{receipt_id}` — View own receipt detail
- `GET /api/receipts/{receipt_id}/pdf` — Download own receipt A4 PDF

### Admin Endpoints (Granular RBAC)
- `GET /api/admin/invoices` (`invoices.view` | `orders.view` | `payments.view`) — Search & filter (`search`, `document_type`, `date_from`, `date_to`)
- `GET /api/admin/invoices/{invoice_id}` (`invoices.view` | `orders.view_details` | `payments.view`)
- `GET /api/admin/invoices/{invoice_id}/pdf` (`invoices.download` | `orders.view_details` | `payments.view`)
- `GET /api/admin/orders/{order_id}/invoice` (`orders.view_details` | `payments.view`)
- `GET /api/admin/orders/{order_id}/invoice/pdf` (`invoices.download` | `orders.view_details` | `payments.view`)
- `GET /api/admin/invoices/config` (`invoices.view` | `invoices.manage_config` | `settings.view`)
- `PUT /api/admin/invoices/config` (`invoices.manage_config`)
- `GET /api/admin/payment-receipts` (`receipts.view` | `payments.view`)
- `GET /api/admin/payment-receipts/{receipt_id}/pdf` (`receipts.download` | `payments.view`)
- `GET /api/admin/receipts` (`pos.view_history`)
- `GET /api/admin/inventory/in-store-sales/{sale_id}/receipt` (`pos.view_history`)
- `GET /api/admin/inventory/in-store-sales/{sale_id}/receipt/pdf` (`pos.view_history` | `receipts.download`)
