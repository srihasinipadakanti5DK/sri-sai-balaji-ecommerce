import hashlib
import hmac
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

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step71_{os.getpid()}.db")
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "rzp_test_step71_webhook"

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

    def post(self, path, json=None, content=None, headers=None):
        return self._req("POST", path, json_body=json, content=content, headers=headers)

    def put(self, path, json=None, headers=None):
        return self._req("PUT", path, json_body=json, headers=headers)

    def delete(self, path, headers=None):
        return self._req("DELETE", path, headers=headers)


class Step71ApiCoverageAuditTests(unittest.TestCase):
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

        cls.owner_h, cls.owner_id = cls._reg_login("Owner", "owner71@example.com", "OwnerPass123!", make_admin=True)
        cls.cust_a_h, cls.cust_a_id = cls._reg_login("Cust A", "custa71@example.com", "CustPass123!")
        cls.cust_b_h, cls.cust_b_id = cls._reg_login("Cust B", "custb71@example.com", "CustPass123!")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Toor Dal Audit", "description": "Audit", "category": "Groceries", "price": 100.0, "is_active": True
        }, headers=cls.owner_h)
        cls.product_id = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "1 kg", "sku": "TDA-1KG-71", "unit": "kg", "mrp": 110.0, "price": 100.0, "is_default": True, "is_active": True
        }, headers=cls.owner_h)
        cls.variant_id = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.variant_id, "quantity": 20, "reason": "Init"}, headers=cls.owner_h)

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
        cls.client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
        if make_admin:
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
            database.init_db()
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]

    def test_01_auth_logout_password_change_and_permissions(self):
        self.assertEqual(self.client.post("/api/auth/logout", headers=self.cust_b_h).status_code, 200)

        # Change password & verify old fails / new works
        cp = self.client.post("/api/users/me/change-password", json={
            "current_password": "CustPass123!", "new_password": "NewCustPass123!"
        }, headers=self.cust_b_h)
        self.assertEqual(cp.status_code, 200)
        self.assertEqual(self.client.post("/api/auth/login", json={"email": "custb71@example.com", "password": "CustPass123!"}).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={"email": "custb71@example.com", "password": "NewCustPass123!"}).status_code, 200)

        self.assertEqual(self.client.get("/api/admin/permissions", headers=self.owner_h).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/permissions", headers=self.cust_a_h).status_code, 403)

    def test_02_addresses_cart_delivery_areas_and_discount_previews(self):
        # Address CRUD: create, edit, delete
        a = self.client.post("/api/addresses", json={
            "full_name": "Cust A", "phone": "9876543210", "line1": "Street 1",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True
        }, headers=self.cust_a_h)
        self.assertEqual(a.status_code, 201)
        aid = a.json()["address"]["id"]
        self.assertEqual(self.client.put(f"/api/addresses/{aid}", json={
            "full_name": "Cust A Edited", "phone": "9876543210", "line1": "Street 2",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True
        }, headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/addresses/{aid}", headers=self.cust_b_h).status_code, 404)

        # Delivery areas & quote
        self.assertEqual(self.client.get("/api/delivery-areas").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/delivery-areas", headers=self.owner_h).status_code, 200)
        da = self.client.post("/api/admin/delivery-areas", json={
            "area_name": "Pillikotyal", "city": "Medak", "postal_code": "502111", "delivery_charge": 75.0, "free_delivery_above": 1500.0
        }, headers=self.owner_h)
        self.assertEqual(da.status_code, 201)
        da_id = da.json()["delivery_area"]["id"]
        self.assertEqual(self.client.put(f"/api/admin/delivery-areas/{da_id}", json={
            "area_name": "Pillikotyal", "city": "Medak", "postal_code": "502111", "delivery_charge": 80.0, "free_delivery_above": 1500.0
        }, headers=self.owner_h).status_code, 200)
        self.assertEqual(self.client.put(f"/api/admin/delivery-areas/{da_id}/status", json={"is_active": False}, headers=self.owner_h).status_code, 200)

        # Cart item update, remove, delivery quote & discount previews
        ci = self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_a_h)
        self.assertEqual(ci.status_code, 201)
        cart_res = self.client.get("/api/cart", headers=self.cust_a_h)
        self.assertEqual(cart_res.status_code, 200)
        cid = cart_res.json()["items"][0]["cart_item_id"]
        self.assertEqual(self.client.put(f"/api/cart/items/{cid}", json={"quantity": 2}, headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.get(f"/api/cart/delivery-quote?fulfillment_type=home_delivery&address_id={aid}", headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.post("/api/cart/apply-discount", json={"redeem_points": 0}, headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.post("/api/admin/inventory/in-store-sale/preview-discount", json={
            "items": [{"variant_id": self.variant_id, "quantity": 1}], "redeem_points": 0
        }, headers=self.owner_h).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/cart/items/{cid}", headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/addresses/{aid}", headers=self.cust_a_h).status_code, 200)

    def test_03_orders_tracking_refunds_notifications_users_and_rollback(self):
        # Transaction rollback: add 5 units while stock=20, reduce stock by 18 (leaving 2), then checkout -> 409 leaves zero orders/invoices created
        add_r = self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 5}, headers=self.cust_a_h)
        self.assertEqual(add_r.status_code, 201)
        adj_down = self.client.post(
            "/api/admin/inventory/adjust",
            json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity_change": -18, "reason": "audit_rollback_setup", "notes": "temp drop"},
            headers=self.owner_h,
        )
        self.assertEqual(adj_down.status_code, 200)
        orders_before = len(database.fetch_all("SELECT id FROM orders"))
        invoices_before = len(database.fetch_all("SELECT id FROM invoices"))
        fail_chk = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=self.cust_a_h)
        self.assertEqual(fail_chk.status_code, 409)
        self.assertEqual(len(database.fetch_all("SELECT id FROM orders")), orders_before)
        self.assertEqual(len(database.fetch_all("SELECT id FROM invoices")), invoices_before)
        self.assertEqual(self.client.delete("/api/cart", headers=self.cust_a_h).status_code, 200)
        adj_up = self.client.post(
            "/api/admin/inventory/adjust",
            json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity_change": 18, "reason": "audit_rollback_restore", "notes": "restore"},
            headers=self.owner_h,
        )
        self.assertEqual(adj_up.status_code, 200)
        self.assertEqual(len(database.fetch_all("SELECT id FROM orders")), orders_before)
        self.client.delete("/api/cart", headers=self.cust_a_h)

        # Valid order + tracking + refunds + ownership checks
        self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 2}, headers=self.cust_a_h)
        oid = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=self.cust_a_h).json()["order"]["id"]
        self.assertEqual(self.client.get(f"/api/orders/{oid}/tracking", headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.get(f"/api/orders/{oid}/tracking", headers=self.cust_b_h).status_code, 404)
        self.assertEqual(self.client.get(f"/api/orders/{oid}/refunds", headers=self.cust_a_h).status_code, 200)
        self.assertEqual(self.client.get(f"/api/orders/{oid}/refunds", headers=self.cust_b_h).status_code, 404)
        self.assertEqual(self.client.get(f"/api/admin/orders/{oid}/refunds", headers=self.owner_h).status_code, 200)

        # Shared inventory check: 20 - 2 (online) = 18; POS sale 3 -> 15
        pos = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-71-SHARED", "payment_method": "CASH", "items": [{"variant_id": self.variant_id, "quantity": 3}]
        }, headers=self.owner_h)
        self.assertEqual(pos.status_code, 201)
        self.assertEqual(database.fetch_one("SELECT stock FROM product_variants WHERE id=?", (self.variant_id,))["stock"], 15)

        # Webhook signature rejection + duplicate idempotency
        bad_wh = self.client.post("/api/payments/razorpay/webhook", content=b"{}", headers={"x-razorpay-signature": "bad"})
        self.assertEqual(bad_wh.status_code, 400)
        body = json.dumps({"event": "payment.captured", "payload": {}}).encode()
        sig = hmac.new(b"rzp_test_step71_webhook", body, hashlib.sha256).hexdigest()
        w1 = self.client.post("/api/payments/razorpay/webhook", content=body, headers={"x-razorpay-signature": sig, "x-razorpay-event-id": "evt_71_dup"})
        w2 = self.client.post("/api/payments/razorpay/webhook", content=body, headers={"x-razorpay-signature": sig, "x-razorpay-event-id": "evt_71_dup"})
        self.assertFalse(w1.json()["already_processed"])
        self.assertTrue(w2.json()["already_processed"])

        # Admin notifications template preview, outbox process & cancel
        tpl_id = self.client.get("/api/admin/notifications/templates", headers=self.owner_h).json()["templates"][0]["id"]
        self.assertEqual(self.client.post(f"/api/admin/notifications/templates/{tpl_id}/preview", json={"variables": {}}, headers=self.owner_h).status_code, 200)
        self.assertEqual(self.client.post("/api/admin/notifications/outbox/process", headers=self.owner_h).status_code, 200)
        # Cancel an existing outbox entry or verify 404 on missing
        self.assertEqual(self.client.post("/api/admin/notifications/outbox/99999/cancel", headers=self.owner_h).status_code, 404)

        # Admin customer sub-endpoints & legacy admin users endpoints
        for sub in ("orders", "addresses", "payments", "loyalty", "discounts", "notifications"):
            self.assertEqual(self.client.get(f"/api/admin/customers/{self.cust_a_id}/{sub}", headers=self.owner_h).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/users", headers=self.owner_h).status_code, 200)
        self.assertEqual(self.client.put(f"/api/admin/users/{self.cust_b_id}/deactivate", headers=self.owner_h).status_code, 200)

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])


if __name__ == "__main__":
    unittest.main()
