# Phase 9, Step 9.1 — Live PostgreSQL Verification Report

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Date:** 2026-12-28  
**Target Database:** `shopease_phase9_disposable_test` (`127.0.0.1:5432`, PostgreSQL `17.12`, SCRAM-SHA-256)  
**Restricted Role:** `shopease_test_user` (Owner of `shopease_phase9_disposable_test`; `PUBLIC` access revoked)  
**Preserved Phase 8 DB:** `shopease_disposable_test` (untouched)

---

## 1. Environment & Provisioning Verification

- **Server version:** `17.12`, **listen_addresses:** `127.0.0.1` (loopback-only).
- **Provisioning:** Created `shopease_phase9_disposable_test` with `OWNER = shopease_test_user`, `ENCODING = 'UTF8'`, `REVOKE ALL ON DATABASE shopease_phase9_disposable_test FROM PUBLIC` after collision check.
- **Role permissions:** Least-privileged (`LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS`). No privileges were expanded.
- **Authentication:** Local Tkinter utility (`phase9_pg_gui_runner.py`, outside Git repo) with masked passwords and process-scoped `SHOPEASE_PG_DISPOSABLE_TEST_URL`, `SHOPEASE_PG_LIVE_TESTS_APPROVED=true`, `SHOPEASE_ENV=test`, `RAZORPAY_MODE=test`.

---

## 2. Schema & Reference Seed Verification

- **Table count:** **48** total tables in `public` (`47` application tables matching `TABLE_MIGRATION_ORDER` + `1` `schema_migrations`).
- **Multilingual columns verified:**
  - `users.preferred_language`
  - `products`: `name_te`, `description_te`
  - `categories`: `name_te`, `description_te`
  - `delivery_areas`: `area_name_te`
  - `homepage_content`: `heading_te`, `subheading_te`, `description_te`, `primary_btn_text_te`, `secondary_btn_text_te`
  - `content_pages`: `title_te`, `content_te`
  - `faqs`: `question_te`, `answer_te`
  - `notification_template_translations`
- **Root-cause fix applied during verification:** `backend/postgresql/seed_reference_data.sql` was missing the 22 `te-IN` `notification_template_translations` rows; added all 22 `in_app` Telugu templates with `ON CONFLICT (template_key, channel, language) DO NOTHING` matching `backend/database.py` verbatim.

---

## 3. Live PostgreSQL Test Matrix (7/7 Passed, 0 Failed, 0 Skipped)

| Suite / Test | Result | Duration | Notes |
|---|---|---|---|
| `Step85LivePostgresSchemaAndSmokeTests.test_01` | **PASS** | 0.197s | 48-table schema + reference seeds + 22 `te-IN` templates |
| `Phase9LivePostgresTests.test_01_live_adapter_identity_savepoint_and_rollback` | **PASS** | 0.480s | Verified `current_database()`, `current_user`, `127.0.0.1:5432`, savepoint & rollback |
| `Phase9LivePostgresTests.test_02_connection_pool_bounded_concurrency` | **PASS** | (in suite) | Verified BOTH direct `psycopg_pool.ConnectionPool` (4 workers) AND `db_adapter.init_pool` / `open_connection` / `close_pool` |
| `Phase9LivePostgresTests.test_03_updated_48_table_schema_and_multilingual_columns` | **PASS** | (in suite) | Verified all 48 tables, `*_te` columns, and 22 `te-IN` templates |
| `Phase9LivePostgresTests.test_04_telugu_unicode_roundtrip_all_entities` | **PASS** | (in suite) | `ROLLBACK`-isolated Telugu UTF-8 round-trip across `users`, `products`, `delivery_areas`, `faqs` |
| `Phase9LivePostgresTests.test_05_pre_phase9_sqlite_additive_migration_check` | **PASS** | (in suite) | Pre-Phase-9 SQLite DB upgraded cleanly with `preferred_language = 'te-IN'` |
| `Step87LiveMigrationRehearsalTests.test_01` | **PASS** | 0.449s | Full 47-table synthetic SQLite-to-PostgreSQL migration + reconciliation |

---

## 4. Authorized Disposable Database Reset (Count = 1)

- **Root cause of earlier `UniqueViolation` (`notification_templates_pkey (id=1)`):** `Step85LivePostgresSchemaAndSmokeTests` seeds `seed_reference_data.sql` (`notification_templates` `id=1..22`), whereas `Step87LiveMigrationRehearsalTests` inserts all 47 application tables from a synthetic SQLite source into an empty 48-table schema.
- **Preflight verified:** `db=shopease_phase9_disposable_test`, `user=shopease_test_user`, `addr=127.0.0.1/32:5432`, `owner=shopease_test_user`, `public` tables = `set(TABLE_MIGRATION_ORDER) | {'schema_migrations'}`.
- **Execution:** **1** atomic `TRUNCATE TABLE public.<t1>, ..., public.<t47> RESTART IDENTITY` (no `CASCADE`, FK constraints intact, `schema_migrations` excluded and preserved at `1` row).
- **Post-reset verification:** All 47 application tables confirmed at `0` rows before `Step87LiveMigrationRehearsalTests`.

---

## 5. Post-Migration Multilingual Verification & Remaining Limitations

- Post-`Step87` inspection of `shopease_phase9_disposable_test` confirmed `notification_template_translations (te-IN) = 22` and `users.preferred_language = ['te-IN']`.
- **Limitation:** `Step88SyntheticReconciliationTests.test_06_live_postgres_19_entity_reconciliation` was not run after `Step87LiveMigrationRehearsalTests` because only 1 reset was authorized and `Step88.test_06` also calls `run_disposable_migration_rehearsal` against an empty DB; however, `Step87LiveMigrationRehearsalTests` already executed `run_disposable_migration_rehearsal` with full `reconciliation["matched"] == True`, and `Step88.test_01..05` passed offline.
- **Note on Python 3.14:** `psycopg_pool` logs a benign `PythonFinalizationError: cannot join thread at interpreter shutdown` in `__del__` during process exit when `ConnectionPool` instances are garbage-collected at shutdown; all explicit `pool.close()` calls succeeded.
