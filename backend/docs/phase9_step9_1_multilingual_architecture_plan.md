# Phase 9, Step 9.1 — Multilingual Architecture & Implementation Plan

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Languages:** Telugu (`te-IN` primary/default), English (`en-IN` secondary)

---

## 1. Internationalization Architecture

### Frontend (`frontend/src/i18n/`) — Zero New npm Dependencies
- **Approach:** Lightweight centralized React Context + JSON namespace resources + native `Intl.NumberFormat` / `Intl.DateTimeFormat` (`Asia/Kolkata`, `INR` with Arabic numerals `₹1,234.50`), avoiding redundant third-party i18n frameworks.
- **Resource Structure:**
  ```text
  frontend/src/i18n/
    index.js              # Translator, interpolation ({{var}}), pluralization, en-IN fallback, missing-key logger
    LanguageContext.jsx   # language state, localStorage persistence, document.documentElement.lang, Intl formatters
    locales/
      te-IN/
        common.json, storefront.json, auth.json, cart_checkout.json,
        orders_account.json, admin.json, pos_inventory.json, documents.json
      en-IN/
        (matching namespace files)
  ```
- **Default & Switching Rules:**
  - First-time visitors without `localStorage` preference default to **`te-IN`** across customer storefront & auth routes (and can switch anytime via the header switcher without losing cart, variant selection, form input, or auth session).
  - Preference persists in `localStorage` (`shopease_language`) and syncs to `users.preferred_language` when logged in (once DB column is approved).
  - `document.documentElement.lang` updates dynamically (`te-IN` / `en-IN`, `dir="ltr"`).
  - Language switcher displays **`తెలుగు`** and **`English`** (no flags).

### Backend (`backend/i18n.py`)
- Reads `X-Language` or `Accept-Language` (falling back to `user.preferred_language` if authenticated, and `en-IN` if no header is supplied so existing tests remain 100% compatible).
- Centralizes `te-IN` and `en-IN` message catalogs for auth, validation, inventory, cart/checkout, delivery serviceability, orders, Razorpay messages, discounts, loyalty, and support.
- Preserves all route paths, JSON keys, machine-readable `error_code`/status values, and English technical logs.

---

## 2. Database Localization Strategy (Pending Explicit Schema Approval)

Additive, SQLite + PostgreSQL compatible, zero overwrite of existing English records:
1. `users`: `preferred_language TEXT NOT NULL DEFAULT 'te-IN'`
2. `notification_template_translations`: `(id, template_key, channel, language, subject, body, is_active, UNIQUE(template_key, channel, language))` seeded with `te-IN` templates.
3. Localized content columns (`TEXT`, nullable — `NULL` falls back to English):
   - `categories`: `name_te`, `description_te`
   - `products`: `name_te`, `description_te`
   - `delivery_areas`: `area_name_te`
   - `content_pages`: `title_te`, `body_te`
   - `faqs`: `question_te`, `answer_te`
   - `homepage_content`: `content_value_te`
4. **Search:** Normalize Unicode (`NFC`) and match against both `name`/`name_te` and `category`/`category_te` in SQLite and PostgreSQL.

---

## 3. Native Telugu & English PDF Strategy (Option A — Pending Dependency Approval)

- **Packages:**
  - `fpdf2==2.9.0` (`LGPL-3.0-only`, pure Python wheel, Py 3.14 + Windows + Linux)
  - `uharfbuzz==0.57.0` (`Apache-2.0`, `cp311-abi3-win_amd64` + Linux manylinux wheels, HarfBuzz Indic shaping)
  - Transitive: `fonttools==4.69.1` (`MIT`), `pillow==13.0.0` (`MIT-CMU`)
- **Command:** `& ".\backend\.venv\Scripts\python.exe" -m pip install "fpdf2==2.9.0" "uharfbuzz==0.57.0"`
- **Fonts:** SIL Open Font License 1.1 `NotoSansTelugu-Regular.ttf` / `NotoSansTelugu-Bold.ttf` + `NotoSans-Regular.ttf` / `NotoSans-Bold.ttf` in `backend/assets/fonts/` (~120–300 KB each).
- **Fallback Safety:** Existing Type1 `latin-1` path remains available if `lang=en-IN` or as an emergency fallback; Telugu PDFs use `fpdf2` + `uharfbuzz` (`set_text_shaping(True)`) for invoices, payment receipts, and POS receipts, preserving all numbering and totals.

---

## 4. Phased Implementation Order & Approval Gates

1. **Batch 1 (Authorized Now):** Build `frontend/src/i18n/` (`LanguageContext`, namespaces, glossary), accessible `LanguageSwitcher` (`తెలుగు` / `English`), and localize `LoginPage`, `StorefrontHome`, `CartCheckoutDrawer`, `CustomerOrdersPage`, `CustomerAccountPage`, `CustomerNotificationsPage`, `CustomerSupportPage`, `PublicWebsitePage`, `PrintableDocumentModal`.
2. **Batch 2 (Authorized Now):** Localize `AdminLayout`, `AdminRouteGuard`, `AdminPOSPage`, and all `16` admin management components + `backend/i18n.py` message localization.
3. **Gate 9A (Requires Approval):** Install `fpdf2==2.9.0` + `uharfbuzz==0.57.0` + SIL-OFL Noto Sans Telugu fonts and implement native Telugu/English `pdf_generator.py`.
4. **Gate 9B (Requires Approval):** Apply additive DB localization schema (`users.preferred_language`, `notification_template_translations`, `*_te` columns) to isolated test DBs first (and `staging_shopease.db` only if approved).
5. **Batch 3:** Implementation-level verification (key parity check, `oxlint`, `vite build`, backend i18n tests, Telugu + English PDF visual/content verification, protected DB hash check).
