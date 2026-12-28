# Phase 9, Step 9.1 — Gate 9B: Additive Database Localization Schema Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Date:** `2026-12-28`  
**Status:** **VERIFIED COMPLETE (Source & Isolated Schema Tests)**

## 1. Additive Schema Changes (`backend/database.py` & `backend/postgresql/schema.sql`)
- **`users`:** Added `preferred_language TEXT NOT NULL DEFAULT 'te-IN'` (preserving all existing accounts).
- **Nullable Telugu Content Columns (`*_te`, `NULL` falls back to English):**
  - `products`: `name_te`, `description_te`
  - `categories`: `name_te`, `description_te`
  - `delivery_areas`: `area_name_te`
  - `homepage_content`: `heading_te`, `subheading_te`, `description_te`, `primary_btn_text_te`, `secondary_btn_text_te`
  - `content_pages`: `title_te`, `content_te`
  - `faqs`: `question_te`, `answer_te`
- **`notification_template_translations`:** New table `(id, template_key, channel, language, subject, body, is_active, created_at, updated_at, UNIQUE(template_key, channel, language))` + `idx_notif_tpl_trans_lookup`, seeded idempotently with `te-IN` translations for `9` core `in_app` templates.

## 2. Migration & Parity Updates
- Added `"notification_template_translations"` to `TABLE_MIGRATION_ORDER` in `backend/postgresql/migrate_sqlite_to_postgres.py` (`47` application tables + `schema_migrations` = `48` PostgreSQL tables).
- Updated `Step85PostgresSchemaStaticTests` and `Step87MigrationRehearsalOfflineTests` table-count expectations (`46` -> `47` app tables, `42` -> `43` identity tables).
- **Verification:** `Step85PostgresSchemaStaticTests`, `Step87MigrationRehearsalOfflineTests`, and `Step88SyntheticReconciliationTests.test_01` passed **`13/13` (`0.501s`)** on isolated temp DBs.

## 3. Protected Databases
- Neither `backend/shopease.db` nor `backend/staging_shopease.db` was migrated or modified.
