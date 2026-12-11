# Sri Sai Balaji Kirana and General Stores — Homepage Content & Public Pages API

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Module:** Phase 6, Step 6.15

---

## 1. Database Tables

- `homepage_content` (`section_key UNIQUE`, heading, subheading, description, image URLs, button labels/URLs, `selected_ids_json`, `is_enabled`, `display_order`, `updated_by`, timestamps).
- `homepage_banners` (title, description, image_url, button_text, button_url, `is_active`, `start_date`, `end_date`, `display_order`, `updated_by`, timestamps).
- `content_pages` (`slug UNIQUE`, title, content, `is_published`, `updated_by`, timestamps).
- `faqs` (question, answer, `is_active`, `display_order`, `updated_by`, timestamps).

---

## 2. Public Endpoints (Unauthenticated)

Public endpoints return only active/published records and never expose `updated_by` or internal admin fields.

- `GET /api/store/homepage` — Enabled homepage sections (`is_enabled=1`), active date-valid banners, and `active_faq_count`.
- `GET /api/store/banners` — Active date-valid banners (`is_active=1`, `start_date <= today <= end_date` in IST).
- `GET /api/store/pages/{slug}` — Published page content (`is_published=1`); returns `404` for unpublished or unknown slugs.
- `GET /api/store/faqs` — Active FAQs (`is_active=1`) ordered by `display_order, id`.

---

## 3. Admin Endpoints (`require_admin`)

- `GET /api/admin/content/homepage` — List all homepage sections (including disabled).
- `PUT /api/admin/content/homepage` — Update homepage sections inside `BEGIN IMMEDIATE`.
- `GET /api/admin/content/banners` / `POST /api/admin/content/banners` / `PUT /api/admin/content/banners/{banner_id}` / `DELETE /api/admin/content/banners/{banner_id}`
- `GET /api/admin/content/pages` / `PUT /api/admin/content/pages/{slug}`
- `GET /api/admin/content/faqs` / `POST /api/admin/content/faqs` / `PUT /api/admin/content/faqs/{faq_id}` / `DELETE /api/admin/content/faqs/{faq_id}`

---

## 4. Validation & Publishing Rules

- Rejects `<script>`, `javascript:`, `data:`, `vbscript:`, `<iframe>`, `<svg>`, and HTML event handlers (`422`).
- Validates URLs to allow only `http://`, `https://`, `/`, or `#` (`422`).
- Rejects `start_date > end_date` (`422`), negative `display_order` (`422`), and oversized content (`422`).
