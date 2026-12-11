import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step7_2_{os.getpid()}.db")
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

import uvicorn  # noqa: E402
import database  # noqa: E402
import main  # noqa: E402


class _Resp:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data
        self.text = json.dumps(data)

    def json(self):
        return self._data


class _HttpClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def _req(self, method, path, json_body=None, content=None, headers=None):
        hdrs = dict(headers or {})
        raw = None
        if json_body is not None:
            raw = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif content is not None:
            raw = content if isinstance(content, bytes) else str(content).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(f"{self.base_url}{path}", data=raw, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return _Resp(resp.status, json.loads(resp.read().decode("utf-8")))
        except urllib.error.HTTPError as err:
            raw_err = err.read().decode("utf-8")
            try:
                parsed = json.loads(raw_err)
            except Exception:
                parsed = {"detail": raw_err}
            return _Resp(err.code, parsed)

    def get(self, path, headers=None):
        return self._req("GET", path, headers=headers)

    def post(self, path, json=None, content=None, headers=None):
        return self._req("POST", path, json_body=json, content=content, headers=headers)

    def put(self, path, json=None, headers=None):
        return self._req("PUT", path, json_body=json, headers=headers)

    def patch(self, path, json=None, headers=None):
        return self._req("PATCH", path, json_body=json, headers=headers)

    def delete(self, path, headers=None):
        return self._req("DELETE", path, headers=headers)


class _FakeRazorpayClient:
    def __init__(self):
        self.counter = 0

    class _Orders:
        def __init__(self, outer):
            self.outer = outer

        def create(self, payload):
            self.outer.counter += 1
            return {
                "id": f"order_test_rzp_{self.outer.counter}",
                "amount": payload["amount"],
                "currency": payload.get("currency", "INR"),
                "receipt": payload.get("receipt"),
                "status": "created",
            }

    @property
    def order(self):
        return self._Orders(self)


class Step72E2EJourneysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for suffix in ("", "-wal", "-shm"):
            p = TEMP_DB + suffix
            if os.path.exists(p):
                os.remove(p)
        database.init_db()

        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        config = uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="error")
        cls.server = uvicorn.Server(config)
        cls.server_thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.server_thread.start()

        cls.client = _HttpClient(f"http://127.0.0.1:{port}")
        for _ in range(50):
            try:
                if cls.client.get("/api/health").status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)

        cls.admin_h, cls.admin_id = cls._reg_login("Store Owner", "owner72@example.com", "OwnerPass123!", make_admin=True)
        cls.cust_h, cls.cust_id = cls._reg_login("Ramesh Customer", "ramesh72@example.com", "CustPass123!")
        cls.other_h, cls.other_id = cls._reg_login("Sita Customer", "sita72@example.com", "CustPass123!")

        # Create staff user with POS + Order permissions
        staff_res = cls.client.post("/api/admin/staff", json={
            "name": "Counter Cashier",
            "email": "cashier72@example.com",
            "phone": "9000000720",
            "temporary_password": "StaffPass123!",
            "role_key": "manager",
        }, headers=cls.admin_h)
        assert staff_res.status_code in (200, 201), staff_res.text
        st_login = cls.client.post("/api/auth/login", json={"email": "cashier72@example.com", "password": "StaffPass123!"})
        assert st_login.status_code == 200, st_login.text
        cls.staff_h = {"Authorization": f"Bearer {st_login.json()['access_token']}"}

        # Create grocery product + 2 variants (one stocked, one out-of-stock)
        p_res = cls.client.post("/api/admin/products", json={
            "name": "Sona Masoori Rice", "description": "Aged Kurnool Rice", "category": "Groceries", "brand": "Sri Sai Balaji", "price": 65.0, "is_active": True
        }, headers=cls.admin_h)
        assert p_res.status_code == 201, p_res.text
        cls.product_id = p_res.json()["product"]["id"]

        v1 = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "1 kg", "sku": "SMR-1KG-72", "unit": "kg", "mrp": 75.0, "price": 65.0, "is_default": True, "is_active": True
        }, headers=cls.admin_h)
        assert v1.status_code == 201, v1.text
        cls.v_in_stock = v1.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.v_in_stock, "quantity": 30, "reason": "Opening stock"}, headers=cls.admin_h)

        v2 = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "5 kg", "sku": "SMR-5KG-72", "unit": "kg", "mrp": 360.0, "price": 320.0, "is_default": False, "is_active": True
        }, headers=cls.admin_h)
        assert v2.status_code == 201, v2.text
        cls.v_out_of_stock = v2.json()["variant"]["id"]  # stays at stock=0

        # Create active bill discount code BALAJI10 (10% off min Rs 100)
        d_res = cls.client.post("/api/admin/discounts", json={
            "name": "Balaji 10% Off",
            "code": "BALAJI10",
            "discount_category": "bill_offer",
            "discount_type": "percentage",
            "discount_value": 10.0,
            "channel": "both",
            "min_order_amount": 100.0,
            "max_discount_amount": 50.0,
            "is_active": True,
        }, headers=cls.admin_h)
        assert d_res.status_code in (200, 201), d_res.text

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.server_thread.join(timeout=5)
        for suffix in ("", "-wal", "-shm"):
            p = TEMP_DB + suffix
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    @classmethod
    def _reg_login(cls, name, email, password, make_admin=False):
        r = cls.client.post("/api/auth/register", json={"name": name, "email": email, "password": password, "phone": "9876543210"})
        assert r.status_code == 201, r.text
        if make_admin:
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
            database.init_db()
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]

    def test_01_auth_profile_and_storefront_browsing(self):
        # Invalid credentials & weak password
        self.assertEqual(self.client.post("/api/auth/login", json={"email": "ramesh72@example.com", "password": "Wrong!"}).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/register", json={"name": "Bad", "email": "bad72@example.com", "password": "123"}).status_code, 422)
        self.assertEqual(self.client.get("/api/users/me").status_code, 401)

        # Session persistence & profile update
        me = self.client.get("/api/users/me", headers=self.cust_h)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["email"], "ramesh72@example.com")
        upd = self.client.put("/api/users/me/profile", json={"name": "Ramesh K", "phone": "9988776655"}, headers=self.cust_h)
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(self.client.get("/api/users/me", headers=self.cust_h).json()["user"]["name"], "Ramesh K")

        # Homepage, categories, product listing, search, details, variants, out-of-stock
        self.assertEqual(self.client.get("/api/store/homepage").status_code, 200)
        self.assertEqual(self.client.get("/api/categories").status_code, 200)
        plist = self.client.get("/api/products?search=Sona").json()["products"]
        self.assertTrue(any(p["id"] == self.product_id for p in plist))
        pdet = self.client.get(f"/api/products/{self.product_id}")
        self.assertEqual(pdet.status_code, 200)
        variants = pdet.json()["product"]["variants"]
        self.assertGreaterEqual(len(variants), 2)
        oos = [v for v in variants if v["id"] == self.v_out_of_stock][0]
        self.assertEqual(oos["stock"], 0)
        # Adding out-of-stock variant to cart is rejected
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.v_out_of_stock, "quantity": 1}, headers=self.cust_h).status_code, 409)

    def test_02_cart_home_delivery_village_and_order_lifecycle(self):
        # Unsupported PIN rejection (500001)
        bad_addr = self.client.post("/api/addresses", json={
            "full_name": "Ramesh K", "phone": "9988776655", "line1": "Hitech City", "city": "Hyderabad", "state": "Telangana", "postal_code": "500001", "country": "India"
        }, headers=self.cust_h).json()["address"]["id"]
        # Medak Town serviceable address (502110)
        medak_addr = self.client.post("/api/addresses", json={
            "full_name": "Ramesh K", "phone": "9988776655", "line1": "Main Road", "city": "Medak", "state": "Telangana", "postal_code": "502110", "country": "India", "is_default": True
        }, headers=self.cust_h).json()["address"]["id"]

        # Village-level delivery area added by admin
        v_area = self.client.post("/api/admin/delivery-areas", json={
            "area_name": "Ramayampet Village", "city": "Medak", "postal_code": "502111", "delivery_charge": 75.0, "free_delivery_above": 500.0, "is_active": True
        }, headers=self.admin_h)
        self.assertEqual(v_area.status_code, 201, v_area.text)
        areas_res = self.client.get("/api/delivery-areas")
        self.assertEqual(areas_res.status_code, 200)
        self.assertTrue(any(a["postal_code"] == "502111" for a in areas_res.json()["delivery_areas"]))

        # Cart add/update/remove + discount preview + invalid discount handling
        c1 = self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.v_in_stock, "quantity": 1}, headers=self.cust_h)
        self.assertEqual(c1.status_code, 201)
        cid = self.client.get("/api/cart", headers=self.cust_h).json()["items"][0]["cart_item_id"]
        self.assertEqual(self.client.put(f"/api/cart/items/{cid}", json={"quantity": 2}, headers=self.cust_h).status_code, 200)  # 2 * 65 = 130

        prev_ok = self.client.post("/api/cart/apply-discount", json={"discount_code": "BALAJI10", "redeem_points": 0}, headers=self.cust_h)
        self.assertEqual(prev_ok.status_code, 200)
        self.assertAlmostEqual(prev_ok.json()["total_discount"], 13.0, places=2)
        prev_bad = self.client.post("/api/cart/apply-discount", json={"discount_code": "NOPE999", "redeem_points": 0}, headers=self.cust_h)
        self.assertIn(prev_bad.status_code, (400, 404, 409))

        # Unsupported PIN checkout rejected
        bad_chk = self.client.post("/api/orders/checkout", json={"address_id": bad_addr, "fulfillment_type": "home_delivery", "payment_method": "COD"}, headers=self.cust_h)
        self.assertIn(bad_chk.status_code, (400, 409))

        # Valid Medak Town home delivery COD order with BALAJI10 discount (subtotal 130, discount 13, net 117 < 999 -> delivery_charge 49, total 166)
        ok_chk = self.client.post("/api/orders/checkout", json={
            "address_id": medak_addr, "fulfillment_type": "home_delivery", "payment_method": "COD", "discount_code": "BALAJI10"
        }, headers=self.cust_h)
        self.assertEqual(ok_chk.status_code, 201, ok_chk.text)
        order = ok_chk.json()["order"]
        oid = order["id"]
        self.assertEqual(order["delivery_charge"], 49.0)
        self.assertEqual(order["total"], 166.0)

        # Free-delivery threshold check (16 * 65 = 1040 >= 999 -> delivery_charge == 0)
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.v_in_stock, "quantity": 16}, headers=self.cust_h).status_code, 201)
        free_chk = self.client.post("/api/orders/checkout", json={"address_id": medak_addr, "fulfillment_type": "home_delivery", "payment_method": "COD"}, headers=self.cust_h)
        self.assertEqual(free_chk.status_code, 201, free_chk.text)
        self.assertEqual(free_chk.json()["order"]["delivery_charge"], 0.0)
        free_oid = free_chk.json()["order"]["id"]

        # Cancel free-delivery order -> stock restored once; second cancel rejected -> no double restore
        stock_before_cancel = self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"]
        self.assertEqual(self.client.post(f"/api/orders/{free_oid}/cancel", json={"reason": "Changed mind"}, headers=self.cust_h).status_code, 200)
        stock_after_cancel = self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"]
        self.assertEqual(stock_after_cancel, stock_before_cancel + 16)
        self.assertEqual(self.client.post(f"/api/orders/{free_oid}/cancel", json={"reason": "Twice"}, headers=self.cust_h).status_code, 409)
        self.assertEqual(self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"], stock_after_cancel)

        # Customer ownership restriction & order management + invoice + tracking
        self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.other_h).status_code, 404)
        self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).status_code, 200)
        self.assertEqual(self.client.get(f"/api/orders/{oid}/tracking", headers=self.cust_h).status_code, 200)
        inv = self.client.get(f"/api/orders/{oid}/invoice", headers=self.cust_h)
        self.assertEqual(inv.status_code, 200)

        # Store-confirmed delivery timing + home delivery lifecycle through delivered
        self.assertEqual(self.client.put(f"/api/admin/orders/{oid}/tracking", json={"status": "placed", "note": "Delivery confirmed for 5 PM - 7 PM today", "location": "Medak Store"}, headers=self.staff_h).status_code, 200)
        for st in ("confirmed", "processing", "packed", "shipped", "out_for_delivery", "delivered"):
            res = self.client.put(f"/api/admin/orders/{oid}/tracking", json={"status": st, "note": f"Moved to {st}"}, headers=self.staff_h)
            self.assertEqual(res.status_code, 200, res.text)

    def test_03_store_pickup_razorpay_payments_pos_concurrency_and_support(self):
        # Store pickup + Razorpay simulated payment success + duplicate webhook idempotency
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.v_in_stock, "quantity": 2}, headers=self.cust_h).status_code, 201)
        pu = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "RAZORPAY"}, headers=self.cust_h)
        self.assertEqual(pu.status_code, 201, pu.text)
        pu_oid = pu.json()["order"]["id"]
        self.assertEqual(pu.json()["order"]["delivery_charge"], 0.0)

        fake_secret = "rzp_test_secret_72"
        fake_rzp = _FakeRazorpayClient()
        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "rzp_test_key_72",
            "RAZORPAY_KEY_SECRET": fake_secret,
            "RAZORPAY_WEBHOOK_SECRET": "whsec_test_72",
            "RAZORPAY_MODE": "test",
        }), patch.object(main, "razorpay_request", side_effect=lambda _p, method="POST", payload=None: fake_rzp.order.create(payload)):
            cr = self.client.post(f"/api/payments/razorpay/create/{pu_oid}", headers=self.cust_h)
            self.assertEqual(cr.status_code, 200, cr.text)
            rzp_oid = cr.json()["razorpay_order_id"]

            # Payment failure simulation
            fail_r = self.client.post(f"/api/payments/razorpay/fail/{pu_oid}", json={
                "razorpay_order_id": rzp_oid, "reason": "Customer cancelled"
            }, headers=self.cust_h)
            self.assertEqual(fail_r.status_code, 200, fail_r.text)
            self.assertEqual(self.client.get(f"/api/orders/{pu_oid}", headers=self.cust_h).json()["order"]["payment_status"], "failed")

            # Retry & verify success
            cr2 = self.client.post(f"/api/payments/razorpay/create/{pu_oid}", headers=self.cust_h)
            self.assertEqual(cr2.status_code, 200, cr2.text)
            rzp_oid2 = cr2.json()["razorpay_order_id"]
            rzp_pid = "pay_test_72_ok"
            sig = hmac.new(fake_secret.encode(), f"{rzp_oid2}|{rzp_pid}".encode(), hashlib.sha256).hexdigest()
            ver = self.client.post(f"/api/payments/razorpay/verify/{pu_oid}", json={
                "razorpay_order_id": rzp_oid2, "razorpay_payment_id": rzp_pid, "razorpay_signature": sig
            }, headers=self.cust_h)
            self.assertEqual(ver.status_code, 200, ver.text)
            self.assertEqual(self.client.get(f"/api/orders/{pu_oid}", headers=self.cust_h).json()["order"]["payment_status"], "paid")

            # Duplicate webhook delivery idempotency
            wh_body = json.dumps({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"id": rzp_pid, "order_id": rzp_oid2, "amount": 13000, "currency": "INR", "status": "captured"}}},
            }).encode("utf-8")
            wh_sig = hmac.new(b"whsec_test_72", wh_body, hashlib.sha256).hexdigest()
            w1 = self.client.post("/api/payments/razorpay/webhook", content=wh_body, headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_72_dup"})
            w2 = self.client.post("/api/payments/razorpay/webhook", content=wh_body, headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_72_dup"})
            self.assertEqual(w1.status_code, 200)
            self.assertEqual(w2.status_code, 200)

        # Store pickup workflow -> packed (Ready for Pickup) -> delivered (Picked Up) + customer notification
        for st in ("confirmed", "processing", "packed", "delivered"):
            r_pu = self.client.put(f"/api/admin/orders/{pu_oid}/tracking", json={"status": st, "note": f"Pickup {st}"}, headers=self.staff_h)
            self.assertEqual(r_pu.status_code, 200, r_pu.text)
        notifs = self.client.get("/api/notifications", headers=self.cust_h).json()["notifications"]
        self.assertTrue(len(notifs) >= 1)

        # Physical POS search, checkout, receipt, shared inventory deduction
        self.assertEqual(self.client.get("/api/admin/products?search=Sona", headers=self.staff_h).status_code, 200)
        pos_res = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-72-001",
            "items": [{"product_id": self.product_id, "variant_id": self.v_in_stock, "quantity": 3}],
            "payment_method": "CASH",
            "customer_name": "Walk-in Customer",
        }, headers=self.staff_h)
        self.assertEqual(pos_res.status_code, 201, pos_res.text)
        sale_id = pos_res.json()["sale"]["id"]
        self.assertEqual(self.client.get(f"/api/admin/inventory/in-store-sales/{sale_id}", headers=self.staff_h).status_code, 200)
        self.assertEqual(self.client.get(f"/api/admin/inventory/in-store-sales/{sale_id}/receipt", headers=self.staff_h).status_code, 200)

        # Concurrent stock safety: reset stock to 1 and fire 5 simultaneous POS sales of qty 1 -> only 1 succeeds, stock stays 0
        cur_stock = self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"]
        if cur_stock != 1:
            self.client.post("/api/admin/inventory/adjust", json={
                "product_id": self.product_id, "variant_id": self.v_in_stock, "quantity_change": 1 - cur_stock, "reason": "concurrency_test", "notes": "set to 1"
            }, headers=self.admin_h)

        def _try_pos(_i):
            return self.client.post("/api/admin/inventory/in-store-sale", json={
                "sale_reference": f"POS-72-CONC-{_i}",
                "items": [{"product_id": self.product_id, "variant_id": self.v_in_stock, "quantity": 1}],
                "payment_method": "CASH",
            }, headers=self.staff_h).status_code

        with ThreadPoolExecutor(max_workers=5) as pool:
            codes = list(pool.map(_try_pos, range(5)))
        self.assertEqual(codes.count(201), 1, f"Expected exactly 1 concurrent winner, got {codes}")
        self.assertEqual(self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"], 0)

        # Support ticket creation, customer reply, admin reply, status update + admin dashboard/reports/settings
        t_res = self.client.post("/api/support/tickets", json={"subject": "Delivery inquiry", "category": "delivery_issue", "description": "When will it arrive?"}, headers=self.cust_h)
        self.assertEqual(t_res.status_code, 201, t_res.text)
        tid = t_res.json()["ticket"]["id"]
        self.assertEqual(self.client.post(f"/api/support/tickets/{tid}/messages", json={"message": "Please call before arrival."}, headers=self.cust_h).status_code, 201)
        self.assertEqual(self.client.post(f"/api/admin/support/tickets/{tid}/messages", json={"message": "Driver will call at 5 PM."}, headers=self.admin_h).status_code, 201)
        self.assertEqual(self.client.patch(f"/api/admin/support/tickets/{tid}/status", json={"status": "resolved"}, headers=self.admin_h).status_code, 200)

        for admin_ep in (
            "/api/admin/dashboard",
            "/api/admin/reports/summary",
            "/api/admin/settings",
            "/api/admin/customers",
            "/api/admin/payments",
            "/api/admin/roles",
        ):
            self.assertEqual(self.client.get(admin_ep, headers=self.admin_h).status_code, 200, admin_ep)


if __name__ == "__main__":
    unittest.main()
