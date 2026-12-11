import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import uvicorn

import database
import main


def _api(base_url, path, method="GET", body=None, token=None):
    raw = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{base_url}{path}", data=raw, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class Step610ReportsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_fd, cls.db_path = tempfile.mkstemp(prefix="shopease_reports_test_", suffix=".db")
        os.close(cls.tmp_fd)
        os.environ["SHOPEASE_DB_PATH"] = cls.db_path
        database.DB_PATH = cls.db_path
        assert "shopease.db" not in cls.db_path.lower()
        database.init_db()

        main.execute(
            "INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
            ("Admin", "adm_rep@ex.com", main.hash_password("Pass123!"), "9999900001", "admin"),
        )
        main.execute(
            "INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
            ("CustA", "ca_rep@ex.com", main.hash_password("Pass123!"), "9999900002", "customer"),
        )
        cls.adm_id = main.fetch_one("SELECT id FROM users WHERE email=?", ("adm_rep@ex.com",))["id"]
        cls.cust_id = main.fetch_one("SELECT id FROM users WHERE email=?", ("ca_rep@ex.com",))["id"]

        cls.prod_id = main.execute(
            "INSERT INTO products(name,brand,category,price,stock,is_active) VALUES(?,?,?,?,?,1)",
            ("Basmati Rice", "Royal", "Grains", 100.0, 50),
        )["lastrowid"]
        cls.var_id = main.execute(
            "INSERT INTO product_variants(product_id,sku,variant_name,unit,price,stock,is_default,is_active) VALUES(?,?,?,?,?,?,1,1)",
            (cls.prod_id, "RICE-1KG", "1 kg", "kg", 100.0, 50),
        )["lastrowid"]

        # Seed known historical online orders (all on 2026-12-09 UTC)
        def mk_order(num, pm, ps, os_st, total, qty=1):
            oid = main.execute(
                "INSERT INTO orders(order_number,user_id,address_snapshot,subtotal,delivery_charge,total,payment_method,payment_status,order_status,fulfillment_type,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (num, cls.cust_id, "{}", float(qty * 100), float(total - qty * 100), float(total), pm, ps, os_st, "home_delivery", "2026-12-09 06:00:00"),
            )["lastrowid"]
            main.execute(
                "INSERT INTO order_items(order_id,product_id,variant_id,product_name,variant_label,sku,unit_price,quantity,line_total) VALUES(?,?,?,?,?,?,?,?,?)",
                (oid, cls.prod_id, cls.var_id, "Basmati Rice", "1 kg", "RICE-1KG", 100.0, qty, float(qty * 100)),
            )
            return oid

        # 1. Paid Razorpay order: 200 (2 units)
        cls.o_rzp_paid = mk_order("ORD-RZP-PAID", "RAZORPAY", "paid", "delivered", 200.0, qty=2)
        # 2. Pending Razorpay order: 100 (1 unit) - valid order, not collected
        cls.o_rzp_pend = mk_order("ORD-RZP-PEND", "RAZORPAY", "pending", "placed", 100.0, qty=1)
        # 3. Failed Razorpay order: 100 (1 unit) - valid order, not collected
        cls.o_rzp_fail = mk_order("ORD-RZP-FAIL", "RAZORPAY", "failed", "placed", 100.0, qty=1)
        # 4. Cancelled COD order: 100 (excluded from valid sales & qty)
        cls.o_cod_canc = mk_order("ORD-COD-CANC", "COD", "pending", "cancelled", 100.0, qty=1)
        # 5. Pending COD order: 149 (100 + 49 delivery, valid order, pending COD)
        cls.o_cod_pend = mk_order("ORD-COD-PEND", "COD", "pending", "confirmed", 149.0, qty=1)
        # 6. Collected COD order: 149 (100 + 49 delivery, collected)
        cls.o_cod_paid = mk_order("ORD-COD-PAID", "COD", "paid", "delivered", 149.0, qty=1)
        # 7. Refunded Razorpay order: 100 collected, 100 succeeded refund (cancelled -> excluded from valid sales)
        cls.o_rzp_refd = mk_order("ORD-RZP-REFD", "RAZORPAY", "refunded", "cancelled", 100.0, qty=1)
        p_ref = main.execute(
            "INSERT INTO payments(order_id,provider,provider_order_id,provider_payment_id,amount,status,signature_verified) VALUES(?,?,?,?,?,?,1)",
            (cls.o_rzp_refd, "razorpay", "ro_1", "rp_1", 100.0, "paid"),
        )["lastrowid"]
        main.execute(
            "INSERT INTO refunds(order_id,payment_id,provider,provider_refund_id,amount,reason,status) VALUES(?,?,?,?,?,?,?)",
            (cls.o_rzp_refd, p_ref, "razorpay", "rf_1", 100.0, "Cancelled", "succeeded"),
        )
        # 8. Pending refund on paid cancelled order: 100 collected, 100 pending refund
        cls.o_rzp_rpend = mk_order("ORD-RZP-RPEND", "RAZORPAY", "refund_pending", "cancelled", 100.0, qty=1)

        # Physical counter sales: CASH 200 (2 units), UPI 100 (1 unit), CARD 100 (1 unit)
        for ref, pm, qty in [("POS-1", "CASH", 2), ("POS-2", "UPI", 1), ("POS-3", "CARD", 1)]:
            sid = main.execute(
                "INSERT INTO in_store_sales(sale_reference,payment_method,total_amount,customer_name,created_by,created_at) VALUES(?,?,?,?,?,?)",
                (ref, pm, float(qty * 100), "Walk-in", cls.adm_id, "2026-12-09 07:00:00"),
            )["lastrowid"]
            main.execute(
                "INSERT INTO in_store_sale_items(sale_id,product_id,variant_id,product_name,variant_label,sku,unit_price,quantity,line_total) VALUES(?,?,?,?,?,?,?,?,?)",
                (sid, cls.prod_id, cls.var_id, "Basmati Rice", "1 kg", "RICE-1KG", 100.0, qty, float(qty * 100)),
            )

        cls.port = 18022
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.srv = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=cls.port, log_level="error"))
        cls.thread = threading.Thread(target=cls.srv.run, daemon=True)
        cls.thread.start()
        time.sleep(1.5)

        _, adm_login = _api(cls.base_url, "/api/auth/login", "POST", {"email": "adm_rep@ex.com", "password": "Pass123!"})
        _, cust_login = _api(cls.base_url, "/api/auth/login", "POST", {"email": "ca_rep@ex.com", "password": "Pass123!"})
        cls.adm_tok = adm_login["access_token"]
        cls.cust_tok = cust_login["access_token"]

    @classmethod
    def tearDownClass(cls):
        cls.srv.should_exit = True
        cls.thread.join(timeout=5)
        import gc
        gc.collect()
        if os.path.exists(cls.db_path):
            try:
                os.remove(cls.db_path)
            except OSError:
                pass

    def test_01_authorization_and_date_validation(self):
        for ep in [
            "/api/admin/reports/summary",
            "/api/admin/reports/sales-trend",
            "/api/admin/reports/online-sales",
            "/api/admin/inventory/in-store-sales",
            "/api/admin/reports/product-sales",
            "/api/admin/reports/payment-breakdown",
        ]:
            self.assertEqual(_api(self.base_url, ep)[0], 401)
            self.assertEqual(_api(self.base_url, ep, token=self.cust_tok)[0], 403)
            self.assertEqual(_api(self.base_url, ep, token=self.adm_tok)[0], 200)

        self.assertEqual(_api(self.base_url, "/api/admin/reports/summary?start_date=bad-date", token=self.adm_tok)[0], 422)
        self.assertEqual(_api(self.base_url, "/api/admin/reports/summary?start_date=2026-12-10&end_date=2026-12-01", token=self.adm_tok)[0], 422)

    def test_02_financial_accuracy_and_channel_totals(self):
        st, res = _api(self.base_url, "/api/admin/reports/summary?start_date=2026-12-09&end_date=2026-12-09", token=self.adm_tok)
        self.assertEqual(st, 200)
        s = res["summary"]
        # Valid online orders: 5 (200 + 100 + 100 + 149 + 149 = 698.0), Cancelled: 3 (100+100+100 = 300.0)
        self.assertEqual(s["total_online_orders"], 8)
        self.assertEqual(s["valid_online_orders"], 5)
        self.assertEqual(s["cancelled_online_orders"], 3)
        self.assertEqual(s["online_sales_value"], 698.0)
        self.assertEqual(s["online_delivery_charges"], 98.0)
        self.assertEqual(s["cancelled_order_value"], 300.0)
        # Physical sales: 3 (200 + 100 + 100 = 400.0)
        self.assertEqual(s["total_physical_sales"], 3)
        self.assertEqual(s["physical_sales_value"], 400.0)
        self.assertEqual(s["total_combined_sales_value"], 1098.0)
        # Collected: online paid(200) + cod paid(149) + rzp_refd(100) + rzp_rpend(100) = 549.0; POS = 400.0 -> 949.0
        self.assertEqual(s["online_collected"], 549.0)
        self.assertEqual(s["actual_amount_collected"], 949.0)
        self.assertEqual(s["pending_cod_amount"], 149.0)
        self.assertEqual(s["pending_online_amount"], 100.0)
        self.assertEqual(s["failed_payment_amount"], 100.0)
        self.assertEqual(s["successful_refunds"], 100.0)
        self.assertEqual(s["pending_refunds"], 100.0)
        self.assertEqual(s["net_collected_revenue"], 849.0)

    def test_03_pos_history_product_aggregation_and_immutability(self):
        # Change current variant price -> historical report values must NOT change
        main.execute("UPDATE product_variants SET price=999.0 WHERE id=?", (self.var_id,))

        st, pos = _api(self.base_url, "/api/admin/inventory/in-store-sales?start_date=2026-12-09&end_date=2026-12-09", token=self.adm_tok)
        self.assertEqual(st, 200)
        self.assertEqual(pos["total"], 3)
        st_d, det = _api(self.base_url, f"/api/admin/inventory/in-store-sales/{pos['sales'][0]['id']}", token=self.adm_tok)
        self.assertEqual(st_d, 200)
        self.assertEqual(len(det["items"]), 1)

        st_p, prod = _api(self.base_url, "/api/admin/reports/product-sales?start_date=2026-12-09&end_date=2026-12-09", token=self.adm_tok)
        self.assertEqual(st_p, 200)
        row = prod["products"][0]
        # Online non-cancelled qty: 2+1+1+1+1 = 6; POS qty: 2+1+1 = 4 -> Combined: 10, Sales Value: 1000.0
        self.assertEqual(row["online_quantity"], 6)
        self.assertEqual(row["physical_quantity"], 4)
        self.assertEqual(row["combined_quantity"], 10)
        self.assertEqual(row["sales_value"], 1000.0)
        self.assertEqual(row["current_stock"], 50)

        st_t, tr = _api(self.base_url, "/api/admin/reports/sales-trend?start_date=2026-12-09&end_date=2026-12-09", token=self.adm_tok)
        self.assertEqual(st_t, 200)
        self.assertEqual(tr["trend"][0]["combined_sales"], 1098.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
