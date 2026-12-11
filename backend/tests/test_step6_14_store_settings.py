import json
import os
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import uvicorn

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step614_{os.getpid()}.db")
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB
os.environ["RAZORPAY_KEY_ID"] = "rzp_test_step614_key"
os.environ["RAZORPAY_KEY_SECRET"] = "rzp_test_step614_secret_DO_NOT_EXPOSE"

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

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

    def _req(self, method, path, json_body=None, headers=None):
        hdrs = dict(headers or {})
        raw = None
        if json_body is not None:
            raw = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(f"{self.base_url}{path}", data=raw, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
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

    def post(self, path, json=None, headers=None):
        return self._req("POST", path, json_body=json, headers=headers)

    def put(self, path, json=None, headers=None):
        return self._req("PUT", path, json_body=json, headers=headers)


class Step614StoreSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(TEMP_DB):
            os.remove(TEMP_DB)
        database.init_db()

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        config = uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning")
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

        cls.admin_headers = cls._register_and_login("Store Admin", "admin614@example.com", "AdminPass123!", role="admin")
        cls.cust_headers = cls._register_and_login("Customer A", "custa614@example.com", "CustPass123!", phone="9876543210")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Groundnut Oil", "description": "Cold pressed", "category": "Groceries", "price": 200.0, "is_active": True
        }, headers=cls.admin_headers)
        cls.product_id = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "1 L", "sku": "GO-1L-614", "unit": "litre", "mrp": 220.0, "price": 200.0, "is_default": True, "is_active": True
        }, headers=cls.admin_headers)
        cls.variant_id = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.variant_id, "quantity": 50, "reason": "Init"}, headers=cls.admin_headers)

        addr_res = cls.client.post("/api/addresses", json={
            "full_name": "Customer A", "phone": "9876543210", "line1": "Main Road, Medak",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True
        }, headers=cls.cust_headers)
        cls.addr_id = addr_res.json()["address"]["id"]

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
    def _register_and_login(cls, name, email, password, role="customer", phone="9000000000"):
        cls.client.post("/api/auth/register", json={"name": name, "email": email, "password": password, "phone": phone})
        if role == "admin":
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_01_authorization_and_no_secret_exposure(self):
        self.assertEqual(self.client.get("/api/admin/settings").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/settings", headers=self.cust_headers).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"brand_name": "X"}}, headers=self.cust_headers).status_code, 403)

        pub = self.client.get("/api/store/settings/public")
        self.assertEqual(pub.status_code, 200)
        self.assertNotIn("rzp_test_step614_secret_DO_NOT_EXPOSE", pub.text)
        self.assertNotIn("pos_cash_enabled", pub.json()["settings"])
        self.assertNotIn("invoice_gstin", pub.json()["settings"])

        adm = self.client.get("/api/admin/settings", headers=self.admin_headers)
        self.assertEqual(adm.status_code, 200)
        self.assertNotIn("rzp_test_step614_secret_DO_NOT_EXPOSE", adm.text)
        self.assertFalse(adm.json()["loyalty_summary"]["earning_enabled"])

    def test_02_validation_hours_policies_and_audit(self):
        # Unknown key rejected
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"unknown_key": "abc"}}, headers=self.admin_headers).status_code, 422)
        # Negative monetary value rejected
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"min_order_amount": -10}}, headers=self.admin_headers).status_code, 422)
        # Invalid GSTIN rejected
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"invoice_gstin": "INVALID123"}}, headers=self.admin_headers).status_code, 422)
        # Script tag rejected
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"return_policy": "<script>alert(1)</script>"}}, headers=self.admin_headers).status_code, 422)
        # Invalid time format rejected
        bad_hours = {
            d: {"is_open": d == "monday", "open": "25:99" if d == "monday" else "", "close": "20:00" if d == "monday" else "", "note": ""}
            for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        }
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"operating_hours": bad_hours}}, headers=self.admin_headers).status_code, 422)

        # Valid update
        good_hours = {
            d: {"is_open": d != "sunday", "open": "08:00" if d != "sunday" else "", "close": "21:00" if d != "sunday" else "", "note": "Closed" if d == "sunday" else ""}
            for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        }
        upd = self.client.put("/api/admin/settings", json={
            "settings": {
                "hours_configured": True,
                "operating_hours": good_hours,
                "pickup_instructions": "Collect at counter #2.",
                "cancellation_policy": "Cancel before packing.",
            }
        }, headers=self.admin_headers)
        self.assertEqual(upd.status_code, 200, upd.text)
        self.assertIn("hours_configured", upd.json()["changed_keys"])

        hrs = self.client.get("/api/store/hours").json()
        self.assertTrue(hrs["hours_configured"])
        self.assertEqual(hrs["timezone"], "Asia/Kolkata")
        self.assertFalse(hrs["operating_hours"]["sunday"]["is_open"])

        pol = self.client.get("/api/store/policies").json()["policies"]
        self.assertEqual(pol["cancellation_policy"], "Cancel before packing.")

        aud = self.client.get("/api/admin/settings/audit", headers=self.admin_headers).json()["audit"]
        self.assertTrue(any(a["setting_key"] == "hours_configured" for a in aud))

    def test_03_checkout_and_pos_enforcement_and_preservation(self):
        # Place an initial COD home delivery order (delivery fee 49 from Medak Town)
        self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_headers)
        o1 = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "home_delivery", "payment_method": "COD", "address_id": self.addr_id
        }, headers=self.cust_headers)
        self.assertEqual(o1.status_code, 201, o1.text)
        o1_id = o1.json()["order"]["id"]
        self.assertEqual(o1.json()["order"]["delivery_charge"], 49.0)

        # Disable COD -> blocks new COD checkout, Razorpay still works, POS CASH still works independently!
        self.client.put("/api/admin/settings", json={"settings": {"cod_enabled": False}}, headers=self.admin_headers)
        self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_headers)
        cod_blocked = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "home_delivery", "payment_method": "COD", "address_id": self.addr_id
        }, headers=self.cust_headers)
        self.assertEqual(cod_blocked.status_code, 409)

        # Existing COD order remains intact
        self.assertEqual(self.client.get(f"/api/orders/{o1_id}", headers=self.cust_headers).json()["order"]["delivery_charge"], 49.0)

        # Razorpay still allowed when COD is disabled
        rzp_ok = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "home_delivery", "payment_method": "RAZORPAY", "address_id": self.addr_id
        }, headers=self.cust_headers)
        self.assertEqual(rzp_ok.status_code, 201)

        # POS CASH still works when online COD is disabled
        pos_cash = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-614-CASH-1",
            "payment_method": "CASH",
            "items": [{"variant_id": self.variant_id, "quantity": 1}],
        }, headers=self.admin_headers)
        self.assertEqual(pos_cash.status_code, 201, pos_cash.text)

        # Disable POS UPI -> blocks POS UPI, POS CARD still works
        self.client.put("/api/admin/settings", json={"settings": {"pos_upi_enabled": False}}, headers=self.admin_headers)
        pos_upi = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-614-UPI-1",
            "payment_method": "UPI",
            "items": [{"variant_id": self.variant_id, "quantity": 1}],
        }, headers=self.admin_headers)
        self.assertEqual(pos_upi.status_code, 409)

        # Disable Razorpay & Home Delivery -> blocks both, Store Pickup + re-enabled COD works
        self.client.put("/api/admin/settings", json={
            "settings": {"cod_enabled": True, "razorpay_enabled": False, "home_delivery_enabled": False}
        }, headers=self.admin_headers)
        self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_headers)
        hd_blocked = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "home_delivery", "payment_method": "COD", "address_id": self.addr_id
        }, headers=self.cust_headers)
        self.assertEqual(hd_blocked.status_code, 409)

        rzp_blocked = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "store_pickup", "payment_method": "RAZORPAY"
        }, headers=self.cust_headers)
        self.assertEqual(rzp_blocked.status_code, 409)

        pickup_ok = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "store_pickup", "payment_method": "COD"
        }, headers=self.cust_headers)
        self.assertEqual(pickup_ok.status_code, 201)

        # Verify Medak Town delivery area untouched
        medak = database.fetch_one("SELECT * FROM delivery_areas WHERE postal_code='502110'")
        self.assertEqual(medak["delivery_charge"], 49.0)
        self.assertEqual(medak["free_delivery_above"], 999.0)

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])


if __name__ == "__main__":
    unittest.main()
