import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REAL_DB = BACKEND_DIR / "shopease.db"


class Phase4MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="shopease_mig_")
        self.test_db = Path(self.tmp_dir) / "shopease_copy.db"
        # Copy real DB cleanly via SQLite backup API so WAL state is included safely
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

    def test_safe_migration_on_isolated_copy(self):
        # Capture BEFORE state from the isolated copy
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        before_products = [dict(r) for r in conn.execute("SELECT id,name,price,category,stock,is_active FROM products ORDER BY id")]
        before_categories = [dict(r) for r in conn.execute("SELECT id,name FROM categories ORDER BY id")]
        before_cart = [dict(r) for r in conn.execute("SELECT id,user_id,product_id,quantity FROM cart_items ORDER BY id")]
        before_order_items = [dict(r) for r in conn.execute("SELECT id,order_id,product_id,product_name,unit_price,quantity,line_total FROM order_items ORDER BY id")]
        before_orders_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        before_payments_count = conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
        conn.close()

        # Run migration twice to verify idempotency (items 11 & 12)
        self.db.init_db()
        self.db.init_db()

        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        # 1. All 6 existing products remain intact
        after_products = [dict(r) for r in conn.execute("SELECT id,name,price,category,stock,is_active FROM products ORDER BY id")]
        self.assertEqual(len(after_products), 6)
        self.assertEqual(after_products, before_products)

        # Verify new grocery columns exist on products
        prod_cols = {r["name"] for r in conn.execute("PRAGMA table_info(products)")}
        for col in ("brand", "image_url", "mrp", "unit", "sku"):
            self.assertIn(col, prod_cols)

        # 2. All 3 existing categories remain
        after_categories = [dict(r) for r in conn.execute("SELECT id,name FROM categories ORDER BY id")]
        self.assertEqual(len(after_categories), 3)
        self.assertEqual(after_categories, before_categories)

        # 3 & 4. Every existing product has exactly 1 default variant matching price & stock
        variants = [dict(r) for r in conn.execute("SELECT * FROM product_variants ORDER BY product_id")]
        self.assertEqual(len(variants), 6)
        for prod in before_products:
            p_vars = [v for v in variants if v["product_id"] == prod["id"]]
            self.assertEqual(len(p_vars), 1)
            v = p_vars[0]
            self.assertEqual(v["price"], prod["price"])
            self.assertEqual(v["stock"], prod["stock"])
            self.assertEqual(v["is_active"], prod["is_active"])
            self.assertEqual(v["is_default"], 1)
            self.assertIsNone(v["sku"])
            self.assertIsNone(v["mrp"])

        # 5. Existing cart rows remain and are mapped to default variants
        after_cart = [dict(r) for r in conn.execute("SELECT id,user_id,product_id,variant_id,quantity FROM cart_items ORDER BY id")]
        self.assertEqual(len(after_cart), len(before_cart))
        for b_row, a_row in zip(before_cart, after_cart):
            self.assertEqual((a_row["id"], a_row["user_id"], a_row["product_id"], a_row["quantity"]),
                             (b_row["id"], b_row["user_id"], b_row["product_id"], b_row["quantity"]))
            self.assertIsNotNone(a_row["variant_id"])
            expected_vid = [v["id"] for v in variants if v["product_id"] == b_row["product_id"]][0]
            self.assertEqual(a_row["variant_id"], expected_vid)

        # 6. Historical order items and prices remain unchanged
        after_order_items = [dict(r) for r in conn.execute(
            "SELECT id,order_id,product_id,product_name,unit_price,quantity,line_total FROM order_items ORDER BY id"
        )]
        self.assertEqual(after_order_items, before_order_items)
        oi_cols = {r["name"] for r in conn.execute("PRAGMA table_info(order_items)")}
        self.assertIn("variant_id", oi_cols)
        self.assertIn("variant_label", oi_cols)

        # 7. Existing orders and payments remain unchanged
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0], before_orders_count)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0], before_payments_count)

        # 8. A customer can have two different variants of one product in cart
        cur = conn.execute(
            "INSERT INTO product_variants(product_id,sku,variant_name,unit,mrp,price,stock,is_default) VALUES(?,?,?,?,?,?,?,?)",
            (1, "SKU-TEST-5KG", "5 kg", "kg", 399.0, 350.0, 10, 0)
        )
        second_vid = cur.lastrowid
        # User 2 already has product 1's default variant in cart; add the 2nd variant
        conn.execute(
            "INSERT INTO cart_items(user_id,product_id,variant_id,quantity) VALUES(?,?,?,?)",
            (2, 1, second_vid, 1)
        )
        u2_p1_rows = conn.execute("SELECT COUNT(*) FROM cart_items WHERE user_id=2 AND product_id=1").fetchone()[0]
        self.assertEqual(u2_p1_rows, 2)

        # 9. Duplicate variant SKUs are rejected
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO product_variants(product_id,sku,variant_name,unit,mrp,price,stock) VALUES(?,?,?,?,?,?,?)",
                (1, "SKU-TEST-5KG", "10 kg", "kg", 750.0, 680.0, 5)
            )

        # 10. Foreign keys and indexes are valid
        fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
        self.assertEqual(fk_issues, [])
        indexes = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertIn("idx_variants_product", indexes)
        self.assertIn("idx_cart_user", indexes)
        self.assertIn("idx_cart_user_product_variant", indexes)

        conn.close()

        # 12. Existing helper still works
        self.assertEqual(len(self.db.get_all_products()), 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
