# Sri Sai Balaji Kirana and General Stores — Store Settings & Business Configuration API

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Module:** Phase 6, Step 6.14

---

## 1. Overview & Public/Private Distinction

- **`store_settings` table:** Key-value store with `setting_type` (`string`, `boolean`, `number`, `json`), `is_public` (`1` or `0`), `updated_by`, and `updated_at`.
- **`store_settings_audit` table:** Records every changed `setting_key`, `old_value`, `new_value`, `changed_by`, and `changed_at`.
- **Secrets:** Razorpay secret keys (`RAZORPAY_KEY_SECRET`), webhook secrets, JWT secrets, and messaging provider credentials are **never** stored in `store_settings` or returned by any API endpoint.

---

## 2. Public Endpoints (Unauthenticated)

- `GET /api/store/settings/public` — Returns safe public settings (`is_public = 1`) plus `razorpay_configured` (boolean). Excludes POS flags, invoice/GSTIN config, and all secrets.
- `GET /api/store/hours` — Returns `timezone` (`Asia/Kolkata`), `hours_configured`, and `operating_hours` (Mon–Sun).
- `GET /api/store/policies` — Returns `delivery_policy`, `pickup_policy`, `cancellation_policy`, `return_policy`, `refund_policy`, `privacy_policy_url`, `terms_url`, and `support_contact_instructions`.

---

## 3. Admin Endpoints (`require_admin`)

- `GET /api/admin/settings` — Returns all settings plus read-only summaries of `delivery_areas`, `loyalty_settings`, `providers_status`, and `razorpay_configured`.
- `PUT /api/admin/settings` — Validates and updates settings inside `BEGIN IMMEDIATE`, writing changes to `store_settings_audit`.
  - **Validation:** Rejects unknown keys (`422`), invalid types (`422`), negative monetary values (`422`), `max_order_amount < min_order_amount` (`422`), invalid `HH:MM` operating hours (`422`), invalid GSTIN (`422`), invalid URLs (`422`), and `<script>` / `javascript:` / HTML event handlers (`422`).
- `GET /api/admin/settings/audit?limit=50` — Returns settings change audit history.

---

## 4. Backend Checkout & POS Enforcement

- **`POST /api/orders/checkout`:** Enforces `allow_new_orders`, `home_delivery_enabled`, `store_pickup_enabled`, `cod_enabled`, `razorpay_enabled`, `min_order_amount`, and `max_order_amount`. Existing pending orders and historical delivery fees remain untouched.
- **`POST /api/admin/inventory/in-store-sale`:** Independently enforces `pos_cash_enabled`, `pos_upi_enabled`, and `pos_card_enabled`.

---

## 5. Environment Variables

- `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (Razorpay test/live mode)
- `SMTP_*`, `SMS_*`, `WHATSAPP_*` (optional notification providers)
