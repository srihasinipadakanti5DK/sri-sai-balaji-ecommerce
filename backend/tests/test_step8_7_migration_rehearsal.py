from decimal import Decimal
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

BACKEND_DIR = Path(__file__).resolve().parents[1]
PG_DIR = BACKEND_DIR / "postgresql"
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(PG_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

TEMP_DB = Path(tempfile.gettempdir()) / f"shopease_step8_7_rehearsal_{os.getpid()}.db"
os.environ["SHOPEASE_ENV"] = "test"
os.environ["SHOPEASE_DB_PATH"] = str(TEMP_DB)

import database  # noqa: E402
import migrate_sqlite_to_postgres as mig  # noqa: E402
import postgres_test_config as pg_cfg  # noqa: E402

database.DB_PATH = TEMP_DB


def _cleanup_temp_sqlite(db_path: Path) -> None:
    database.close_db_pool()
    for sfx in ("", "-wal", "-shm"):
        p = Path(str(db_path) + sfx)
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


def _create_synthetic_rehearsal_db(db_path: Path) -> Path:
    _cleanup_temp_sqlite(db_path)
    database.DB_PATH = db_path
    os.environ["SHOPEASE_DB_PATH"] = str(db_path)
    database.init_db()

    # Populate purely synthetic records in isolated temp SQLite DB
    with database.get_connection() as conn:
        conn.execute(
            "INSERT INTO users(id, name, email, password_hash, role, is_active) VALUES(101, 'Synthetic Buyer', 'syn_buyer@example.com', 'hash', 'customer', 1)"
        )
        conn.execute(
            "INSERT INTO users(id, name, email, password_hash, role, is_active) VALUES(102, 'Synthetic Staff', 'syn_staff@example.com', 'hash', 'admin', 1)"
        )
        conn.execute(
            "INSERT INTO products(id, name, description, price, category, stock, is_active) VALUES(201, 'Synthetic Rice', 'Test grain', 123.45, 'Grains', 10, 1)"
        )
        conn.execute(
            "INSERT INTO product_variants(id, product_id, sku, variant_name, unit, mrp, price, stock, is_default, is_active) "
            "VALUES(301, 201, 'SYN-RICE-1KG', '1 kg', 'kg', 130.00, 123.45, 9, 1, 1)"
        )
        conn.execute(
            "INSERT INTO orders(id, order_number, user_id, address_snapshot, subtotal, delivery_charge, tax, discount, total, payment_method, payment_status, order_status, fulfillment_type) "
            "VALUES(401, 'SHP-SYN-001', 101, 'Medak Town', 123.45, 0.00, 0.00, 0.00, 123.45, 'RAZORPAY', 'paid', 'delivered', 'home_delivery')"
        )
        conn.execute(
            "INSERT INTO payments(id, order_id, provider, provider_order_id, provider_payment_id, amount, currency, status, signature_verified) "
            "VALUES(501, 401, 'razorpay', 'order_syn_1', 'pay_syn_1', 123.45, 'INR', 'paid', 1)"
        )
        conn.execute(
            "INSERT INTO invoices(id, order_id, invoice_number, subtotal_snapshot, grand_total_snapshot) "
            "VALUES(601, 401, 'INV-SYN-0001', 123.45, 123.45)"
        )
        conn.execute(
            "INSERT INTO in_store_sales(id, sale_reference, payment_method, total_amount, created_by, customer_id, subtotal) "
            "VALUES(701, 'POS-SYN-001', 'CASH', 67.89, 102, 101, 67.89)"
        )
        conn.execute(
            "INSERT INTO loyalty_ledger(id, user_id, entry_type, points_change, rupee_value, order_id, reference_key, reason, created_by) "
            "VALUES(801, 101, 'earn', 15, 7.50, 401, 'earn:order:401', 'Synthetic reward', 102)"
        )
        conn.commit()
    return db_path


class Step87MigrationRehearsalOfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _create_synthetic_rehearsal_db(TEMP_DB)

    @classmethod
    def tearDownClass(cls):
        _cleanup_temp_sqlite(TEMP_DB)

    def test_01_refuses_protected_production_and_staging_databases(self):
        for bad in (
            BACKEND_DIR / "shopease.db",
            BACKEND_DIR / "staging_shopease.db",
            Path(tempfile.gettempdir()) / "shopease.db",
            Path(tempfile.gettempdir()) / "staging_shopease.db",
        ):
            with self.assertRaises(RuntimeError, msg=f"Must refuse protected DB: {bad}"):
                mig.validate_disposable_source_sqlite(bad)

    def test_02_refuses_missing_confirmation_and_mismatched_target_name(self):
        with self.assertRaises(RuntimeError):
            mig.run_disposable_migration_rehearsal(
                source_sqlite_path=TEMP_DB,
                target_pg_url="postgresql://u:p@localhost:5432/shopease_disposable_test",
                approved_db_name="shopease_disposable_test",
                confirm_disposable=False,
            )
        with self.assertRaises(RuntimeError):
            mig.run_disposable_migration_rehearsal(
                source_sqlite_path=TEMP_DB,
                target_pg_url="postgresql://u:p@localhost:5432/shopease_disposable_test",
                approved_db_name="some_other_test_db",
                confirm_disposable=True,
            )

    def test_03_table_order_covers_all_46_tables_in_valid_fk_dependency_order(self):
        conn = sqlite3.connect(TEMP_DB)
        sqlite_tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        self.assertEqual(len(mig.TABLE_MIGRATION_ORDER), 47)
        self.assertEqual(set(mig.TABLE_MIGRATION_ORDER), sqlite_tables)

        pos = {tbl: idx for idx, tbl in enumerate(mig.TABLE_MIGRATION_ORDER)}
        for tbl in mig.TABLE_MIGRATION_ORDER:
            fks = conn.execute(f'PRAGMA foreign_key_list("{tbl}")').fetchall()
            for fk in fks:
                parent = fk[2]
                if parent != tbl:
                    self.assertLess(
                        pos[parent],
                        pos[tbl],
                        msg=f"FK ordering bug: child '{tbl}' (pos {pos[tbl]}) appears before parent '{parent}' (pos {pos[parent]})",
                    )
        conn.close()

    def test_04_dry_run_plan_and_decimal_metrics_on_synthetic_db(self):
        plan = mig.build_migration_rehearsal_plan(TEMP_DB)
        self.assertEqual(plan["status"], "plan_ready")
        self.assertEqual(plan["table_count"], 47)
        self.assertEqual(plan["identity_sync_count"], 43)
        self.assertIn("pg_get_serial_sequence('orders', 'id')", "\n".join(plan["sequence_sync_sql"]))

        m = plan["baseline_metrics"]
        self.assertEqual(m["missing_tables"], [])
        self.assertEqual(m["monetary_sums"]["orders.total"], "123.45")
        self.assertEqual(m["monetary_sums"]["payments.amount"], "123.45")
        self.assertEqual(m["monetary_sums"]["invoices.grand_total_snapshot"], "123.45")
        self.assertEqual(m["monetary_sums"]["in_store_sales.total_amount"], "67.89")
        # 135 from init_db() default sample variants (25+18+40+30+22) + 9 synthetic variant
        self.assertEqual(m["stock_sum"], 144)
        self.assertEqual(m["loyalty_points_sum"], 15)
        self.assertEqual(m["order_status_dist"], {"delivered": 1})
        self.assertEqual(m["payment_status_dist"], {"paid": 1})

    def test_05_reconciliation_catches_counts_money_stock_and_status_mismatches(self):
        base = mig.collect_sqlite_reconciliation_metrics(TEMP_DB)
        same = mig.collect_sqlite_reconciliation_metrics(TEMP_DB)
        self.assertTrue(mig.reconcile_snapshots(base, same)["matched"])

        # Monetary drift check
        drifted = mig.collect_sqlite_reconciliation_metrics(TEMP_DB)
        drifted["monetary_sums"]["orders.total"] = "123.46"
        res_money = mig.reconcile_snapshots(base, drifted)
        self.assertFalse(res_money["matched"])
        self.assertIn("orders.total", res_money["monetary_mismatches"])

        # Stock drift check
        drifted_stock = mig.collect_sqlite_reconciliation_metrics(TEMP_DB)
        drifted_stock["stock_sum"] = 8
        res_stock = mig.reconcile_snapshots(base, drifted_stock)
        self.assertFalse(res_stock["matched"])
        self.assertFalse(res_stock["stock_match"])

        # Row count drift check
        drifted_cnt = mig.collect_sqlite_reconciliation_metrics(TEMP_DB)
        drifted_cnt["table_counts"]["orders"] = 0
        res_cnt = mig.reconcile_snapshots(base, drifted_cnt)
        self.assertFalse(res_cnt["matched"])
        self.assertIn("orders", res_cnt["count_mismatches"])

    def test_06_row_conversion_preserves_nulls_and_decimal_precision(self):
        converted = mig.convert_row_for_postgres(
            "orders",
            {"id": 1, "subtotal": 123.45, "discount": 0.0, "discount_id": None, "total": 123.45},
        )
        self.assertEqual(converted["subtotal"], Decimal("123.45"))
        self.assertEqual(converted["discount"], Decimal("0.00"))
        self.assertIsNone(converted["discount_id"])


@unittest.skipUnless(
    pg_cfg.is_live_postgres_authorized(),
    "Live PostgreSQL synthetic migration rehearsal skipped until Gates A-E are approved.",
)
class Step87LiveMigrationRehearsalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp_dir = tempfile.TemporaryDirectory(prefix="shopease_step8_7_live_")
        cls._live_db_path = Path(cls._tmp_dir.name) / "synthetic_rehearsal.db"
        try:
            _create_synthetic_rehearsal_db(cls._live_db_path)
        except Exception:
            _cleanup_temp_sqlite(cls._live_db_path)
            cls._tmp_dir.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            _cleanup_temp_sqlite(cls._live_db_path)
        finally:
            cls._tmp_dir.cleanup()

    def test_01_live_synthetic_migration_rehearsal_and_reconciliation(self):
        self.assertTrue(self._live_db_path.exists())
        target = pg_cfg.get_disposable_pg_target_from_env()
        res = mig.run_disposable_migration_rehearsal(
            source_sqlite_path=self._live_db_path,
            target_pg_url=target.raw_url,
            approved_db_name=target.database_name,
            confirm_disposable=True,
        )
        self.assertEqual(res["status"], "rehearsal_complete")
        self.assertTrue(res["reconciliation"]["matched"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
