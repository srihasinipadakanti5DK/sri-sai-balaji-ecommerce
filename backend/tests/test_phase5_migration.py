import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REAL_DB = BACKEND_DIR / "shopease.db"


class Phase5MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="shopease_p5_mig_")
        self.test_db = Path(self.tmp_dir) / "shopease_copy.db"
        src = sqlite3.connect(REAL_DB)
        dst = sqlite3.connect(self.test_db)
        src.backup(dst)
        dst.close()
        src.close()

        os.environ["SHOPEASE_DB_PATH"] = str(self.test_db)
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))
        if "database" in sys.modules:
            del sys.modules["database"]
        import database  # noqa: E402
        self.db = database

    def tearDown(self):
        os.environ.pop("SHOPEASE_DB_PATH", None)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_phase5_shared_inventory_migration(self):
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        before_products = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id")]
        before_variants = [dict(r) for r in conn.execute("SELECT * FROM product_variants ORDER BY id")]
        before_cart = [dict(r) for r in conn.execute("SELECT * FROM cart_items ORDER BY id")]
        before_orders = [dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY id")]
        before_order_items = [dict(r) for r in conn.execute("SELECT * FROM order_items ORDER BY id")]
        before_payments = [dict(r) for r in conn.execute("SELECT * FROM payments ORDER BY id")]
        conn.close()

        # 13. Run migration twice to verify idempotency
        self.db.init_db()
        self.db.init_db()

        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        # 1 & 2. Existing products and variants & stock unchanged; 6. All existing variants get threshold 5
        after_products = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id")]
        self.assertEqual(after_products, before_products)

        after_variants = [dict(r) for r in conn.execute("SELECT * FROM product_variants ORDER BY id")]
        self.assertEqual(len(after_variants), len(before_variants))
        for bv, av in zip(before_variants, after_variants):
            self.assertEqual(av["stock"], bv["stock"])
            self.assertEqual(av["price"], bv["price"])
            self.assertEqual(av["low_stock_threshold"], 5)

        # 3, 4, 5. Carts, orders, order_items, payments intact
        self.assertEqual([dict(r) for r in conn.execute("SELECT * FROM cart_items ORDER BY id")], before_cart)
        self.assertEqual([dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY id")], before_orders)
        self.assertEqual([dict(r) for r in conn.execute("SELECT * FROM order_items ORDER BY id")], before_order_items)
        self.assertEqual([dict(r) for r in conn.execute("SELECT * FROM payments ORDER BY id")], before_payments)

        # No fake historical movement or in-store sale rows created
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM in_store_sales").fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM in_store_sale_items").fetchone()[0], 0)

        # 7 & 8. Negative threshold rejected, zero threshold allowed
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE product_variants SET low_stock_threshold=-1 WHERE id=1")
        conn.execute("UPDATE product_variants SET low_stock_threshold=0 WHERE id=1")
        self.assertEqual(conn.execute("SELECT low_stock_threshold FROM product_variants WHERE id=1").fetchone()[0], 0)

        # 9. Invalid product/variant foreign keys rejected
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason)
                VALUES(999999, 1, 'restock', 5, 0, 5, 'Bad FK')
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason)
                VALUES(1, 999999, 'restock', 5, 0, 5, 'Bad FK')
            """)

        # 10. Stock movement constraints (zero change, negative stock, invalid type)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason)
                VALUES(1, 1, 'restock', 0, 10, 10, 'Zero change')
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason)
                VALUES(1, 1, 'adjustment', -5, 2, -3, 'Negative after')
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason)
                VALUES(1, 1, 'invalid_type', 1, 10, 11, 'Bad type')
            """)

        # Insert valid movement & verify 12. Historical movement references cannot be cascade-deleted
        conn.execute("""
            INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason,created_by)
            VALUES(1, 1, 'restock', 5, 25, 30, 'Supplier delivery', 1)
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM product_variants WHERE id=1")
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM products WHERE id=1")

        # 11. Duplicate sale_reference rejected & ON DELETE RESTRICT protects sale items
        cur = conn.execute("""
            INSERT INTO in_store_sales(sale_reference,payment_method,total_amount,created_by)
            VALUES('POS-REF-001', 'CASH', 100.0, 1)
        """)
        sale_id = cur.lastrowid
        conn.execute("""
            INSERT INTO in_store_sale_items(sale_id,product_id,variant_id,product_name,variant_label,unit_price,quantity,line_total)
            VALUES(?, 1, 1, 'Wireless Headphones', 'Standard', 79.99, 1, 79.99)
        """, (sale_id,))
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM in_store_sales WHERE id=?", (sale_id,))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM in_store_sale_items WHERE sale_id=?", (sale_id,)).fetchone()[0], 1)

        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO in_store_sales(sale_reference,payment_method,total_amount,created_by)
                VALUES('POS-REF-001', 'UPI', 100.0, 1)
            """)

        # 14. PRAGMA foreign_key_check returns no violations & source columns/index exist
        sm_cols = {r["name"] for r in conn.execute("PRAGMA table_info(stock_movements)")}
        self.assertIn("source_type", sm_cols)
        self.assertIn("source_reference", sm_cols)
        indexes = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertIn("idx_stock_movements_source", indexes)
        self.assertIn("idx_stock_movements_return_ref", indexes)
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
