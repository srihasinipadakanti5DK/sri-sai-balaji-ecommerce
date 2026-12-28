# Phase 9, Step 9.1 — Comprehensive Multilingual Readiness Audit

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Languages:** Telugu (`te-IN`, primary & default) and English (`en-IN`, secondary)  
**Audit Date:** `2026-12-28T10:58:18+05:30`

---

## 1. Existing Architecture & Protected Baselines

- **Frontend (`frontend/`):** React `^19.3.1`, Vite `^8.4.0`, `oxlint` `^1.94.0` (`28` JSX components in `frontend/src/components/`, `App.jsx`, `api/client.js`, `context/AuthContext.jsx`, `utils/razorpay.js`, `styles/storefront.css`, `styles/admin.css`). Zero i18n library installed; `<html lang="en">` in `frontend/index.html`.
- **Backend (`backend/`):** Python `3.14.2`, FastAPI `0.165.2`, Uvicorn `0.55.0` (`main.py` with `188` routes and `~380` `HTTPException` / `"message"` occurrences, `database.py`, `db_adapter.py`, `notifications.py`, `pdf_generator.py`).
- **Protected Baselines Confirmed:** `shopease.db` (`E7CB3585...`), `staging_shopease.db` (`DFB871AD...`), `db_adapter.py` (`7A8C268B...`), `requirements.txt` (`ADC3E9FC...`), `test_step8_7_migration_rehearsal.py` (`593F14F9...`), Git `main` @ `5cfcf74`.

---

## 2. Complete Localization Inventory & Classification

| Category | Scope / Files | Classification |
|---|---|---|
| **Customer Storefront & Account** | `StorefrontHome.jsx`, `CartCheckoutDrawer.jsx`, `CustomerAccountPage.jsx`, `CustomerOrdersPage.jsx`, `CustomerNotificationsPage.jsx`, `CustomerSupportPage.jsx`, `LoginPage.jsx`, `PublicWebsitePage.jsx`, `PrintableDocumentModal.jsx` | **Static & Dynamic Interface Translation** |
| **Admin Dashboard & POS** | `AdminLayout.jsx`, `AdminRouteGuard.jsx`, `AdminPOSPage.jsx`, and all `16` admin management pages | **Static & Dynamic Interface Translation** (keep machine-readable role/permission keys unchanged) |
| **Frontend Client & Context** | `api/client.js`, `context/AuthContext.jsx`, `utils/razorpay.js` | **Dynamic Interface & Network Error Translation** |
| **Backend API Messages** | `backend/main.py` (`HTTPException.detail`, JSON `message`) | **Backend Message Localization** (keep routes, JSON keys, enum values, and error codes unchanged) |
| **Database-Driven Content** | `products`, `categories`, `delivery_areas`, `homepage_content`, `content_pages`, `faqs`, `store_settings`, `users.preferred_language` | **Database Content Localization** (requires additive schema approval) |
| **Notifications** | `backend/notifications.py`, `notification_templates` | **Notification Localization** (requires additive `notification_template_translations` table approval) |
| **PDF Invoices & Receipts** | `backend/pdf_generator.py` | **Document Localization** (Option A requires `fpdf2` + `uharfbuzz` + `NotoSansTelugu` TTF) |
| **User-Generated & External** | Customer names, addresses, support ticket messages, Razorpay gateway UI, brand names | **Unchanged / Outside App Control** |

---

## 3. Critical Technical Findings

1. **PDF Encoding & Shaping Limitation (`backend/pdf_generator.py`):**
   - Currently uses Type1 `/Helvetica` and `latin-1` encoding (`safe.encode("latin-1", "replace")`), replacing all Telugu Unicode (`U+0C00–U+0C7F`) with `?`.
   - `pip install --dry-run fpdf2 uharfbuzz` confirmed `fpdf2 2.9.0`, `uharfbuzz 0.57.0`, `fonttools 4.69.1`, `pillow 13.0.0` have Python 3.14 Windows x64 wheels and support HarfBuzz complex-script shaping (`set_text_shaping(use_shaping_engine=True)`).
2. **Telugu Font Availability:**
   - Windows has `C:\Windows\Fonts\Nirmala.ttc` (`5.3 MB`), which is non-redistributable for Linux cloud deployment. Bundling SIL-OFL 1.1 `NotoSansTelugu-Regular.ttf` / `NotoSansTelugu-Bold.ttf` (plus `NotoSans` for Latin/₹) under `backend/assets/fonts/` ensures Windows + Linux parity.
3. **Typography & Mobile Overflow:**
   - `storefront.css` and `admin.css` use `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`; should add `"Noto Sans Telugu", "Nirmala UI", "Gautami"` fallback and `line-height` / `min-width: 0` adjustments for `375×812` mobile viewports.
4. **Search Compatibility (SQLite vs. PostgreSQL):**
   - Unicode normalization (`unicodedata.normalize("NFC", ...)`) should be applied to search terms; `ILIKE` / `LOWER()` on UTF-8 PostgreSQL and SQLite `LIKE` handle Telugu UTF-8 substrings directly without phonetic transliteration.
5. **Backward Compatibility of Existing Tests:**
   - Existing backend tests assert English `detail` strings when no language header is sent. Defaulting backend `X-Language` / `Accept-Language` resolution to `en-IN` when omitted preserves 100% of existing API tests, while the frontend sends `X-Language: te-IN` (default) or `en-IN`.

---

## 4. Risks & Required Approvals

- **Approval 1 (Dependencies):** Install `fpdf2==2.9.0`, `uharfbuzz==0.57.0` (and transitive `fonttools==4.69.1`, `pillow==13.0.0`) in `backend/.venv`, pin in `requirements.txt`, and bundle SIL-OFL `NotoSansTelugu` + `NotoSans` TTF fonts.
- **Approval 2 (Additive DB Schema):** Add `users.preferred_language`, `notification_template_translations`, and nullable `*_te` localized columns (`products`, `categories`, `delivery_areas`, `content_pages`, `faqs`, `homepage_content`) tested on isolated temp DBs first.
- **Human Review Note:** Automated Telugu translations (especially legal policies, financial terms, and notifications) must be marked for native-speaker / store-owner review in Phase 9.2.
