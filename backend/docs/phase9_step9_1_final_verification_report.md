# Phase 9, Step 9.1 — Final Verification Report

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Date:** 2026-12-28  
**Git Baseline:** Branch `main`, Commit `5cfcf74` (uncommitted Phase 8 & Phase 9.1 changes preserved)

---

## 1. Backend Automated Test Results (Isolated Temp SQLite DBs)

All backend tests were executed against isolated temporary SQLite databases via `SHOPEASE_DB_PATH` in separate processes:

| Test Suite | Passed | Failed | Skipped | Duration |
|---|---:|---:|---:|---:|
| `tests.test_phase9_multilingual` | 6 | 0 | 0 | 2.227s |
| `tests.test_step6_12_notifications` | 6 | 0 | 0 | 15.450s |
| `tests.test_step6_17_invoices_receipts` | 4 | 0 | 0 | 15.334s |
| `tests.test_step7_9_security_hardening` | 5 | 0 | 0 | 15.936s |
| `tests.test_step8_5_postgres_schema.Step85PostgresSchemaStaticTests` | 6 | 0 | 1 (Live PG) | — |
| `tests.test_step8_7_migration_rehearsal.Step87MigrationRehearsalOfflineTests` | 6 | 0 | 0 | — |
| `tests.test_step8_8_reconciliation.Step88SyntheticReconciliationTests` | 5 | 0 | 1 (Live PG) | 0.278s |
| **Total** | **38** | **0** | **2** | — |

### `tests.test_phase9_multilingual` Coverage
1. `test_01_i18n_locale_negotiation_and_nfc`: `X-Language`, `Accept-Language`, `user_preferred`, default `en-IN` backward compatibility, Unicode NFC search normalization, `t_msg`.
2. `test_02_profile_preferred_language_update_and_validation`: `PUT /api/users/me/profile` persists `te-IN` / `en-IN` and rejects unsupported locales (`422`).
3. `test_03_telugu_content_crud_and_unicode_search`: Admin `*_te` CRUD for categories, products (`/api/admin/products` POST & PUT), delivery areas, and Telugu Unicode search in `GET /api/products?search=...`.
4. `test_04_notification_template_translations_resolution`: Verifies >= 22 seeded `te-IN` notification templates and recipient-language resolution for `te-IN` vs `en-IN` users.
5. `test_05_telugu_and_english_pdf_generation`: Multi-page (`35`-item) Telugu and English invoice PDFs start with `%PDF-1.4`, exceed 15 KB, and embed `NotoSansTelugu`.
6. `test_06_additive_sqlite_migration_idempotency`: Repeated `database.init_db()` runs cleanly without errors.

---

## 2. Frontend Verification Results

- **Locale JSON Parity (`frontend/src/i18n/locales/{te-IN,en-IN}/*.json`):**
  - `8` namespaces, `332` keys per locale, **`[]` parity diffs (100% key parity)**.
- **Linter (`npm.cmd run lint` / `oxlint`):**
  - **0 errors**, 37 warnings (37 files, 104 rules, 412ms).
- **Production Build (`VITE_API_BASE_URL="https://api.example.invalid" npx.cmd vite build --mode production`):**
  - **Exit code 0**, `67` modules transformed, built in `357ms`.
  - Output: `dist/index.html` (`0.50 kB`), `dist/assets/index-d6XIHXgs.css` (`20.70 kB`), `dist/assets/index-DYulkMSd.js` (`638.15 kB`).

---

## 3. PDF Visual Rendering Verification & Limitation

- **Verified programmatically:** `fpdf2==2.9.0` + `uharfbuzz==0.57.0` with SIL-OFL `NotoSans` and `NotoSansTelugu` TTF fonts produce valid `%PDF-1.4` multi-page Telugu & English documents with `NotoSansTelugu` font embedding.
- **Visual rasterization limitation:** No local PDF rasterizer (`pypdfium2`, `fitz` / PyMuPDF, or `pdf2image`) is installed in `backend\.venv`. Pixel-level visual inspection of rendered PDF pages was therefore **not executed** and should be checked manually in a PDF viewer or browser during Phase 9.2 UI/E2E testing.

---

## 4. Protected Resource & Git Integrity Verification

| Resource | SHA-256 / Status | Result |
|---|---|---|
| `backend/shopease.db` | `E7CB35858C3105744A4421B5ED875DCE6BC6B8E3E09F064B7477AC00A3B0B50D` | `integrity: ok`, `fk: 0` (Unchanged) |
| `backend/staging_shopease.db` | `DFB871AD9FE9B1F2AFD22110AF8E63C4EB0B25488E27E90913ABAAFD30FFFCAF` | `integrity: ok`, `fk: 0` (Unchanged) |
| Staging Orders 11 & 12 | `(11, 'SHP-105163BFF9', 'placed', 'pending', 65.0)`, `(12, 'SHP-A3A80501A4', 'placed', 'failed', 65.0)` | Preserved |
| `backend/requirements.txt` | `9E368D066F275E5796BD1FBA0AF41249655283CE4C950C6305D42EB6E0C3799F` | Gate 9A pins intact |
| `git diff --check` | Exit code `0` | Clean |

---

## 5. Proposed Separate Disposable Phase 9 Live PostgreSQL Execution Plan

The Phase 8 `shopease_disposable_test` PostgreSQL database was **not** modified or reset during Phase 9.1. To verify the new Phase 9.1 PostgreSQL schema (`users.preferred_language`, `notification_template_translations`, `*_te` columns) and 48-table migration order live, request separate approval to:

1. Reset only the disposable test database (`shopease_disposable_test`) as `shopease_test_user` after verifying `current_database()`, `current_user`, `inet_server_addr()`, and `inet_server_port()`.
2. Run `Step85LivePostgresSchemaAndSmokeTests` (`backend/postgresql/schema.sql` + `seed_reference_data.sql`).
3. Run `Step87LiveMigrationRehearsalTests` and `Step88SyntheticReconciliationTests.test_06_live_postgres_19_entity_reconciliation` against a newly generated synthetic SQLite database containing Telugu `*_te` records and `notification_template_translations`.
4. Verify all 48 PostgreSQL tables (`47` app tables + `schema_migrations`) and UTF-8 Telugu round-trip parity.
