# Phase 9, Step 9.2 — Browser E2E Testing Report

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Date:** 2026-12-28  
**Browser Engine:** Playwright `1.66.1` / Headless Chromium `161.0.8219.4` (isolated QA env)  
**Result:** **15/15 Automated E2E, Responsive & Accessibility Cases Passed (`0` uncaught `pageerror`, `0` failed requests)**

---

## 1. Browser E2E Test Matrix

| ID | Workflow / Route | Language(s) | Expected & Actual Result | Status |
|---|---|---|---|---|
| `T01` | `/` Guest initial load | `te-IN` | `lang=te-IN`, Telugu UI, Telugu products, English fallback on `Cooking Oil` & `Rock Salt` | **PASS** |
| `T02` | `/` Search | `te-IN`, `en-IN` | `"బియ్యం"` → `సోనా మసూరి బియ్యం`; `"Sugar"` → `చక్కెర` | **PASS** |
| `T03` | `/` & `/faq` Switcher | `te-IN` ↔ `en-IN` | Switches `html[lang]`, persists across reload and route navigation | **PASS** |
| `T04` | `/` Invalid `localStorage` | Fallback | `xx-INVALID` falls back cleanly to `te-IN` | **PASS** |
| `T05` | `/login` Validation & `X-Language` | `te-IN` | Invalid password shows error alert; login sends `X-Language: te-IN` | **PASS** |
| `T06` | Cart Drawer Language Switch | `te-IN` ↔ `en-IN` | Cart item, qty, and `₹62.00` total preserved across language switch | **PASS** |
| `T07` | COD Home Delivery Checkout | `te-IN` | Order placed (`SHP-...`) with `₹49.00` delivery charge | **PASS** |
| `T08` | `/orders`, PDF, `/account`, `/notifications`, `/support`, `/about` | `te-IN` | Invoice PDF downloaded (`Invoice-SHP-7BA9D1865D.pdf`), `preferred_language` select visible, Telugu notification & `TKT-SYN-001` verified | **PASS** |
| `T09` | `/admin` Customer RBAC | `te-IN` | Customer account blocked (`403`) | **PASS** |
| `T10` | `/admin` Admin Login & Shell | `te-IN`, `en-IN` | Admin dashboard & Telugu sidebar rendered | **PASS** |
| `T11` | `/admin/products` Telugu Edit | `te-IN` + `en-IN` | Created `Test Turmeric` / `పసుపు`, edited `name_te` to `పసుపు పొడి` without overwriting English `name` | **PASS** |
| `T12` | All Admin Routes & `*_te` Forms | `te-IN` | Verified `#cat-name-te`, `#da-name-te`, CMS `*_te` inputs, and all 12 secondary admin routes | **PASS** |
| `T13` | `/admin/pos` Search, Switch & Sale | `te-IN` ↔ `en-IN` | `"బియ్యం"` search works, POS bill (`₹62.00`) preserved across language switch, `CASH` sale & receipt completed, shared stock updated (`44 in stock`) | **PASS** |

---

## 2. API Localization & Invariance Matrix (`run_phase9_2_api_checks.py`)

- Telugu search (`బియ్యం`), SQL-injection/special-character safety, invalid `X-Language` fallback, `te-IN` vs `en-IN` price invariance, and live PDF downloads (`te-IN` `38,818` B with `NotoSansTelugu`; `en-IN` `33,775` B) all **PASSED**.

---

## 3. Screenshot Evidence (`scratch/screenshots/`)

- `01_storefront_te.png` — Storefront in Telugu (`te-IN`)
- `02_storefront_en.png` — Storefront in English (`en-IN`)
- `03_cart_te.png` — Cart & Checkout Drawer in Telugu
- `04_orders_te.png` — Customer Orders & Invoice PDF action
- `05_account_te.png` — Customer Account with `preferred_language` selector
- `06_admin_te.png` — Admin Dashboard in Telugu
- `07_pos_te.png` — Counter POS with `"బియ్యం"` search, shared stock (`44 in stock`), and Telugu bill
- `08_mobile_360_te.png` & `09_tablet_768_te.png` — Responsive Telugu views
