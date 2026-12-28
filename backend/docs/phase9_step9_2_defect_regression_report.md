# Phase 9, Step 9.2 — Defect Register and Regression Results

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Date:** 2026-12-28

---

## 1. Defect Register (All 3 Discovered Defects Fixed & Retested)

| Defect ID | Workflow / File | Language | Severity | Root Cause | Correction | Retest Result |
|---|---|---|---|---|---|---|
| `DEF-9.2-01` | `frontend/src/i18n/index.js` (`translate`) | `te-IN` & `en-IN` | **Medium** | `translate()` only split on `.` (`indexOf(".")`), not `:`, causing `t("ns:key")` calls to return raw `keyPath` | Updated `translate()` to accept both `:` and `.` as namespace separators | **FIXED & PASSED** (`T01`–`T15`) |
| `DEF-9.2-02` | `frontend/src/components/CustomerAccountPage.jsx` | `te-IN` & `en-IN` | **High** | `preferred_language` existed in state and `PUT /api/users/me/profile`, but the `<select>` control was missing from the JSX Profile form | Added localized `preferred_language` `<select>` (`te-IN` / `en-IN`) and localized Profile labels | **FIXED & PASSED** (`T08`, `05_account_te.png`) |
| `DEF-9.2-03` | `frontend/src/components/AdminPOSPage.jsx` (`filteredProducts`) | `te-IN` | **High** | Client-side POS search filter only checked `p.name`, `p.brand`, `p.sku` and omitted `p.name_te` and `p.description_te` | Added NFC-normalized `p.name_te` and `p.description_te` matching in `filteredProducts` | **FIXED & PASSED** (`T13`, `07_pos_te.png`) |

---

## 2. Final Regression & Build Verification (Post-Fix)

### Backend Isolated Test Suites (`38 passed, 0 failed, 1 live-PG skipped`)
- `tests.test_phase9_multilingual`: **6 passed, 0 failed** (`4.544s`)
- `tests.test_step6_12_notifications`: **6 passed, 0 failed** (`19.167s`)
- `tests.test_step6_17_invoices_receipts`: **4 passed, 0 failed**
- `tests.test_step7_9_security_hardening`: **5 passed, 0 failed** (`18.445s`)
- `tests.test_step8_5_postgres_schema.Step85PostgresSchemaStaticTests` + `tests.test_step8_7_migration_rehearsal.Step87MigrationRehearsalOfflineTests` + `tests.test_step8_8_reconciliation.Step88SyntheticReconciliationTests`: **17 passed, 0 failed, 1 skipped** (`0.888s`)
- `py_compile` (`i18n.py`, `main.py`, `database.py`, `notifications.py`, `pdf_generator.py`, `db_adapter.py`): exit `0`
- `pip check` (`backend\.venv` & `scratch\.qa_playwright_venv`): `No broken requirements found.`

### Frontend & Protected Resource Verification
- `oxlint` (`npm.cmd run lint`): **0 errors, 34 pre-existing warnings** (`630ms`, 37 files)
- Production Vite build (`VITE_API_BASE_URL="https://api.example.invalid" npx.cmd vite build --mode production`): exit `0`
- `backend/shopease.db`: `E7CB35858C3105744A4421B5ED875DCE6BC6B8E3E09F064B7477AC00A3B0B50D` (`integrity: ok`, `fk: 0`)
- `backend/staging_shopease.db`: `DFB871AD9FE9B1F2AFD22110AF8E63C4EB0B25488E27E90913ABAAFD30FFFCAF` (`integrity: ok`, `fk: 0`, orders 11 & 12 preserved)
- `git diff --check`: exit `0` (`main` @ `5cfcf74`)
