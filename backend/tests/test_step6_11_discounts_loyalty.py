import gc
import hashlib
import hmac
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


def _api(base_url, path, method="GET", body=None, token=None, headers=None):
    raw = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = {}
    if body is not None:
        hdrs["Content-Type"] = "application/json"
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(f"{base_url}{path}", data=raw, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class Step611DiscountsLoyaltyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_fd, cls.db_path = tempfile.mkstemp(prefix="shopease_disc_audit_", suffix=".db")
        os.close(cls.tmp_fd)
        os.environ["SHOPEASE_DB_PATH"] = cls.db_path
        os.environ["RAZORPAY_KEY_ID"] = "rzp_test_mockkey123"
        os.environ["RAZORPAY_KEY_SECRET"] = "mock_razorpay_secret_xyz"
        os.environ["RAZORPAY_WEBHOOK_SECRET"] = "mock_webhook_secret_abc"
        os.environ["RAZORPAY_MODE"] = "test"
        database.DB_PATH = cls.db_path
        assert "shopease.db" not in cls.db_path.lower()
        database.init_db()

        cls.gw_counter = 0

        def mock_rp(path, method="POST", payload=None):
            cls.gw_counter += 1
            if path == "orders":
                return {"id": f"order_mock_{cls.gw_counter}", "amount": payload["amount"], "currency": "INR", "status": "created"}
            if "/refund" in path:
                return {"id": f"rfnd_mock_{cls.gw_counter}", "status": "processed", "amount": payload["amount"]}
            raise RuntimeError(path)

        main.razorpay_request = mock_rp

        main.execute(
            "INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
            ("Admin", "adm_d@ex.com", main.hash_password("Pass123!"), "9999900001", "admin"),
        )
        main.execute(
            "INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
            ("CustA", "ca_d@ex.com", main.hash_password("Pass123!"), "9999900002", "customer"),
        )
        main.execute(
            "INSERT INTO users(name,email,password_hash,phone,role) VALUES(?,?,?,?,?)",
            ("CustB", "cb_d@ex.com", main.hash_password("Pass123!"), "9999900003", "customer"),
        )
        cls.adm_id = main.fetch_one("SELECT id FROM users WHERE email=?", ("adm_d@ex.com",))["id"]
        cls.ca_id = main.fetch_one("SELECT id FROM users WHERE email=?", ("ca_d@ex.com",))["id"]
        cls.cb_id = main.fetch_one("SELECT id FROM users WHERE email=?", ("cb_d@ex.com",))["id"]

        cls.p1 = main.execute(
            "INSERT INTO products(name,category,price,stock,is_active) VALUES(?,?,?,?,1)",
            ("Rice", "Grains", 200.0, 200),
        )["lastrowid"]
        cls.v1 = main.execute(
            "INSERT INTO product_variants(product_id,sku,variant_name,unit,price,stock,is_default,is_active) VALUES(?,?,?,?,?,?,1,1)",
            (cls.p1, "R-2KG", "2 kg", "pack", 200.0, 200),
        )["lastrowid"]

        cls.p2 = main.execute(
            "INSERT INTO products(name,category,price,stock,is_active) VALUES(?,?,?,?,1)",
            ("Sugar", "Grains", 50.0, 200),
        )["lastrowid"]
        cls.v2 = main.execute(
            "INSERT INTO product_variants(product_id,sku,variant_name,unit,price,stock,is_default,is_active) VALUES(?,?,?,?,?,?,1,1)",
            (cls.p2, "S-1KG", "1 kg", "pack", 50.0, 200),
        )["lastrowid"]

        cls.port = 18023
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.srv = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=cls.port, log_level="error"))
        cls.thread = threading.Thread(target=cls.srv.run, daemon=True)
        cls.thread.start()
        time.sleep(1.5)

        cls.adm_tok = _api(cls.base_url, "/api/auth/login", "POST", {"email": "adm_d@ex.com", "password": "Pass123!"})[1]["access_token"]
        cls.ca_tok = _api(cls.base_url, "/api/auth/login", "POST", {"email": "ca_d@ex.com", "password": "Pass123!"})[1]["access_token"]
        cls.cb_tok = _api(cls.base_url, "/api/auth/login", "POST", {"email": "cb_d@ex.com", "password": "Pass123!"})[1]["access_token"]

    @classmethod
    def tearDownClass(cls):
        cls.srv.should_exit = True
        cls.thread.join(timeout=5)
        gc.collect()
        if os.path.exists(cls.db_path):
            try:
                os.remove(cls.db_path)
            except OSError:
                pass

    def test_01_admin_crud_edit_and_authorization(self):
        self.assertEqual(_api(self.base_url, "/api/admin/discounts")[0], 401)
        self.assertEqual(_api(self.base_url, "/api/admin/discounts", token=self.ca_tok)[0], 403)
        self.assertEqual(_api(self.base_url, "/api/admin/loyalty/settings", token=self.ca_tok)[0], 403)
        self.assertEqual(_api(self.base_url, f"/api/admin/loyalty/customers/{self.ca_id}", token=self.cb_tok)[0], 403)

        # Invalid percentage > 100, mismatched product/variant, invalid dates
        self.assertEqual(
            _api(self.base_url, "/api/admin/discounts", "POST",
                 {"name": "BadPct", "discount_category": "bill_offer", "discount_type": "percentage", "discount_value": 150},
                 token=self.adm_tok)[0],
            422,
        )
        self.assertEqual(
            _api(self.base_url, "/api/admin/discounts", "POST",
                 {"name": "BadTarget", "discount_category": "product_offer", "product_id": self.p1, "variant_id": self.v2, "discount_type": "fixed", "discount_value": 10},
                 token=self.adm_tok)[0],
            404,
        )

        st, cr = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "Editable Offer", "code": "EDIT10", "discount_category": "bill_offer", "discount_type": "fixed", "discount_value": 10, "channel": "both"},
            token=self.adm_tok,
        )
        self.assertEqual(st, 201)
        did = cr["discount"]["id"]

        # Edit offer
        st_u, upd = _api(
            self.base_url, f"/api/admin/discounts/{did}", "PUT",
            {"name": "Edited Offer", "code": "EDIT15", "discount_category": "bill_offer", "discount_type": "fixed", "discount_value": 15, "channel": "both", "is_active": True},
            token=self.adm_tok,
        )
        self.assertEqual(st_u, 200)
        self.assertEqual(upd["discount"]["discount_value"], 15.0)

        # Deactivate blocks use
        _api(self.base_url, f"/api/admin/discounts/{did}/status", "PUT", {"is_active": False}, token=self.adm_tok)
        _api(self.base_url, "/api/cart", "DELETE", token=self.ca_tok)
        _api(self.base_url, "/api/cart/items", "POST", {"product_id": self.p1, "variant_id": self.v1, "quantity": 1}, token=self.ca_tok)
        self.assertEqual(
            _api(self.base_url, "/api/orders/checkout", "POST", {"payment_method": "COD", "fulfillment_type": "store_pickup", "discount_id": did}, token=self.ca_tok)[0],
            409,
        )

    def test_02_customer_privacy_and_available_offers(self):
        st, cr = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "Private A", "code": "PRIVA", "discount_category": "customer_bill", "customer_id": self.ca_id, "discount_type": "percentage", "discount_value": 10, "max_discount_amount": 15.0, "channel": "both"},
            token=self.adm_tok,
        )
        self.assertEqual(st, 201)
        did = cr["discount"]["id"]

        # Cust A sees it, Cust B does not
        av_a = _api(self.base_url, "/api/discounts/available", token=self.ca_tok)[1]["discounts"]
        av_b = _api(self.base_url, "/api/discounts/available", token=self.cb_tok)[1]["discounts"]
        self.assertTrue(any(d["id"] == did for d in av_a))
        self.assertFalse(any(d["id"] == did for d in av_b))

        # Cust B cannot use Cust A's offer
        _api(self.base_url, "/api/cart", "DELETE", token=self.cb_tok)
        _api(self.base_url, "/api/cart/items", "POST", {"product_id": self.p1, "variant_id": self.v1, "quantity": 1}, token=self.cb_tok)
        self.assertEqual(
            _api(self.base_url, "/api/orders/checkout", "POST", {"payment_method": "COD", "fulfillment_type": "store_pickup", "discount_code": "PRIVA"}, token=self.cb_tok)[0],
            403,
        )

        # Cust A gets capped at 15.0 (10% of 200 = 20 -> capped to 15)
        _api(self.base_url, "/api/cart", "DELETE", token=self.ca_tok)
        _api(self.base_url, "/api/cart/items", "POST", {"product_id": self.p1, "variant_id": self.v1, "quantity": 1}, token=self.ca_tok)
        st_a, res_a = _api(self.base_url, "/api/orders/checkout", "POST", {"payment_method": "COD", "fulfillment_type": "store_pickup", "discount_id": did}, token=self.ca_tok)
        self.assertEqual(st_a, 201)
        self.assertEqual(res_a["order"]["discount"], 15.0)
        self.assertEqual(res_a["order"]["total"], 185.0)

    def test_03_channel_date_and_product_variant_rules(self):
        # Online-only offer rejected on POS; expired offer rejected
        _, onl = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "OnlineOnly", "discount_category": "bill_offer", "discount_type": "fixed", "discount_value": 25, "channel": "online"},
            token=self.adm_tok,
        )
        self.assertEqual(
            _api(self.base_url, "/api/admin/inventory/in-store-sale", "POST",
                 {"sale_reference": "POS-ONL-ONLY", "payment_method": "CASH", "discount_id": onl["discount"]["id"], "items": [{"variant_id": self.v1, "quantity": 1}]},
                 token=self.adm_tok)[0],
            409,
        )

        _, exp = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "Expired", "discount_category": "bill_offer", "discount_type": "fixed", "discount_value": 10, "end_date": "2020-01-01", "channel": "both"},
            token=self.adm_tok,
        )
        self.assertEqual(
            _api(self.base_url, "/api/admin/inventory/in-store-sale", "POST",
                 {"sale_reference": "POS-EXP", "payment_method": "CASH", "discount_id": exp["discount"]["id"], "items": [{"variant_id": self.v1, "quantity": 1}]},
                 token=self.adm_tok)[0],
            409,
        )

        # Product/variant offer capped at bill subtotal (fixed 500 on 50 item -> discount 50, total 0)
        _, prod_off = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "SugarFree", "discount_category": "product_offer", "product_id": self.p2, "variant_id": self.v2, "discount_type": "fixed", "discount_value": 500, "channel": "pos"},
            token=self.adm_tok,
        )
        st_pos, res_pos = _api(
            self.base_url, "/api/admin/inventory/in-store-sale", "POST",
            {"sale_reference": "POS-ZERO-CAP", "payment_method": "CASH", "discount_id": prod_off["discount"]["id"], "items": [{"variant_id": self.v2, "quantity": 1}]},
            token=self.adm_tok,
        )
        self.assertEqual(st_pos, 201)
        self.assertEqual(res_pos["sale"]["discount_amount"], 50.0)
        self.assertEqual(res_pos["sale"]["total_amount"], 0.0)

    def test_04_concurrent_usage_limit_race(self):
        _, cr = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "SingleUseRace", "discount_category": "bill_offer", "discount_type": "fixed", "discount_value": 20, "max_uses": 1, "channel": "pos"},
            token=self.adm_tok,
        )
        did = cr["discount"]["id"]
        results = []

        def fire(ref):
            st, _ = _api(
                self.base_url, "/api/admin/inventory/in-store-sale", "POST",
                {"sale_reference": ref, "payment_method": "CASH", "discount_id": did, "items": [{"variant_id": self.v1, "quantity": 1}]},
                token=self.adm_tok,
            )
            results.append(st)

        t1 = threading.Thread(target=fire, args=("RACE-1",))
        t2 = threading.Thread(target=fire, args=("RACE-2",))
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        self.assertEqual(sorted(results), [201, 409])
        reds = _api(self.base_url, f"/api/admin/discounts/{did}/redemptions", token=self.adm_tok)[1]["redemptions"]
        self.assertEqual(len(reds), 1)

    def test_05_online_razorpay_amount_webhook_and_cancel_release(self):
        _, cr = _api(
            self.base_url, "/api/admin/discounts", "POST",
            {"name": "RzpSingle", "discount_category": "bill_offer", "discount_type": "fixed", "discount_value": 40, "max_uses": 1, "channel": "online"},
            token=self.adm_tok,
        )
        did = cr["discount"]["id"]

        # Place unpaid Razorpay order (200 - 40 = 160 -> 16000 paise)
        _api(self.base_url, "/api/cart", "DELETE", token=self.ca_tok)
        _api(self.base_url, "/api/cart/items", "POST", {"product_id": self.p1, "variant_id": self.v1, "quantity": 1}, token=self.ca_tok)
        st_o, o_res = _api(
            self.base_url, "/api/orders/checkout", "POST",
            {"payment_method": "RAZORPAY", "fulfillment_type": "store_pickup", "discount_id": did},
            token=self.ca_tok,
        )
        self.assertEqual(st_o, 201)
        oid = o_res["order"]["id"]
        self.assertEqual(o_res["order"]["total"], 160.0)

        st_rp, rp_res = _api(self.base_url, f"/api/payments/razorpay/create/{oid}", "POST", token=self.ca_tok)
        self.assertEqual(st_rp, 200)
        self.assertEqual(rp_res["amount"], 16000)

        # Cancel unpaid order -> releases discount reservation back to used_count=0
        st_c, _ = _api(self.base_url, f"/api/orders/{oid}/cancel", "POST", {"reason": "Changed mind"}, token=self.ca_tok)
        self.assertEqual(st_c, 200)
        d_list = _api(self.base_url, "/api/admin/discounts", token=self.adm_tok)[1]["discounts"]
        d_obj = [x for x in d_list if x["id"] == did][0]
        self.assertEqual(d_obj["used_count"], 0)

    def test_06_loyalty_ledger_cod_razorpay_pos_and_reversal(self):
        # Configure loyalty: 10 pts per Rs 100, 1 pt = Rs 1, no stacking
        _api(
            self.base_url, "/api/admin/loyalty/settings", "PUT",
            {"earning_enabled": True, "redemption_enabled": True, "points_per_amount": 10, "spend_unit_amount": 100, "min_eligible_purchase": 100, "earning_channel": "both", "min_points_to_redeem": 5, "point_value_rupees": 1.0, "max_redeem_percent": 50.0, "allow_combine_with_discount": False},
            token=self.adm_tok,
        )

        # Walk-in POS sale cannot redeem points
        self.assertEqual(
            _api(self.base_url, "/api/admin/inventory/in-store-sale", "POST",
                 {"sale_reference": "POS-WALK-PTS", "payment_method": "CASH", "redeem_points": 5, "items": [{"variant_id": self.v1, "quantity": 1}]},
                 token=self.adm_tok)[0],
            400,
        )

        # Cust B COD order -> 0 pts until delivered AND collected
        _api(self.base_url, "/api/cart", "DELETE", token=self.cb_tok)
        _api(self.base_url, "/api/cart/items", "POST", {"product_id": self.p1, "variant_id": self.v1, "quantity": 1}, token=self.cb_tok)
        oid = _api(self.base_url, "/api/orders/checkout", "POST", {"payment_method": "COD", "fulfillment_type": "store_pickup"}, token=self.cb_tok)[1]["order"]["id"]
        for st_val in ["confirmed", "packed", "delivered"]:
            _api(self.base_url, f"/api/admin/orders/{oid}/tracking", "PUT", {"status": st_val}, token=self.adm_tok)
        self.assertEqual(_api(self.base_url, "/api/loyalty/me", token=self.cb_tok)[1]["balance"], 0)
        _api(self.base_url, f"/api/admin/payments/cod/{oid}", "PUT", {"status": "collected"}, token=self.adm_tok)
        self.assertEqual(_api(self.base_url, "/api/loyalty/me", token=self.cb_tok)[1]["balance"], 20)

        # Duplicate POS sale_reference returns already_recorded without duplicating points/stock
        _api(
            self.base_url, "/api/admin/inventory/in-store-sale", "POST",
            {"sale_reference": "POS-DUP-SAFE", "payment_method": "UPI", "customer_id": self.cb_id, "items": [{"variant_id": self.v1, "quantity": 1}]},
            token=self.adm_tok,
        )
        st_d2, d2 = _api(
            self.base_url, "/api/admin/inventory/in-store-sale", "POST",
            {"sale_reference": "POS-DUP-SAFE", "payment_method": "UPI", "customer_id": self.cb_id, "items": [{"variant_id": self.v1, "quantity": 1}]},
            token=self.adm_tok,
        )
        self.assertEqual(st_d2, 201)
        self.assertTrue(d2["already_recorded"])
        self.assertEqual(_api(self.base_url, "/api/loyalty/me", token=self.cb_tok)[1]["balance"], 40)

        # Razorpay order paid + delivered -> earns 20 pts, repeated webhook doesn't double-award, refund reverses once
        _api(self.base_url, "/api/cart", "DELETE", token=self.cb_tok)
        _api(self.base_url, "/api/cart/items", "POST", {"product_id": self.p1, "variant_id": self.v1, "quantity": 1}, token=self.cb_tok)
        rzp_oid = _api(self.base_url, "/api/orders/checkout", "POST", {"payment_method": "RAZORPAY", "fulfillment_type": "store_pickup"}, token=self.cb_tok)[1]["order"]["id"]
        rp_order_id = _api(self.base_url, f"/api/payments/razorpay/create/{rzp_oid}", "POST", token=self.cb_tok)[1]["razorpay_order_id"]
        sig = hmac.new(b"mock_razorpay_secret_xyz", f"{rp_order_id}|pay_rzp_1".encode(), hashlib.sha256).hexdigest()
        _api(self.base_url, f"/api/payments/razorpay/verify/{rzp_oid}", "POST", {"razorpay_order_id": rp_order_id, "razorpay_payment_id": "pay_rzp_1", "razorpay_signature": sig}, token=self.cb_tok)
        for st_val in ["confirmed", "packed", "delivered"]:
            _api(self.base_url, f"/api/admin/orders/{rzp_oid}/tracking", "PUT", {"status": st_val}, token=self.adm_tok)
        self.assertEqual(_api(self.base_url, "/api/loyalty/me", token=self.cb_tok)[1]["balance"], 60)

        # Refund reverses 20 pts
        _api(self.base_url, f"/api/admin/orders/{rzp_oid}/refund", "POST", {"reason": "Refund test"}, token=self.adm_tok)
        self.assertEqual(_api(self.base_url, "/api/loyalty/me", token=self.cb_tok)[1]["balance"], 40)

    def test_07_reporting_discount_and_loyalty_breakdown(self):
        st, rep = _api(self.base_url, "/api/admin/reports/summary", token=self.adm_tok)
        self.assertEqual(st, 200)
        s = rep["summary"]
        self.assertIn("online_gross_subtotal", s)
        self.assertIn("online_discounts", s)
        self.assertIn("pos_gross_subtotal", s)
        self.assertIn("pos_discounts", s)
        self.assertIn("total_discounts", s)
        self.assertIn("loyalty_redemption_value", s)
        self.assertGreaterEqual(s["total_discounts"], 65.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
