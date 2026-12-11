# Phase 1 — Complete Project Multilingual Audit

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Target Languages:** Telugu (`te-IN`, primary customer language) and English (`en-IN`, secondary language), extensible to `hi-IN` and other Indian languages.  
**Audit Status:** **COMPLETE** (Read-only inspection; no code, dependencies, or databases were modified.)

---

## 1. Frontend Architecture & Dependencies

- **`frontend/package.json`:** Uses `react` (`^19.3.1`) and `react-dom` (`^19.3.1`) with Vite (`^8.4.0`) and `oxlint` (`^1.94.0`). No third-party router or i18n library (`react-i18next`, `i18next`, etc.) is installed.
- **Routing (`frontend/src/App.jsx`):** Custom `AppRouter` using `window.location.pathname` (`/` storefront, `/login`, `/account`, `/orders`, `/support`, `/notifications`, `/about`, `/contact`, `/faq`, `/delivery-policy`, `/return-policy`, `/cancellation-policy`, `/privacy-policy`, `/terms`, and `/admin/*`).
- **API Client (`frontend/src/api/client.js`):** Centralized `apiRequest()` and `downloadAuthenticatedPdf()`, currently containing hardcoded English network/PDF error messages.
- **Auth Context (`frontend/src/context/AuthContext.jsx`):** Manages `user`, `login`, `logout`, `refreshUser`, `hasPermission`, `hasAnyPermission`, and `sessionMessage` (currently hardcoded English session expiration message).
- **HTML & CSS (`frontend/index.html`, `index.css`, `styles/storefront.css`, `styles/admin.css`):**
  - `index.html` currently sets `<html lang="en">`.
  - CSS font stack uses `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` (should add `"Noto Sans Telugu", "Nirmala UI", "Gautami"` fallback for consistent Telugu rendering across Windows, Android, and macOS).

---

## 2. Pages and Components Requiring Translation (All 28 JSX Components + 3 Utilities)

### A. Customer-Facing & Shared Components (9 files)
1. `StorefrontHome.jsx` (819 lines): Header, navigation, language selector placement, hero banner, search bar, category filters, product cards, variant selector, stock badges, price/MRP labels, footer, public page links.
2. `CartCheckoutDrawer.jsx` (898 lines): Cart items, quantity controls, subtotal/discount/loyalty/delivery fee breakdown, free delivery threshold messages, stock errors, home delivery vs. store pickup toggle, address selector, delivery area selector, COD vs. Razorpay payment, order confirmation, store-confirmed delivery timing notice.
3. `CustomerAccountPage.jsx` (362 lines): Profile form, saved addresses CRUD, language preference setting, validation/save messages.
4. `CustomerOrdersPage.jsx` (760 lines): My Orders list, order details, order & pickup status labels, delivery timeline, cancellation dialog, reorder results, payment & refund status labels, invoice/receipt download & preview links.
5. `CustomerNotificationsPage.jsx` (335 lines): Notification inbox, unread/read controls, notification preference toggles.
6. `CustomerSupportPage.jsx` (291 lines): Support ticket list, create ticket form, ticket thread messages, status labels.
7. `LoginPage.jsx` (180 lines): Sign-in / Sign-up forms, validation messages, session expiration banner.
8. `PublicWebsitePage.jsx` (115 lines): Public pages (`about`, `contact`, `faq`, `delivery-policy`, `return-policy`, `cancellation-policy`, `privacy-policy`, `terms`), back-to-store navigation, loading/error states. *(Note: admin-edited dynamic homepage/page content stays as stored unless localized fields are provided.)*
9. `PrintableDocumentModal.jsx` (130 lines): Printable invoice/receipt preview header, print/close buttons, labels.

### B. Admin & RBAC Components (19 files)
1. `AdminLayout.jsx` (456 lines): Sidebar navigation, header, store switcher/language selector, dashboard KPIs.
2. `AdminRouteGuard.jsx` (55 lines): Auth loading & permission-denied messages.
3. `AdminProductsPage.jsx` (728 lines)
4. `AdminVariantsPage.jsx` (620 lines)
5. `AdminCategoriesPage.jsx` (247 lines)
6. `AdminInventoryPage.jsx` (1,388 lines)
7. `AdminPOSPage.jsx` (856 lines)
8. `AdminOrdersPage.jsx` (1,035 lines)
9. `AdminDeliveryAreasPage.jsx` (405 lines)
10. `AdminReportsPage.jsx` (1,006 lines)
11. `AdminDiscountsPage.jsx` (831 lines)
12. `AdminNotificationsPage.jsx` (596 lines)
13. `AdminCustomersPage.jsx` (504 lines)
14. `AdminSupportPage.jsx` (246 lines)
15. `AdminStoreSettingsPage.jsx` (475 lines)
16. `AdminHomepageContentPage.jsx` (434 lines)
17. `AdminStaffPage.jsx` (432 lines)
18. `AdminInvoicesPage.jsx` (425 lines)
19. `AdminPaymentsPage.jsx` (212 lines)

### C. Frontend Utilities & Contexts (3 files)
- `frontend/src/api/client.js`
- `frontend/src/context/AuthContext.jsx`
- `frontend/src/utils/razorpay.js`

---

## 3. Backend Messages Requiring Localization

- `backend/main.py` returns English `HTTPException(detail=...)` and JSON `message` strings across auth, cart, checkout, delivery area validation, order status/cancellation/reorder, Razorpay payments/refunds, POS, inventory, support, and admin endpoints.
- **Recommended approach:**
  - Read request language from `X-Language` / `Accept-Language` header (or authenticated `user.preferred_language`), defaulting to `en-IN` when no language header is sent so existing automated tests and API clients remain 100% backward-compatible.
  - Introduce a centralized backend i18n helper (`backend/i18n.py`) with stable error codes / message keys and `en-IN` + `te-IN` dictionaries, keeping technical logs and machine-readable `status` / `error_code` fields in English.

---

## 4. Notification Templates Requiring Localization

- `backend/notifications.py` (`enqueue_notification()`) looks up templates from `notification_templates` (`UNIQUE(template_key, channel)`) and renders `subject` and `body` via `render_template()`.
- `backend/database.py` currently seeds English-only templates (`INSERT OR IGNORE INTO notification_templates...`).
- **Required updates:**
  - Support localized templates (`te-IN` and `en-IN` fallback) without altering `idempotency_key` (preventing duplicate notifications when language changes), retry behavior, or unconfigured external providers.
  - Resolve the recipient's `users.preferred_language` inside `enqueue_notification()` when rendering `in_app` (and future channel) notifications.

---

## 5. PDF and Invoice Language Limitations (Critical Finding)

- **`backend/pdf_generator.py` (`render_document_pdf`):**
  - Uses built-in PDF Type1 `/Helvetica` and `/Helvetica-Bold` fonts (`_build_pdf_bytes()` lines 43–44).
  - `_pdf_escape()` (lines 5–16) encodes all text with `safe.encode("latin-1", "replace").decode("latin-1")` and replaces `₹` with `"Rs. "`.
  - **Limitation:** PDF Type1 `/Helvetica` and `latin-1` encoding **cannot render Telugu Unicode characters** (`U+0C00–U+0C7F`); any Telugu text passed to `render_document_pdf()` is replaced with `?`.
- **Safe Proposed Solutions (Requires User Decision Before Phase 8):**
  1. **Option A (Recommended for true Telugu PDF downloads):** Add a lightweight Python PDF library supporting TrueType Unicode font embedding + complex Indic shaping (or `reportlab` / `fpdf2` + `uharfbuzz` / `NotoSansTelugu-Regular.ttf` licensed under SIL Open Font License), while keeping the existing `latin-1` Type1 path intact for English PDFs so existing English PDFs never break.
  2. **Option B (Zero-dependency interim):** Keep `render_document_pdf()` in English (`en-IN`) for binary `.pdf` downloads and render Telugu invoices/receipts cleanly in `PrintableDocumentModal.jsx` (browser HTML/Print-to-PDF, which natively shapes Telugu Unicode using OS/web fonts), clearly labeling PDF downloads as English-only until a Telugu TTF font + shaping library is approved.

---

## 6. Recommended Translation Architecture & Reusable Dependencies

- **Zero-dependency frontend i18n (`frontend/src/i18n/`):**
  - `frontend/src/i18n/index.js`: Translator with nested key lookup, `{{var}}` interpolation, pluralization (`_one` / `_other`), `en-IN` fallback, and `Intl.NumberFormat` / `Intl.DateTimeFormat` (`Asia/Kolkata` IST) helpers.
  - `frontend/src/i18n/LanguageContext.jsx`: Provides `language`, `setLanguage`, `t`, `formatCurrency`, `formatNumber`, `formatDateTime`.
    - Defaults to `te-IN` on customer routes (`/` etc.) for first-time visitors with no `localStorage` preference.
    - Defaults to `en-IN` on `/admin/*` routes unless explicitly switched.
    - Syncs `preferred_language` with `PUT /api/users/me/profile` when logged in, without affecting auth/RBAC or clearing cart/checkout state.
    - Updates `document.documentElement.lang`.
  - `frontend/src/i18n/locales/en-IN.json` and `frontend/src/i18n/locales/te-IN.json` (structured so `hi-IN.json` can be dropped in later).
- **Reusable existing dependencies:** `react`, `react-dom`, browser `Intl` API, `fastapi`, `sqlite3`, `PrintableDocumentModal.jsx`.

---

## 7. Database Changes Required (Additive & Backward-Compatible)

1. **`users` table:** Add nullable/defaulted `preferred_language TEXT NOT NULL DEFAULT 'te-IN'` (or nullable `TEXT`) via additive `ALTER TABLE` check in `database.py`, and return/accept `preferred_language` in `/api/users/me` and `/api/users/me/profile` (validated against supported locales `te-IN`, `en-IN`).
2. **`notification_templates` (or `notification_template_translations`):** Add an additive `notification_template_translations(template_key, channel, language, subject, body, is_active, UNIQUE(template_key, channel, language))` table (preserving the existing `notification_templates` table and all existing rows untouched), seeded idempotently with `te-IN` translations for order, payment, refund, discount, loyalty, and support notifications.
3. **Safety:** All migrations must be tested on isolated temporary copies first, with a timestamped backup of `backend/shopease.db` taken before any real-DB migration.

---

## 8. Potential Compatibility Issues & Risks

1. **Telugu PDF rendering:** Current pure-Python `pdf_generator.py` cannot render Telugu glyphs; requires either approving a TTF font + PDF shaping dependency or limiting binary PDFs to English while supporting Telugu in `PrintableDocumentModal.jsx`.
2. **Mobile (`375×812`) layout overflow:** Telugu words/phrases are often wider than English equivalents. Header, language selector, product cards, checkout buttons, and tables will need `min-width: 0`, `flex-wrap: wrap`, and `.table-wrap` checks.
3. **Existing test compatibility:** Backend tests assert English `detail` strings on `4xx` responses; keeping `en-IN` as the backend default when `X-Language` is omitted preserves 100% of existing tests.
4. **Do not auto-translate data:** Product names, brand names, SKUs, customer-entered addresses/notes, and legal store names must remain untranslated.

---

## 9. Implementation Plan & Permissions Required Before Proceeding

- **Incremental Implementation Order:**
  - **Phases 2–3:** Frontend i18n architecture (`frontend/src/i18n/`), `LanguageContext`, header language selector, `localStorage` + `users.preferred_language` additive migration, India-specific `Intl` formatting (Phase 9).
  - **Phase 4:** Complete customer website translation (Storefront, Cart/Checkout, Account, Orders, Support, Notifications, Login, Public pages, Printable modal).
  - **Phase 5:** Complete Admin interface translation (all 19 admin components).
  - **Phases 6–7:** Backend `X-Language` error localization (`backend/i18n.py`) and localized `notification_template_translations`.
  - **Phase 8:** Invoices/receipts & PDF Telugu support (pending your decision on Option A vs. Option B above).
  - **Phases 10–13:** Mobile/tablet/desktop Telugu browser QA, multilingual test suite, existing regression suites, and final documentation.

- **Permissions Needed From You:**
  1. Approval to proceed with **Phases 2–7 & 9–13** (no new npm or pip dependencies needed for these).
  2. Your preference for **Phase 8 (Telugu PDF support)**:
     - **Option A:** Approve installing a Python Unicode PDF + Indic shaping dependency (e.g., `fpdf2` / `reportlab` + `uharfbuzz` + SIL-OFL `NotoSansTelugu` font) for true Telugu `.pdf` downloads, **or**
     - **Option B:** Keep `.pdf` downloads in English (`latin-1` safe) and provide Telugu printable invoices/receipts via the browser print modal (`PrintableDocumentModal.jsx`).
  3. Approval to run an additive, backed-up migration on `backend/shopease.db` and `backend/staging_shopease.db` when adding `users.preferred_language` and `notification_template_translations`.
