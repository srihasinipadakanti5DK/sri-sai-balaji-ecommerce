# Phase 8, Step 8.8 — Synthetic Migration Reconciliation Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Test Suite:** [test_step8_8_reconciliation.py](file:///C:/Users/sudha/ShopEase/backend/tests/test_step8_8_reconciliation.py)

---

## 1. Scope of Synthetic Fixture Database

Constructed an isolated temporary SQLite fixture database (`SHOPEASE_ENV=test`) containing representative synthetic rows across all **19** required business entities:
- Users (`1` customer + `1` admin), `1` category, `1` product, `1` product variant, `1` delivery address, `1` cart item, `1` discount (`FEST10`) + redemption, `4` online orders (`delivered+paid`, `COD pending`, `cancelled+refunded`, `Razorpay failed`), order items, `4` payments, `1` refund (`succeeded`), `1` webhook event (`evt_syn_88_1`), `1` invoice (`INV-SHP-2026-27-000001`), `2` payment receipts, `1` document sequence, `1` POS sale + item + POS receipt, `8` stock movements covering all 6 movement types, `1` loyalty ledger earn entry, `1` notification + outbox item, `1` support ticket + message, and updated `store_settings`.

---

## 2. Offline Verification vs. Live PostgreSQL Transfer Status

| Reconciliation Item | Offline Verification (Synthetic SQLite Fixture) | Live PostgreSQL Target Comparison |
|---|---|---|
| 19-entity plan & non-empty table counts (`26` populated tables verified) | **Verified** (`test_01`) | **NOT RUN** (Gates A–E pending) |
| Protected `shopease.db` / `staging_shopease.db` source refusal | **Verified** (`test_step8_7` `test_01`) | N/A |
| Dependency ordering & exact `Decimal` serialization | **Verified** (`test_step8_7` `test_03`, `test_06`) | **NOT RUN** |
| Inventory opening + additions - deductions == closing check | **Verified** (`test_02`, `test_03`) | **NOT RUN** |
| Financial / payment / refund / revenue `Decimal` reconciliation | **Verified** (`test_04`, `test_05`) | **NOT RUN** |
| Historical invoice snapshot immutability after price change | **Verified** (`test_04`) | **NOT RUN** |
| End-to-end live transfer (`migrate_sqlite_to_postgres.py` -> `shopease_disposable_test`) | N/A | **SKIPPED (`NOT RUN` — Gates A–E pending)** (`test_06`) |

---

## 3. Sample Source-vs-Target Status Template (Populated Upon Live Execution)

| Metric | Synthetic Source Value | Disposable PG Target Value | Difference | Status |
|---|---:|---:|---:|---|
| Application tables (`46`) row parity | Verified (`test_01`) | *Pending Gate E* | — | **NOT RUN** |
| `orders.total` (`Decimal`) | `290.00` (all 4 orders incl. cancelled) / `230.00` active | *Pending Gate E* | — | **NOT RUN** |
| `payments.amount` (`Decimal`) | `290.00` | *Pending Gate E* | — | **NOT RUN** |
| `refunds.amount` (`Decimal`) | `60.00` | *Pending Gate E* | — | **NOT RUN** |
| `in_store_sales.total_amount` (`Decimal`) | `180.00` | *Pending Gate E* | — | **NOT RUN** |
| `invoices.grand_total_snapshot` (`Decimal`) | `110.00` | *Pending Gate E* | — | **NOT RUN** |
| `SUM(product_variants.stock)` | `15` | *Pending Gate E* | — | **NOT RUN** |
| `SUM(loyalty_ledger.points_change)` | `10` | *Pending Gate E* | — | **NOT RUN** |
