# 04 — Database and Data Integrity Report

## 1. SQLite Database Inventory & Integrity (Read-Only Audit)

| Database | Path | Size (Bytes) | Last Modified | SHA-256 (Before & After Audit) | Tables | Explicit Indexes | `integrity_check` | `foreign_key_check` |
|---|---|---:|---|---|---:|---:|---|---|
| Production-intended | `backend/shopease.db` | `471,040` | `2026-12-09 17:48:47` | `E7CB35858C3105744A4421B5ED875DCE6BC6B8E3E09F064B7477AC00A3B0B50D` | `44` | `32` | `[('ok',)]` | `[]` |
| Staging | `backend/staging_shopease.db` | `565,248` | `2026-12-11 19:55:35` | `DFB871AD9FE9B1F2AFD22110AF8E63C4EB0B25488E27E90913ABAAFD30FFFCAF` | `46` | `37` | `[('ok',)]` | `[]` |

*(Both `-shm` (`32,768` bytes) and `-wal` (`0` bytes) files exist alongside both DBs; no write operations were performed.)*

## 2. Aggregate Record Counts & Consistency Checks (No PII)

- **`backend/shopease.db`:** `users=5`, `roles=6`, `permissions=52`, `categories=3`, `products=6`, `product_variants=6`, `delivery_areas=1`, `orders=1`, `order_items=1`, `payments=0`, `refunds=0`, `webhook_events=0`, `invoices=1`, `in_store_sales=0`, `stock_movements=0`, `store_settings=46`, `homepage_content=7`.
- **`backend/staging_shopease.db`:** `users=10`, `roles=6`, `permissions=57`, `categories=4`, `products=8`, `product_variants=10`, `delivery_areas=1`, `orders=12`, `order_items=12`, `payments=13`, `refunds=2`, `webhook_events=3`, `invoices=12`, `payment_receipts=5`, `document_sequences=4`, `in_store_sales=1`, `stock_movements=15`, `notifications=48`, `support_tickets=1`, `store_settings=51`.
- **Staging Orders 11 & 12 Preserved:** `[(11, 'SHP-105163BFF9', 65.0, 'pending', 'placed'), (12, 'SHP-A3A80501A4', 65.0, 'failed', 'placed')]`.
- **Structural Anomalies Check (Both DBs):** `neg_stock=0`, `invalid_qty=0`, `invalid_money_orders=0`, `invalid_money_payments=0`, `orphan_variants=0`, `orphan_order_items=0`.
- **Schema Drift Finding:** `backend/shopease.db` (`44` tables) is missing Phase 6.17 tables `payment_receipts` and `document_sequences` that exist in `staging_shopease.db` (`46` tables) and `database.py`.

## 3. Historical Hash Comparison

- `backend/shopease.db`: Hash `E7CB35858C310574...` is **100% identical** to Phase 7, Phase 8.6, and Phase 8.8 baselines.
- `backend/staging_shopease.db`: Hash `DFB871AD9FE9B1F2...` (`565,248` bytes) differs from Phase 8.8's `0d67956dc311bf8e...` (`524,288` bytes) and **matches** `backend/docs/local_server_recovery_report.md` (`dfb871ad9fe9b1f2...`), reflecting normal staging recovery activity on `2026-12-11`. Zero changes occurred during this audit.

## 4. Backup & Recovery Readiness

- **Existing Backups:** 18 timestamped `shopease_backup_*.db` files in `backend/` (2026-12-08 to 2026-12-09) and 1 in `backend/backups/shopease_backup_phase6_17_20261209_193639.db`.
- **Git Exclusion:** `.gitignore` excludes `*.db`, `*.db-wal`, `*.db-shm`, `*backup*`, and `backend/backups/`.
- **Production Backup Readiness:** Automated cloud backups/PITR are documented in Phase 8.8 plans (`phase8_step8_8_disaster_recovery_rollback_plan.md`) but not yet provisioned.
