# Phase 9, Step 9.1 — Localization Coverage Matrix

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Primary / Default Language:** Telugu (`te-IN`)  
**Secondary / Fallback Language:** English (`en-IN`)  
**Date:** 2026-12-28

---

## 1. Translation Resource Coverage (`frontend/src/i18n/locales/`)

All 8 JSON namespaces have **100% key parity** (`332` keys per locale, `0` parity diffs):

| Namespace | Keys (`te-IN`) | Keys (`en-IN`) | Primary Scope |
|---|---:|---:|---|
| `common.json` | 39 | 39 | Brand, navigation, buttons, pagination, common errors |
| `auth.json` | 15 | 15 | Sign in, registration, validation, password guidance |
| `storefront.json` | 55 | 55 | Hero, categories, search/sort, product cards, detail modal, footer |
| `cart_checkout.json` | 47 | 47 | Cart drawer, fulfillment, delivery areas, offers, Razorpay/COD |
| `orders_account.json` | 81 | 81 | Orders, tracking, invoices, profile, addresses, loyalty, notifications, support |
| `documents.json` | 17 | 17 | Printable tax invoice, payment receipt, POS receipt modal |
| `admin.json` | 53 | 53 | Admin shell, section titles, Telugu `*_te` content field labels |
| `pos_inventory.json` | 25 | 25 | Counter POS billing, payment methods, stock & receipt actions |
| **Total** | **332** | **332** | **100% Parity** |

---

## 2. Frontend Component Localization Matrix (29/29 Components)

| Component | `useLanguage()` | Dynamic `*_te` via `lv()` | Telugu Edit Inputs | Status |
|---|---|---|---|---|
| `LanguageSwitcher.jsx` | Yes | N/A | N/A | Complete (`తెలుగు` / `English`, no flags) |
| `LoginPage.jsx` | Yes | N/A | N/A | Complete |
| `StorefrontHome.jsx` | Yes | Products, categories, hero/sections | N/A | Complete |
| `CartCheckoutDrawer.jsx` | Yes | Cart items, delivery areas | N/A | Complete |
| `CustomerOrdersPage.jsx` | Yes | N/A | N/A | Complete |
| `CustomerAccountPage.jsx` | Yes | N/A | `preferred_language` selector | Complete |
| `CustomerNotificationsPage.jsx` | Yes | Server-resolved `te-IN`/`en-IN` | N/A | Complete |
| `CustomerSupportPage.jsx` | Yes | N/A | N/A | Complete |
| `PublicWebsitePage.jsx` | Yes | CMS pages & FAQs | N/A | Complete |
| `PrintableDocumentModal.jsx` | Yes | N/A | N/A | Complete |
| `AdminLayout.jsx` | Yes | N/A | N/A | Complete (sidebar + footer switcher) |
| `AdminRouteGuard.jsx` | Yes | N/A | N/A | Complete |
| `AdminProductsPage.jsx` | Yes | Product names | `name_te`, `description_te` | Complete |
| `AdminCategoriesPage.jsx` | Yes | Categories | `name_te`, `description_te` | Complete |
| `AdminDeliveryAreasPage.jsx` | Yes | N/A | `area_name_te` | Complete |
| `AdminHomepageContentPage.jsx` | Yes | FAQs | `heading_te`, `subheading_te`, `description_te`, `*_btn_text_te`, `title_te`, `content_te`, `question_te`, `answer_te` | Complete |
| `AdminPOSPage.jsx` | Yes | Products, categories | N/A | Complete |
| `AdminInventoryPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminOrdersPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminVariantsPage.jsx` | Yes | N/A | N/A | Shell wired |
| `AdminCustomersPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminDiscountsPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminNotificationsPage.jsx` | Yes | N/A | N/A | Shell wired |
| `AdminPaymentsPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminInvoicesPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminReportsPage.jsx` | Yes | N/A | N/A | Shell & currency wired |
| `AdminStaffPage.jsx` | Yes | N/A | N/A | Shell wired |
| `AdminStoreSettingsPage.jsx` | Yes | N/A | N/A | Shell wired |
| `AdminSupportPage.jsx` | Yes | N/A | N/A | Shell wired |

---

## 3. Backend & Database Localization Matrix

- **Locale Negotiation (`backend/i18n.py`):** `X-Language` → `Accept-Language` → `users.preferred_language` → `en-IN` default (preserves backward compatibility for automated API callers omitting language headers).
- **Unicode Search (`backend/main.py`):** `GET /api/products?search=...` normalizes queries via NFC (`i18n.normalize_search_text`) and matches `name`, `description`, `name_te`, `description_te`, `brand`, `sku`.
- **Database Schema (`backend/database.py`, `backend/postgresql/schema.sql`, `backend/postgresql/migrate_sqlite_to_postgres.py`):**
  - `users.preferred_language TEXT NOT NULL DEFAULT 'te-IN'`
  - `notification_template_translations` with **22** seeded `te-IN` templates
  - Nullable `*_te` columns on `products`, `categories`, `delivery_areas`, `homepage_content`, `content_pages`, `faqs`
- **Native Unicode PDFs (`backend/pdf_generator.py`):** `fpdf2==2.9.0` + `uharfbuzz==0.57.0` with SIL-OFL `NotoSans` + `NotoSansTelugu` fonts for customer invoices, payment receipts, and POS receipts in both `te-IN` and `en-IN`.
