# Phase 8, Step 8.7 — PostgreSQL Live Test Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Overall Live PostgreSQL Status:** **NOT RUN — ENVIRONMENT OR APPROVAL PENDING**

> Per Phase 8.7 strict reporting discipline: **0** live PostgreSQL tests ran, **4** gated live PostgreSQL tests across the test suites were explicitly **SKIPPED**, and **no skipped test is counted as passed**.

---

## 1. Status of Phase E Live Test Categories

| Category | Test Items | Execution Status | Blocker |
|---|---|---|---|
| **Connection & Adapter** | Connect/disconnect, pool startup/shutdown, reuse, URL masking, invalid URL rejection, `current_database()` check | **NOT RUN — ENVIRONMENT OR APPROVAL PENDING** (URL masking & invalid URL checks verified offline) | Gates A, B, D, E |
| **SQL Compatibility** | Live PG `?` -> `%s`, `RETURNING id`, `ON CONFLICT`, `LOWER()`, `ILIKE`, IST `AT TIME ZONE`, `NUMERIC(12,2)`, `SMALLINT` flags | **NOT RUN — ENVIRONMENT OR APPROVAL PENDING** | Gates A, B, D, E |
| **Transaction Safety** | Live commit, rollback, `SAVEPOINT`, constraint violations (`23505`, `23503`, `23514`), connection reuse post-rollback | **NOT RUN — ENVIRONMENT OR APPROVAL PENDING** | Gates A, B, D, E |
| **Concurrency** | Simultaneous last-unit checkout, concurrent POS sale, duplicate `sale_reference`, duplicate `webhook_events`, `document_sequences`, discount `max_uses`, outbox `SKIP LOCKED` | **NOT RUN — ENVIRONMENT OR APPROVAL PENDING** | Gates A, B, D, E |
| **Synthetic Business Workflows** | Product/variant, cart/checkout, cancel/restore, POS + audit, invoice/receipt numbers, notifications outbox, discounts/loyalty, RBAC | **NOT RUN — ENVIRONMENT OR APPROVAL PENDING** | Gates A, B, D, E |
| **Live Synthetic Migration Rehearsal** | End-to-end SQLite -> disposable PG transfer + `setval()` + live reconciliation (`Step87LiveMigrationRehearsalTests`) | **SKIPPED (`NOT RUN`)** | Gates A, B, D, E |

---

## 2. Gated Test Methods Explicitly Skipped (`4` Total)

1. `Step85LivePostgresConnectionTests.test_01_live_connection_pool_and_health` — **Skipped**
2. `Step85LivePostgresConnectionTests.test_02_transactions_savepoints_placeholders_and_locks` — **Skipped**
3. `Step85LivePostgresSchemaAndSmokeTests.test_01_initialize_verify_schema_and_synthetic_smoke_flow` — **Skipped**
4. `Step87LiveMigrationRehearsalTests.test_01_live_synthetic_migration_rehearsal_and_reconciliation` — **Skipped**

*(Zero Razorpay API calls or external Email/SMS/WhatsApp notifications were triggered.)*
