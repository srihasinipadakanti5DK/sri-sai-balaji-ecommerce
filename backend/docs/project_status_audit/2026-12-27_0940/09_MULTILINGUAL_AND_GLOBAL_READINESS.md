# 09 — Multilingual and Global Readiness

## 1. Phase 9 — Multilingual Readiness (`te-IN` Primary, `en-IN` Secondary)

- **Current Status:** **NOT STARTED** (Audit `backend/docs/phase_multilingual_audit.md` is complete; zero implementation exists).
- **Frontend:** `frontend/index.html` hardcodes `<html lang="en">`. No i18n library (`react-i18next`) or `frontend/src/i18n/` directory exists. All `28` JSX components and `3` utility/context files contain hardcoded English UI strings.
- **Backend & Database:** `backend/main.py` returns English `HTTPException(detail=...)` strings. `users` table has no `preferred_language` column. `notification_templates` is English-only.
- **Critical PDF Limitation (`backend/pdf_generator.py`):** Uses PDF Type1 `/Helvetica` and `latin-1` encoding (`_pdf_escape()`), which replaces Telugu Unicode (`U+0C00–U+0C7F`) with `?`.
  - **Option A:** Add Unicode TTF PDF + Indic shaping dependency (e.g., `fpdf2`/`reportlab` + `uharfbuzz` + `NotoSansTelugu`).
  - **Option B:** Keep `.pdf` downloads in English and render Telugu invoices/receipts in `PrintableDocumentModal.jsx` (browser print).

### Proposed Phase 9 Implementation Sequence (Pending Approval)
- **Step 9.1 — Multilingual Implementation:**
  1. Add zero-dependency `frontend/src/i18n/` (`LanguageContext`, `te-IN.json`, `en-IN.json`, `te-IN` default on storefront, `en-IN` default on `/admin`, `Intl` IST/INR formatting).
  2. Additive DB migration for `users.preferred_language` and `notification_template_translations`.
  3. Translate all 9 customer/shared components, 19 admin components, `backend/i18n.py` (`X-Language` header, `en-IN` fallback), and Telugu invoice/receipt support (per Option A vs. B).
- **Step 9.2 — Multilingual Testing:**
  1. Desktop (`1366×768`), Tablet (`768×1024`), and Mobile (`375×812`) Telugu overflow/font checks.
  2. Backend `X-Language` & notification translation tests + full existing regression suite.

## 2. Phase 10 — Global Expansion Readiness

- **Current Status:** **NOT STARTED**
- **Technical & Business Limitations:**
  - **Step 10.1 (International Customers):** `addresses` has a `country` column, but checkout enforces Medak `delivery_areas` PIN codes (`502110`).
  - **Step 10.2 (Multi-Currency):** All prices, totals, and `pdf_generator.py` (`Rs. ` / `₹`) assume `INR` only.
  - **Step 10.3 (International Shipping):** Local Medak delivery & store pickup only; no carrier/customs integration.
  - **Step 10.4 (International Payments):** Razorpay test-mode `INR` only.
  - **Step 10.5 (Tax & Regulatory):** Indian GST-ready structure; no international VAT/customs/GDPR compliance.
  - **Step 10.6 (Global Testing):** Not applicable until Steps 10.1–10.5 are designed.
- **Note:** The store is a local Medak kirana/general store and is **not** operationally or legally configured for international sales.
