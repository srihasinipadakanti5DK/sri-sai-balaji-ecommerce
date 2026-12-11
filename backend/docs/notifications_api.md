# Sri Sai Balaji Kirana and General Stores — Notifications & Communication API

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Module:** Phase 6, Step 6.12 — Customer Notifications, Order Updates & Communication System

---

## 1. Architecture Overview

The notification system uses a **transactional outbox** pattern (`backend/notifications.py` + `backend/database.py` + `backend/main.py`):

1. **In-App Notifications (`notifications` table):** Primary mandatory channel. Works immediately with zero external provider credentials.
2. **Notification Preferences (`notification_preferences` table):** Per-user channel and category preferences.
   - Safe defaults: `in_app_enabled=1`, `order_updates_enabled=1`, `payment_updates_enabled=1`, `loyalty_updates_enabled=1`, `email_enabled=0`, `sms_enabled=0`, `whatsapp_enabled=0`, `promotional_updates_enabled=0` (opt-in required).
   - **Essential Transactional Policy:** Essential order, payment, refund, and cancellation notices remain visible in-app for account and order safety.
3. **Outbox (`notification_outbox` table):** Stores queued deliveries per channel with `UNIQUE(idempotency_key)` to prevent duplicate notifications on API or webhook retries.
4. **Delivery Logs (`notification_delivery_logs` table):** Audit trail of delivery attempts, provider references, and sanitized error messages (recipients masked in admin outbox views; secrets never stored or exposed).
5. **Failure Isolation:** `enqueue_notification()` uses `SAVEPOINT` when sharing a business transaction and `try/except` guards around hooks so a notification or provider failure **never** rolls back orders, payments, refunds, or stock changes.

---

## 2. Supported Event Types

- **Orders (Home Delivery):** `order_placed`, `order_confirmed`, `order_processing`, `order_packed`, `order_shipped`, `out_for_delivery`, `order_delivered`, `order_cancelled`, `delivery_timing_updated` (uses actual admin-saved note; no invented ETAs).
- **Orders (Store Pickup):** `order_placed`, `order_confirmed`, `order_processing`, `ready_for_pickup`, `order_picked_up`, `order_cancelled`, `delivery_timing_updated` (never sends `order_shipped` or `out_for_delivery`).
- **Payments & Refunds:** `payment_success`, `payment_failed`, `cod_collected`, `refund_processing`, `refund_succeeded`, `refund_failed`.
- **Discounts & Loyalty:** `discount_offer`, `loyalty_earned`, `loyalty_redeemed`, `loyalty_reversed`.
- **Store Announcements & Admin Alerts:** `announcement`, `admin_new_order`, `admin_payment_update`.

---

## 3. Customer Endpoints (JWT Authenticated)

All customer endpoints derive `user_id` strictly from the authenticated JWT (`get_current_user`).

- `GET /api/notifications?unread_only=false&limit=30&offset=0` — List customer notifications, unread count, and total.
- `GET /api/notifications/unread-count` — Unread notification count.
- `PATCH /api/notifications/{notification_id}/read` — Mark one owned notification as read (`404` if not owned).
- `POST /api/notifications/read-all` — Mark all owned unread notifications as read.
- `GET /api/notifications/preferences` — Retrieve notification preferences and policy text.
- `PUT /api/notifications/preferences` — Update optional channel (`email`, `sms`, `whatsapp`) and category (`promotional`, `loyalty`, etc.) preferences.

---

## 4. Admin Endpoints (`require_admin`)

- `GET /api/admin/notifications/summary` — Total notifications, in-app unread count, outbox pending/sent/failed counts, and channel breakdown.
- `GET /api/admin/notifications` — Searchable, date-filterable (`date_from`, `date_to`, `customer_id`, `notification_type`, `is_read`) notification history.
- `GET /api/admin/notifications/{notification_id}` — Detailed notification and delivery logs.
- `GET /api/admin/notifications/templates` — List notification templates.
- `PUT /api/admin/notifications/templates/{template_id}` — Update template subject/body/active status (validates `{{var}}` whitelist and rejects `<script>`, HTML event handlers, and `javascript:` URIs).
- `POST /api/admin/notifications/templates/{template_id}/preview` — Preview rendered template using sample data.
- `GET /api/admin/notifications/providers/status` — Configuration status for In-App, Email, SMS, and WhatsApp (never exposes secrets).
- `GET /api/admin/notifications/outbox` — Inspect outbox queue with masked recipients and failure details.
- `POST /api/admin/notifications/outbox/{outbox_id}/retry` — Re-queue eligible failed/permanently_failed external deliveries.
- `POST /api/admin/notifications/outbox/{outbox_id}/cancel` — Cancel pending/failed outbox entry.
- `POST /api/admin/notifications/outbox/process` — Admin-protected worker trigger to process pending/retryable outbox entries.
- `POST /api/admin/notifications/announcement` — Send store announcement (capped at 500 recipients per request, enforces `promotional_updates_enabled=1` for promotional category, and logs to `notification_announcements`).

---

## 5. Outbox Lifecycle & Retry Behavior

1. Enqueued as `pending` (`attempt_count=0`, `max_attempts=3`).
2. `process_notification_outbox()` claims eligible rows inside `BEGIN IMMEDIATE` by setting `status='processing'` and incrementing `attempt_count` so concurrent workers cannot double-send.
3. On success: `status='sent'`, `sent_at=CURRENT_TIMESTAMP`, `provider_message_id` recorded, and `notification_delivery_logs` row inserted.
4. On failure:
   - If `attempt_count < max_attempts`: `status='failed'` with exponential backoff `next_attempt_at = now + 60 * 2^(attempt_count - 1)` seconds.
   - If `attempt_count >= max_attempts`: `status='permanently_failed'` (visible to admins for manual inspection/retry).

---

## 6. Optional External Provider Configuration (Backend Env Vars Only)

- **Email (SMTP):** `SMTP_HOST`, `SMTP_PORT` (default `587`), `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`.
- **SMS (TRAI/DLT Compliant):** `SMS_PROVIDER_NAME`, `SMS_API_URL`, `SMS_API_KEY`, `SMS_SENDER_ID`, `SMS_DLT_ENTITY_ID`, `SMS_DEFAULT_DLT_TEMPLATE_ID`.
- **WhatsApp Business Platform (Official API only):** `WHATSAPP_API_URL`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`.

External providers remain disabled until configured in the backend environment.
