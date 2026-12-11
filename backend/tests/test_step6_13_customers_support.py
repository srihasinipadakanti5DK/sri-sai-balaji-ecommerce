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
from unittest.mock import patch

import uvicorn

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step613_{os.getpid()}.db")
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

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

    def patch(self, path, json=None, headers=None):
        return self._req("PATCH", path, json_body=json, headers=headers)


class Step613CustomerSupportTests(unittest.TestCase):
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

        cls.admin_headers, cls.admin_id = cls._register_and_login("Store Admin", "admin613@example.com", "AdminPass123!", role="admin")
        cls.cust_a_headers, cls.cust_a_id = cls._register_and_login("Customer A", "custa613@example.com", "CustPass123!", phone="9876543210")
        cls.cust_b_headers, cls.cust_b_id = cls._register_and_login("Customer B", "custb613@example.com", "CustPass123!", phone="9876543211")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Toor Dal", "description": "Unpolished", "category": "Groceries", "price": 160.0, "is_active": True
        }, headers=cls.admin_headers)
        cls.product_id = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "1 kg", "sku": "TD-1KG-613", "unit": "kg", "mrp": 180.0, "price": 160.0, "is_default": True, "is_active": True
        }, headers=cls.admin_headers)
        cls.variant_id = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.variant_id, "quantity": 50, "reason": "Init"}, headers=cls.admin_headers)

        # Customer A places one store pickup order
        cls.client.post("/api/cart/items", json={"product_id": cls.product_id, "variant_id": cls.variant_id, "quantity": 2}, headers=cls.cust_a_headers)
        chk = cls.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=cls.cust_a_headers)
        cls.order_a_id = chk.json()["order"]["id"]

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
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]

    def test_01_admin_customer_list_filters_and_no_secrets(self):
        self.assertEqual(self.client.get("/api/admin/customers").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/customers", headers=self.cust_a_headers).status_code, 403)

        res = self.client.get("/api/admin/customers?has_orders=true", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)
        custs = res.json()["customers"]
        self.assertEqual(len(custs), 1)
        self.assertEqual(custs[0]["id"], self.cust_a_id)
        self.assertEqual(custs[0]["order_count"], 1)
        self.assertEqual(custs[0]["total_order_value"], 320.0)
        self.assertNotIn("password_hash", custs[0])

        # Search by ID
        by_id = self.client.get(f"/api/admin/customers?search={self.cust_b_id}", headers=self.admin_headers)
        self.assertEqual(by_id.status_code, 200)
        self.assertTrue(any(c["id"] == self.cust_b_id for c in by_id.json()["customers"]))

    def test_02_admin_customer_profile_notes_and_status(self):
        for ep in ("", "/orders", "/addresses", "/payments", "/loyalty", "/discounts", "/notifications", "/notes"):
            r = self.client.get(f"/api/admin/customers/{self.cust_a_id}{ep}", headers=self.admin_headers)
            self.assertEqual(r.status_code, 200, f"{ep}: {r.text}")

        # Add internal note (append-only, customer cannot access)
        n_res = self.client.post(f"/api/admin/customers/{self.cust_a_id}/notes", json={"note": "Prefers evening pickup."}, headers=self.admin_headers)
        self.assertEqual(n_res.status_code, 201)
        self.assertEqual(self.client.get(f"/api/admin/customers/{self.cust_a_id}/notes", headers=self.cust_a_headers).status_code, 403)

        # Admin cannot deactivate self
        self.assertEqual(self.client.patch(f"/api/admin/customers/{self.admin_id}/status", json={"is_active": False}, headers=self.admin_headers).status_code, 400)

        # Deactivate Customer B -> blocked from protected endpoints, historical detail still visible to admin, then reactivate
        deact = self.client.patch(f"/api/admin/customers/{self.cust_b_id}/status", json={"is_active": False}, headers=self.admin_headers)
        self.assertEqual(deact.status_code, 200)
        self.assertEqual(self.client.get("/api/users/me", headers=self.cust_b_headers).status_code, 401)
        self.assertEqual(self.client.get(f"/api/admin/customers/{self.cust_b_id}", headers=self.admin_headers).status_code, 200)

        react = self.client.patch(f"/api/admin/customers/{self.cust_b_id}/status", json={"is_active": True}, headers=self.admin_headers)
        self.assertEqual(react.status_code, 200)
        self.assertEqual(self.client.get("/api/users/me", headers=self.cust_b_headers).status_code, 200)

    def test_03_customer_self_service_profile_and_phone_validation(self):
        bad_phone = self.client.put("/api/users/me/profile", json={"name": "Customer A", "phone": "123"}, headers=self.cust_a_headers)
        self.assertEqual(bad_phone.status_code, 422)

        ok_upd = self.client.put("/api/users/me/profile", json={"name": "Customer A Updated", "phone": "9876501234"}, headers=self.cust_a_headers)
        self.assertEqual(ok_upd.status_code, 200)
        self.assertEqual(ok_upd.json()["user"]["name"], "Customer A Updated")
        self.assertEqual(ok_upd.json()["user"]["phone"], "9876501234")

    def test_04_support_desk_lifecycle_privacy_and_internal_notes(self):
        # Customer B cannot link Customer A's order
        bad_order = self.client.post("/api/support/tickets", json={
            "category": "order_issue", "subject": "Wrong order", "description": "Checking", "order_id": self.order_a_id
        }, headers=self.cust_b_headers)
        self.assertEqual(bad_order.status_code, 404)

        # Customer A creates ticket (even if notification fails, ticket still succeeds)
        with patch.object(main, "enqueue_notification", side_effect=RuntimeError("Notif down")):
            t_res = self.client.post("/api/support/tickets", json={
                "category": "store_pickup_issue",
                "subject": "Pickup timing question",
                "description": "Can I pick up after 6 PM?",
                "order_id": self.order_a_id,
            }, headers=self.cust_a_headers)
        self.assertEqual(t_res.status_code, 201, t_res.text)
        tid = t_res.json()["ticket"]["id"]

        # Customer B cannot view, reply, or reopen Customer A's ticket
        self.assertEqual(self.client.get(f"/api/support/tickets/{tid}", headers=self.cust_b_headers).status_code, 404)
        self.assertEqual(self.client.post(f"/api/support/tickets/{tid}/messages", json={"message": "Hi"}, headers=self.cust_b_headers).status_code, 404)
        self.assertEqual(self.client.post(f"/api/support/tickets/{tid}/reopen", headers=self.cust_b_headers).status_code, 404)

        # Admin assigns, posts internal note + public reply
        self.assertEqual(self.client.patch(f"/api/admin/support/tickets/{tid}/assign", json={"assigned_to": self.admin_id}, headers=self.admin_headers).status_code, 200)
        self.assertEqual(self.client.post(f"/api/admin/support/tickets/{tid}/messages", json={"message": "INTERNAL: Check shelf 3", "is_internal_note": True}, headers=self.admin_headers).status_code, 201)
        self.assertEqual(self.client.post(f"/api/admin/support/tickets/{tid}/messages", json={"message": "Yes, you can pick up until 8 PM.", "is_internal_note": False}, headers=self.admin_headers).status_code, 201)

        # Customer A sees public reply ONLY, never internal note
        cust_view = self.client.get(f"/api/support/tickets/{tid}", headers=self.cust_a_headers).json()
        msg_texts = [m["message"] for m in cust_view["messages"]]
        self.assertIn("Yes, you can pick up until 8 PM.", msg_texts)
        self.assertFalse(any("INTERNAL:" in txt for txt in msg_texts))

        # Customer A notifications contain ticket_reply, never internal note
        a_notifs = self.client.get("/api/notifications", headers=self.cust_a_headers).json()["notifications"]
        self.assertTrue(any(n["notification_type"] == "ticket_reply" and n["related_entity_id"] == tid for n in a_notifs))
        self.assertFalse(any("INTERNAL:" in n["message"] for n in a_notifs))

        # Admin sees internal note
        adm_view = self.client.get(f"/api/admin/support/tickets/{tid}", headers=self.admin_headers).json()
        self.assertTrue(any(m["is_internal_note"] == 1 and "INTERNAL:" in m["message"] for m in adm_view["messages"]))

        # Status transitions: open -> resolved -> reopen -> closed -> cannot reply or transition
        self.assertEqual(self.client.patch(f"/api/admin/support/tickets/{tid}/status", json={"status": "resolved"}, headers=self.admin_headers).status_code, 200)
        self.assertEqual(self.client.post(f"/api/support/tickets/{tid}/reopen", headers=self.cust_a_headers).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/admin/support/tickets/{tid}/status", json={"status": "closed"}, headers=self.admin_headers).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/admin/support/tickets/{tid}/status", json={"status": "open"}, headers=self.admin_headers).status_code, 409)
        self.assertEqual(self.client.post(f"/api/support/tickets/{tid}/messages", json={"message": "After close"}, headers=self.cust_a_headers).status_code, 409)

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])


if __name__ == "__main__":
    unittest.main()
