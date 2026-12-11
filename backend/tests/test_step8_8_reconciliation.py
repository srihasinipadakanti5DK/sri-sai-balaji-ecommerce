import os
from pathlib import Path
import sys
import tempfile
import unittest

BACKEND_DIR = Path(__file__).resolve().parents[1]
PG_DIR = BACKEND_DIR / "postgresql"
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(PG_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

TEMP_DB = Path(tempfile.gettempdir()) / f"shopease_step8_8_{os.getpid()}.db"
os.environ["SHOPEASE_ENV"] = "test"
os.environ["SHOPEASE_DB_PATH"] = str(TEMP_DB)

import database  # noqa: E402
import migrate_sqlite_to_postgres as mig  # noqa: E402
import postgres_test_config as pg_cfg  # noqa: E402

database.DB_PATH = TEMP_DB


class Step88SyntheticReconciliationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for sfx in ("", "-wal", "-shm"):
            p = Path(str(TEMP_DB) + sfx)
            if p.exists():
                p.unlink()
        database.DB_PATH = TEMP_DB
        database.init_db()

        with database.get_connection() as conn:
            # Remove default init_db demo products so variant stock arithmetic starts cleanly at 0
            conn.execute("DELETE FROM product_variants")
            conn.execute("DELETE FROM products")
            conn.execute("DELETE FROM categories")

            # 1-2. Customer & Admin users
            conn.execute(
                "INSERT INTO users(id, name, email, password_hash, phone, role, is_active) "
                "VALUES(1, 'Synth Customer', 'cust88@example.com', 'hash', '9000000001', 'customer', 1)"
            )
            conn.execute(
                "INSERT INTO users(id, name, email, password_hash, phone, role, is_active) "
                "VALUES(2, 'Synth Admin', 'admin88@example.com', 'hash', '9000000002', 'admin', 1)"
            )
            # 3-4. Category, Product & Variant
            conn.execute("INSERT INTO categories(id, name, description) VALUES(1, 'Grains', 'Staple grains')")
            conn.execute(
                "INSERT INTO products(id, name, description, price, category, stock, is_active) "
                "VALUES(10, 'Sona Masoori Rice', 'Aged rice', 60.00, 'Grains', 0, 1)"
            )
            conn.execute(
                "INSERT INTO product_variants(id, product_id, sku, variant_name, unit, mrp, price, stock, is_default, is_active) "
                "VALUES(100, 10, 'SMR-1KG', '1 kg', 'kg', 65.00, 60.00, 15, 1, 1)"
            )
            # 5-6. Delivery address & Cart item
            conn.execute(
                "INSERT INTO addresses(id, user_id, full_name, phone, line1, city, state, postal_code, country, is_default) "
                "VALUES(1, 1, 'Synth Customer', '9000000001', 'Main Road', 'Medak', 'Telangana', '502110', 'India', 1)"
            )
            conn.execute(
                "INSERT INTO cart_items(id, user_id, product_id, variant_id, quantity) VALUES(1, 1, 10, 100, 1)"
            )
            # 15. Discount
            conn.execute(
                "INSERT INTO discounts(id, name, code, discount_category, discount_type, discount_value, is_active, created_by) "
                "VALUES(1, 'Festival 10', 'FEST10', 'bill_offer', 'fixed', 10.00, 1, 2)"
            )
            # 7-8. Online orders & items:
            # Order 1: Razorpay paid delivered (2 units * 60 - 10 discount = 110.00)
            conn.execute(
                "INSERT INTO orders(id, order_number, user_id, address_snapshot, subtotal, delivery_charge, tax, discount, total, "
                "payment_method, payment_status, order_status, fulfillment_type, discount_id, discount_name) "
                "VALUES(1, 'SHP-88-001', 1, 'Medak', 120.00, 0.00, 0.00, 10.00, 110.00, 'RAZORPAY', 'paid', 'delivered', 'home_delivery', 1, 'Festival 10')"
            )
            conn.execute(
                "INSERT INTO order_items(id, order_id, product_id, product_name, unit_price, quantity, line_total, variant_id, variant_label, sku) "
                "VALUES(1, 1, 10, 'Sona Masoori Rice', 60.00, 2, 120.00, 100, '1 kg', 'SMR-1KG')"
            )
            # Order 2: COD pending placed (1 unit * 60 = 60.00)
            conn.execute(
                "INSERT INTO orders(id, order_number, user_id, address_snapshot, subtotal, delivery_charge, tax, discount, total, "
                "payment_method, payment_status, order_status, fulfillment_type) "
                "VALUES(2, 'SHP-88-002', 1, 'Medak', 60.00, 0.00, 0.00, 0.00, 60.00, 'COD', 'pending', 'placed', 'store_pickup')"
            )
            conn.execute(
                "INSERT INTO order_items(id, order_id, product_id, product_name, unit_price, quantity, line_total, variant_id, variant_label, sku) "
                "VALUES(2, 2, 10, 'Sona Masoori Rice', 60.00, 1, 60.00, 100, '1 kg', 'SMR-1KG')"
            )
            # Order 3: Razorpay paid then cancelled & refunded (1 unit * 60 = 60.00)
            conn.execute(
                "INSERT INTO orders(id, order_number, user_id, address_snapshot, subtotal, delivery_charge, tax, discount, total, "
                "payment_method, payment_status, order_status, fulfillment_type) "
                "VALUES(3, 'SHP-88-003', 1, 'Medak', 60.00, 0.00, 0.00, 0.00, 60.00, 'RAZORPAY', 'refunded', 'cancelled', 'home_delivery')"
            )
            conn.execute(
                "INSERT INTO order_items(id, order_id, product_id, product_name, unit_price, quantity, line_total, variant_id, variant_label, sku) "
                "VALUES(3, 3, 10, 'Sona Masoori Rice', 60.00, 1, 60.00, 100, '1 kg', 'SMR-1KG')"
            )
            # Order 4: Failed Razorpay unpaid placed order (not cancelled yet, NOT paid; 0 qty item not counted? No, failed payment with no paid status!)
            conn.execute(
                "INSERT INTO orders(id, order_number, user_id, address_snapshot, subtotal, delivery_charge, tax, discount, total, "
                "payment_method, payment_status, order_status, fulfillment_type) "
                "VALUES(4, 'SHP-88-004', 1, 'Medak', 60.00, 0.00, 0.00, 0.00, 60.00, 'RAZORPAY', 'failed', 'placed', 'home_delivery')"
            )
            # 9-10. Payments & Refunds & Webhook event
            conn.execute(
                "INSERT INTO payments(id, order_id, provider, provider_order_id, provider_payment_id, amount, currency, status, signature_verified) "
                "VALUES(1, 1, 'razorpay', 'ord_rp_1', 'pay_rp_1', 110.00, 'INR', 'paid', 1)"
            )
            conn.execute(
                "INSERT INTO payments(id, order_id, provider, amount, currency, status, signature_verified) "
                "VALUES(2, 2, 'cod', 60.00, 'INR', 'pending', 0)"
            )
            conn.execute(
                "INSERT INTO payments(id, order_id, provider, provider_order_id, provider_payment_id, amount, currency, status, signature_verified) "
                "VALUES(3, 3, 'razorpay', 'ord_rp_3', 'pay_rp_3', 60.00, 'INR', 'paid', 1)"
            )
            conn.execute(
                "INSERT INTO payments(id, order_id, provider, provider_order_id, amount, currency, status, signature_verified, failure_reason) "
                "VALUES(4, 4, 'razorpay', 'ord_rp_4', 60.00, 'INR', 'failed', 0, 'User aborted')"
            )
            conn.execute(
                "INSERT INTO refunds(id, order_id, payment_id, provider, provider_refund_id, amount, reason, status) "
                "VALUES(1, 3, 3, 'razorpay', 'rfnd_rp_3', 60.00, 'Order cancelled', 'succeeded')"
            )
            conn.execute(
                "INSERT INTO webhook_events(id, provider, event_id, event_type, payload_hash) "
                "VALUES(1, 'razorpay', 'evt_syn_88_1', 'payment.captured', 'abc123')"
            )
            # 11-12. Invoice & Payment Receipts & Document Sequences
            conn.execute(
                "INSERT INTO document_sequences(doc_key, financial_year, last_seq) VALUES('online_invoice', '2026-27', 1)"
            )
            conn.execute(
                "INSERT INTO invoices(id, order_id, invoice_number, subtotal_snapshot, discount_snapshot, grand_total_snapshot) "
                "VALUES(1, 1, 'INV-SHP-2026-27-000001', 120.00, 10.00, 110.00)"
            )
            conn.execute(
                "INSERT INTO payment_receipts(id, receipt_number, receipt_type, order_id, payment_id, user_id, amount, payment_method, provider_reference) "
                "VALUES(1, 'PAY-2026-27-000001', 'online_payment', 1, 1, 1, 110.00, 'RAZORPAY', 'pay_rp_1')"
            )
            conn.execute(
                "INSERT INTO payment_receipts(id, receipt_number, receipt_type, order_id, refund_id, user_id, amount, payment_method, provider_reference) "
                "VALUES(2, 'REF-2026-27-000001', 'refund_confirmation', 3, 1, 1, 60.00, 'RAZORPAY', 'rfnd_rp_3')"
            )
            # 14. Physical POS Sale & item & receipt (3 units * 60 = 180.00)
            conn.execute(
                "INSERT INTO in_store_sales(id, sale_reference, payment_method, total_amount, created_by, customer_id, subtotal, discount_amount) "
                "VALUES(1, 'POS-88-001', 'UPI', 180.00, 2, 1, 180.00, 0.00)"
            )
            conn.execute(
                "INSERT INTO in_store_sale_items(id, sale_id, product_id, variant_id, product_name, variant_label, sku, unit_price, quantity, line_total) "
                "VALUES(1, 1, 10, 100, 'Sona Masoori Rice', '1 kg', 'SMR-1KG', 60.00, 3, 180.00)"
            )
            conn.execute(
                "INSERT INTO pos_receipts(id, in_store_sale_id, receipt_number, business_name_snapshot) "
                "VALUES(1, 1, 'RCP-000001', 'Sri Sai Balaji Kirana and General Stores')"
            )
            conn.execute(
                "INSERT INTO discount_redemptions(id, discount_id, user_id, order_id, channel, discount_amount, discount_name_snapshot) "
                "VALUES(1, 1, 1, 1, 'online', 10.00, 'Festival 10')"
            )
            # 13. Full stock_movements chain starting 0 -> closing 15:
            # +20 restock (20), -2 online_sale ord1 (18), -1 online_sale ord2 (17),
            # -1 online_sale ord3 (16), +1 online_cancellation ord3 (17), -3 in_store_sale (14),
            # -1 adjustment (13), +2 return (15)
            # Wait: let's match +1 return (14) and stock=14 so return=1! Wait: order 4 had 0 items; let's check sum!
            # 0 + 20 - 2 - 1 - 1 + 1 - 3 - 1 + 2 = 15 (matches stock=15!)
            # Order items sum for variant 100 = 2 + 1 + 1 = 4; online_sale sum = 2 + 1 + 1 = 4!
            # POS items sum for variant 100 = 3; in_store_sale sum = 3!
            mvs = [
                (1, 10, 100, "restock", 20, 0, 20, "Opening restock", "PO-1", None, None),
                (2, 10, 100, "online_sale", -2, 20, 18, "Order 1", "SHP-88-001", "online_order", "SHP-88-001"),
                (3, 10, 100, "online_sale", -1, 18, 17, "Order 2", "SHP-88-002", "online_order", "SHP-88-002"),
                (4, 10, 100, "online_sale", -1, 17, 16, "Order 3", "SHP-88-003", "online_order", "SHP-88-003"),
                (5, 10, 100, "online_cancellation", 1, 16, 17, "Order 3 cancel", "SHP-88-003", "online_order", "SHP-88-003"),
                (6, 10, 100, "in_store_sale", -3, 17, 14, "POS 1", "POS-88-001", "in_store_sale", "POS-88-001"),
                (7, 10, 100, "adjustment", -1, 14, 13, "Damaged bag", "ADJ-1", None, None),
                (8, 10, 100, "return", 2, 13, 15, "Customer return", "RET-88-1", "return", "RET-88-1"),
            ]
            for mv in mvs:
                conn.execute(
                    "INSERT INTO stock_movements(id, product_id, variant_id, movement_type, quantity_change, stock_before, stock_after, "
                    "reason, reference_id, source_type, source_reference, created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,2)",
                    mv,
                )
            # 16. Loyalty ledger
            conn.execute(
                "INSERT INTO loyalty_ledger(id, user_id, entry_type, points_change, rupee_value, order_id, reference_key, reason, created_by) "
                "VALUES(1, 1, 'earn', 10, 5.00, 1, 'earn:order:1', 'Delivered order points', 2)"
            )
            # 17. Notification & Outbox
            conn.execute(
                "INSERT INTO notifications(id, user_id, notification_type, category, title, message, idempotency_key) "
                "VALUES(1, 1, 'order_placed', 'transactional', 'Placed', 'Order placed', 'notif:88:1')"
            )
            conn.execute(
                "INSERT INTO notification_outbox(id, notification_id, user_id, channel, category, event_type, recipient, payload, status, idempotency_key) "
                "VALUES(1, 1, 1, 'in_app', 'transactional', 'order_placed', 'user:1', '{}', 'sent', 'out:88:1')"
            )
            # 18. Support ticket & message
            conn.execute(
                "INSERT INTO support_tickets(id, ticket_number, user_id, order_id, category, subject, description) "
                "VALUES(1, 'TKT-88-001', 1, 1, 'order_issue', 'Delivery timing', 'Please confirm evening slot')"
            )
            conn.execute(
                "INSERT INTO support_ticket_messages(id, ticket_id, sender_user_id, message, is_internal_note) "
                "VALUES(1, 1, 1, 'Any update?', 0)"
            )
            # 19. Store setting updated
            conn.execute(
                "UPDATE store_settings SET setting_value='9876543210' WHERE setting_key='contact_phone'"
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        database.close_db_pool()
        for sfx in ("", "-wal", "-shm"):
            p = Path(str(TEMP_DB) + sfx)
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

    def test_01_19_entity_plan_and_unique_constraints(self):
        plan = mig.build_migration_rehearsal_plan(TEMP_DB)
        counts = plan["baseline_metrics"]["table_counts"]
        for tbl in (
            "users", "categories", "products", "product_variants", "addresses", "cart_items",
            "orders", "order_items", "payments", "refunds", "webhook_events", "invoices",
            "payment_receipts", "document_sequences", "stock_movements", "in_store_sales",
            "in_store_sale_items", "pos_receipts", "discounts", "discount_redemptions",
            "loyalty_ledger", "notifications", "notification_outbox", "support_tickets",
            "support_ticket_messages", "store_settings",
        ):
            self.assertGreaterEqual(counts[tbl], 1, msg=f"Expected fixture rows in {tbl}")

    def test_02_inventory_reconciliation_all_movement_types(self):
        rec = mig.compute_variant_inventory_reconciliation(TEMP_DB, opening_stocks={100: 0})
        self.assertTrue(rec["balanced"], msg=f"Inventory mismatches: {rec['mismatches']}")
        self.assertTrue(rec["online_qty_match"])
        self.assertTrue(rec["pos_qty_match"])
        v = rec["variants"][100]
        self.assertEqual(v["opening_stock"], 0)
        self.assertEqual(v["restocks"], 20)
        self.assertEqual(v["online_sales"], 4)
        self.assertEqual(v["cancellations"], 1)
        self.assertEqual(v["pos_sales"], 3)
        self.assertEqual(v["adjustments"], -1)
        self.assertEqual(v["returns"], 2)
        self.assertEqual(v["additions"], 23)
        self.assertEqual(v["deductions"], 8)
        self.assertEqual(v["expected_closing"], 15)
        self.assertEqual(v["actual_closing"], 15)

    def test_03_inventory_reconciliation_catches_unrecorded_stock_drift(self):
        # Copy TEMP_DB into a scratch copy and inject stock drift without touching TEMP_DB
        drift_db = Path(tempfile.gettempdir()) / f"shopease_step8_8_drift_{os.getpid()}.db"
        try:
            drift_db.write_bytes(TEMP_DB.read_bytes())
            import sqlite3
            c = sqlite3.connect(drift_db)
            c.execute("UPDATE product_variants SET stock = 12 WHERE id = 100")
            c.commit()
            c.close()
            rec = mig.compute_variant_inventory_reconciliation(drift_db)
            self.assertFalse(rec["balanced"])
            self.assertTrue(any("expected_closing=15 != actual_closing=12" in m for m in rec["mismatches"]))
        finally:
            if drift_db.exists():
                drift_db.unlink()

    def test_04_financial_and_revenue_reconciliation_exact_decimal(self):
        fin = mig.compute_payment_and_revenue_reconciliation(TEMP_DB)
        self.assertTrue(fin["reconciled"], msg=f"Financial mismatches: {fin['mismatches']}")
        # Online non-cancelled sales: Order 1 (110.00) + Order 2 (60.00) + Order 4 (60.00) = 230.00
        self.assertEqual(fin["online_sales"], "230.00")
        self.assertEqual(fin["online_discounts"], "10.00")
        # Online collected includes paid Order 1 (110.00) + refunded Order 3 (60.00) = 170.00
        # Failed Order 4 (60.00) and COD pending Order 2 (60.00) MUST NOT be counted as collected!
        self.assertEqual(fin["online_collected"], "170.00")
        self.assertEqual(fin["pending_cod"], "60.00")
        self.assertEqual(fin["failed_payments_amount"], "60.00")
        self.assertEqual(fin["successful_refunds"], "60.00")
        self.assertEqual(fin["pos_sales"], "180.00")
        self.assertEqual(fin["gross_combined_sales"], "410.00")
        # Actual collected = online_collected (170.00) + pos_sales (180.00) = 350.00
        self.assertEqual(fin["actual_collected_revenue"], "350.00")
        # Net collected = actual_collected (350.00) - successful_refunds (60.00) = 290.00
        self.assertEqual(fin["net_collected_revenue"], "290.00")

        # Historical invoice snapshot immutability check despite changing current product price
        with database.get_connection() as conn:
            conn.execute("UPDATE product_variants SET price = 999.00 WHERE id = 100")
            inv = conn.execute("SELECT grand_total_snapshot FROM invoices WHERE id = 1").fetchone()
            self.assertEqual(f"{mig._to_decimal(inv['grand_total_snapshot'])}", "110.00")
            conn.rollback()

    def test_05_payment_reconciliation_catches_order_marked_paid_without_payment(self):
        bad_db = Path(tempfile.gettempdir()) / f"shopease_step8_8_paybad_{os.getpid()}.db"
        try:
            bad_db.write_bytes(TEMP_DB.read_bytes())
            import sqlite3
            c = sqlite3.connect(bad_db)
            c.execute("UPDATE orders SET payment_status='paid' WHERE id=4")
            c.commit()
            c.close()
            fin = mig.compute_payment_and_revenue_reconciliation(bad_db)
            self.assertFalse(fin["reconciled"])
            self.assertTrue(any("SHP-88-004" in m for m in fin["mismatches"]))
        finally:
            if bad_db.exists():
                bad_db.unlink()

    @unittest.skipUnless(
        pg_cfg.is_live_postgres_authorized(),
        "Live PostgreSQL synthetic 19-entity migration reconciliation skipped until Gates A-E are approved.",
    )
    def test_06_live_postgres_19_entity_reconciliation(self):
        target = pg_cfg.get_disposable_pg_target_from_env()
        res = mig.run_disposable_migration_rehearsal(
            source_sqlite_path=TEMP_DB,
            target_pg_url=target.raw_url,
            approved_db_name=target.database_name,
            confirm_disposable=True,
        )
        self.assertTrue(res["reconciliation"]["matched"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
