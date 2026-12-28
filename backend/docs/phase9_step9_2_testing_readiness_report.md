# Phase 9, Step 9.2 — Testing Readiness and Environment Report

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Date:** 2026-12-28  
**Git Baseline:** Branch `main`, Commit `5cfcf74` (uncommitted Phase 8 & Phase 9 changes preserved)

---

## 1. Existing Evidence & Step 8.8 Reconciliation Clarification

- **Step 9.1 Verified Evidence Preserved:** `fpdf2==2.9.0` + `uharfbuzz==0.57.0`, SIL-OFL Noto Sans & Noto Sans Telugu fonts, `332` keys/locale across `8` namespaces, `38` passing isolated SQLite/static tests, `7` passing live PostgreSQL tests on `shopease_phase9_disposable_test`, and `7` visually inspected PDF samples.
- **Step 8.8 Reconciliation Clarification:** During Step 9.1, `Step87LiveMigrationRehearsalTests` executed `migrate_sqlite_to_postgres.run_disposable_migration_rehearsal(...)` against `shopease_phase9_disposable_test` (with `reconciliation["matched"] == True`), and `Step88SyntheticReconciliationTests.test_01..05` passed offline. `Step88.test_06_live_postgres_19_entity_reconciliation` was not run separately after `Step87` because only one reset was authorized on `shopease_phase9_disposable_test`. Both `shopease_disposable_test` (Phase 8) and `shopease_phase9_disposable_test` (Phase 9) remain preserved and untouched during Step 9.2.

---

## 2. Protected Resource Baselines

| Resource | Expected / Verified SHA-256 | Integrity & FK Check |
|---|---|---|
| `backend/shopease.db` | `E7CB35858C3105744A4421B5ED875DCE6BC6B8E3E09F064B7477AC00A3B0B50D` | `integrity: ok`, `fk: 0` |
| `backend/staging_shopease.db` | `DFB871AD9FE9B1F2AFD22110AF8E63C4EB0B25488E27E90913ABAAFD30FFFCAF` | `integrity: ok`, `fk: 0`, orders 11 & 12 preserved |
| `backend/requirements.txt` | `9E368D066F275E5796BD1FBA0AF41249655283CE4C950C6305D42EB6E0C3799F` | Unchanged by QA Playwright install |

---

## 3. Isolated Step 9.2 Synthetic Environment & Browser Tooling

- **Isolated SQLite DB:** `scratch/phase9_2_synthetic_test.db` (`540,672` B at init; synthetic users, categories, products with Telugu/English/missing-Telugu variants, delivery areas, discount `SYN10`, loyalty ledger, support ticket `TKT-SYN-001`, Telugu notification).
- **Loopback Test Servers (stopped after testing):**
  - Backend: `uvicorn main:app --host 127.0.0.1 --port 18000` (`SHOPEASE_ENV=test`, `SHOPEASE_DB_ENGINE=sqlite`, `RAZORPAY_MODE=test`, no PG credentials inherited).
  - Frontend: `npx.cmd vite --host 127.0.0.1 --port 15173 --strictPort` (`VITE_API_BASE_URL=http://127.0.0.1:18000`).
- **Browser Tooling Recovery (Option B Approved):**
  - Initial `chrome_devtools` MCP attempt was blocked (`DevToolsActivePort` ENOENT in default Chrome profile).
  - User approved **Option B — Isolated Playwright Testing**: installed `playwright==1.66.1` + `greenlet==3.5.6` into `scratch/.qa_playwright_venv` (`pip check`: no broken requirements) and `Chrome for Testing 161.0.8219.4 (chromium v1260)` into `scratch/.qa_playwright_browsers`. Personal Chrome profile, `backend/.venv`, and `requirements.txt` were untouched.
