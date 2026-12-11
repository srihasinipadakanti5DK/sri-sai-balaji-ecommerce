# Sri Sai Balaji Kirana and General Stores — Customer Management, Profiles & Support Desk API

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Module:** Phase 6, Step 6.13

---

## 1. Admin Customer Management (`require_admin`)

- `GET /api/admin/customers?search=&is_active=&date_from=&date_to=&has_orders=&limit=25&offset=0`
  - Backend-paginated list of registered customers (`role='customer'`).
  - Never returns `password_hash`.
  - `total_order_value` uses historical `orders.total` excluding `cancelled` orders.
- `GET /api/admin/customers/{customer_id}` — Customer profile summary, order totals, loyalty balance, support ticket count.
- `GET /api/admin/customers/{customer_id}/orders` — Historical orders snapshot.
- `GET /api/admin/customers/{customer_id}/addresses` — Saved addresses.
- `GET /api/admin/customers/{customer_id}/payments` — Payments and refunds.
- `GET /api/admin/customers/{customer_id}/loyalty` — Loyalty balance and ledger.
- `GET /api/admin/customers/{customer_id}/discounts` — Discount redemption history.
- `GET /api/admin/customers/{customer_id}/notifications` — Customer notifications.
- `PATCH /api/admin/customers/{customer_id}/status` — Activate/deactivate customer (`is_active: bool`). Self-deactivation is rejected (`400`); historical records are preserved.
- `GET /api/admin/customers/{customer_id}/notes` — Private internal admin notes (never accessible to customers).
- `POST /api/admin/customers/{customer_id}/notes` — Append-only internal admin note.

---

## 2. Customer Self-Service Profile (`get_current_user`)

- `GET /api/users/me` — Current customer profile.
- `PUT /api/users/me` and `PUT /api/users/me/profile` — Update name and phone (validates 10–15 digit phone numbers).
- Reuses existing `/api/addresses` CRUD, `/api/orders`, `/api/loyalty/me`, `/api/discounts/available`, and `/api/notifications/preferences`.

---

## 3. Support Desk

### Customer (`get_current_user`)
- `GET /api/support/tickets` — Own tickets only.
- `POST /api/support/tickets` — Create ticket (`open`), optionally linked to an owned `order_id`. Sends transactional in-app notification (`ticket_created`) and alerts admins (`admin_support_ticket`). Notification failure never blocks ticket creation.
- `GET /api/support/tickets/{ticket_id}` — Ticket details and public messages only (`is_internal_note = 0`). Returns `404` if not owned.
- `POST /api/support/tickets/{ticket_id}/messages` — Post reply (`is_internal_note` forced to `0`). Rejected with `409` if `closed`.
- `POST /api/support/tickets/{ticket_id}/reopen` — Reopen a `resolved` ticket (`resolved` → `open`).

### Admin (`require_admin`)
- `GET /api/admin/support/tickets` — Searchable/filterable ticket list (`search`, `status`, `category`, `customer_id`).
- `GET /api/admin/support/tickets/{ticket_id}` — Full ticket detail including public replies and private internal notes (`is_internal_note = 1`).
- `POST /api/admin/support/tickets/{ticket_id}/messages` — Post public reply (notifies customer via `ticket_reply`) or private internal note (`is_internal_note = true`, never visible to customer and never triggers customer notification).
- `PATCH /api/admin/support/tickets/{ticket_id}/status` — Controlled lifecycle transitions (`open`, `in_progress`, `waiting_for_customer`, `resolved`, `closed`).
- `PATCH /api/admin/support/tickets/{ticket_id}/assign` — Assign ticket to an active administrator.
