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

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step616_{os.getpid()}.db")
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


class Step616StaffPermissionsTests(unittest.TestCase):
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

        # Legacy admin migrated to Owner + Customer
        cls.owner_headers, cls.owner_id = cls._register_and_login("Store Owner", "owner616@example.com", "OwnerPass123!", make_legacy_admin=True)
        cls.cust_headers, cls.cust_id = cls._register_and_login("Customer A", "custa616@example.com", "CustPass123!")

        # Seed product + variant + stock
        p_res = cls.client.post("/api/admin/products", json={
            "name": "Urad Dal", "description": "Whole urad", "category": "Groceries", "price": 150.0, "is_active": True
        }, headers=cls.owner_headers)
        cls.product_id = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "1 kg", "sku": "UD-1KG-616", "unit": "kg", "mrp": 165.0, "price": 150.0, "is_default": True, "is_active": True
        }, headers=cls.owner_headers)
        cls.variant_id = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.variant_id, "quantity": 50, "reason": "Init"}, headers=cls.owner_headers)

        # Customer places one pickup order + support ticket
        cls.client.post("/api/cart/items", json={"product_id": cls.product_id, "variant_id": cls.variant_id, "quantity": 1}, headers=cls.cust_headers)
        cls.order_id = cls.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=cls.cust_headers).json()["order"]["id"]
        cls.ticket_id = cls.client.post("/api/support/tickets", json={"category": "order_issue", "subject": "Check", "description": "Need info", "order_id": cls.order_id}, headers=cls.cust_headers).json()["ticket"]["id"]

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
    def _register_and_login(cls, name, email, password, make_legacy_admin=False):
        cls.client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
        if make_legacy_admin:
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
            database.init_db()  # verify migration assigns owner role
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]

    def _login(self, email, password):
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        return res.status_code, ({"Authorization": f"Bearer {res.json()['access_token']}"} if res.status_code == 200 else None), res.json()

    def test_01_auth_migration_and_customer_restrictions(self):
        # Owner retains full access
        perms = self.client.get("/api/users/me/permissions", headers=self.owner_headers).json()
        self.assertTrue(perms["is_owner"])
        self.assertIn("staff.create", perms["permissions"])
        self.assertEqual(self.client.get("/api/admin/staff", headers=self.owner_headers).status_code, 200)

        # Customer remains customer & cannot access staff or admin APIs
        c_perms = self.client.get("/api/users/me/permissions", headers=self.cust_headers).json()
        self.assertEqual(c_perms["permissions"], [])
        self.assertEqual(self.client.get("/api/admin/staff", headers=self.cust_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/staff").status_code, 401)

        # Customer profile update cannot escalate role
        self.client.put("/api/users/me", json={"name": "Cust A", "role": "admin"}, headers=self.cust_headers)
        self.assertEqual(database.fetch_one("SELECT role FROM users WHERE id=?", (self.cust_id,))["role"], "customer")

    def test_02_staff_lifecycle_and_owner_protection(self):
        # Owner creates manager + pos_cashier
        mgr = self.client.post("/api/admin/staff", json={
            "name": "Store Manager", "email": "mgr616@example.com", "temporary_password": "TempPass123!", "role_key": "manager"
        }, headers=self.owner_headers)
        self.assertEqual(mgr.status_code, 201, mgr.text)
        mgr_id = mgr.json()["staff"]["id"]
        self.assertNotIn("password_hash", mgr.text)

        # Duplicate email rejected
        dup = self.client.post("/api/admin/staff", json={
            "name": "Dup", "email": "mgr616@example.com", "temporary_password": "TempPass123!", "role_key": "manager"
        }, headers=self.owner_headers)
        self.assertEqual(dup.status_code, 409)

        # Last active owner cannot be deactivated or demoted
        self.assertEqual(self.client.post(f"/api/admin/staff/{self.owner_id}/deactivate", headers=self.owner_headers).status_code, 400)
        self.assertEqual(self.client.put(f"/api/admin/staff/{self.owner_id}/roles", json={"role_keys": ["manager"]}, headers=self.owner_headers).status_code, 403)

        # Manager logs in, cannot create staff, cannot assign owner, cannot edit own role
        st, mgr_h, _ = self._login("mgr616@example.com", "TempPass123!")
        self.assertEqual(st, 200)
        self.assertEqual(self.client.post("/api/admin/staff", json={
            "name": "X", "email": "x616@example.com", "temporary_password": "TempPass123!", "role_key": "pos_cashier"
        }, headers=mgr_h).status_code, 403)
        self.assertEqual(self.client.put(f"/api/admin/staff/{mgr_id}/roles", json={"role_keys": ["owner"]}, headers=mgr_h).status_code, 403)

        # Deactivate manager -> existing token immediately rejected (401) and login rejected (401)
        self.assertEqual(self.client.post(f"/api/admin/staff/{mgr_id}/deactivate", headers=self.owner_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/orders", headers=mgr_h).status_code, 401)
        self.assertEqual(self._login("mgr616@example.com", "TempPass123!")[0], 401)

        # Reactivate manager -> can log in again
        self.assertEqual(self.client.post(f"/api/admin/staff/{mgr_id}/reactivate", headers=self.owner_headers).status_code, 200)
        self.assertEqual(self._login("mgr616@example.com", "TempPass123!")[0], 200)

    def test_03_granular_role_permissions_and_live_revocation(self):
        # 1. POS Cashier
        self.client.post("/api/admin/staff", json={
            "name": "Cashier", "email": "pos616@example.com", "temporary_password": "TempPass123!", "role_key": "pos_cashier"
        }, headers=self.owner_headers)
        _, pos_h, _ = self._login("pos616@example.com", "TempPass123!")
        pos_sale = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-616-1", "payment_method": "CASH", "items": [{"variant_id": self.variant_id, "quantity": 1}]
        }, headers=pos_h)
        self.assertEqual(pos_sale.status_code, 201, pos_sale.text)
        # POS cashier cannot adjust inventory, update settings, or export reports
        self.assertEqual(self.client.post("/api/admin/inventory/adjust", json={"variant_id": self.variant_id, "quantity_change": -1, "reason": "Test"}, headers=pos_h).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"brand_name": "Hack"}}, headers=pos_h).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/reports/summary", headers=pos_h).status_code, 403)

        # 2. Inventory Staff
        self.client.post("/api/admin/staff", json={
            "name": "Inv Staff", "email": "inv616@example.com", "temporary_password": "TempPass123!", "role_key": "inventory_staff"
        }, headers=self.owner_headers)
        _, inv_h, _ = self._login("inv616@example.com", "TempPass123!")
        self.assertEqual(self.client.get("/api/admin/inventory/low-stock", headers=inv_h).status_code, 200)
        self.assertEqual(self.client.post("/api/admin/inventory/restock", json={"variant_id": self.variant_id, "quantity": 5, "reason": "Restock"}, headers=inv_h).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/payments", headers=inv_h).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/roles", headers=inv_h).status_code, 403)

        # 3. Order Staff
        self.client.post("/api/admin/staff", json={
            "name": "Order Staff", "email": "ord616@example.com", "temporary_password": "TempPass123!", "role_key": "order_staff"
        }, headers=self.owner_headers)
        _, ord_h, _ = self._login("ord616@example.com", "TempPass123!")
        self.assertEqual(self.client.get("/api/admin/orders", headers=ord_h).status_code, 200)
        self.assertEqual(self.client.put(f"/api/admin/orders/{self.order_id}/tracking", json={"status": "confirmed"}, headers=ord_h).status_code, 200)
        # Order staff does NOT have orders.cancel or settings.manage
        self.assertEqual(self.client.put(f"/api/admin/orders/{self.order_id}/tracking", json={"status": "cancelled"}, headers=ord_h).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/settings", json={"settings": {"cod_enabled": False}}, headers=ord_h).status_code, 403)

        # 4. Support Staff + live permission revocation
        sup = self.client.post("/api/admin/staff", json={
            "name": "Support Staff", "email": "sup616@example.com", "temporary_password": "TempPass123!", "role_key": "support_staff"
        }, headers=self.owner_headers)
        sup_id = sup.json()["staff"]["id"]
        _, sup_h, _ = self._login("sup616@example.com", "TempPass123!")
        self.assertEqual(self.client.get("/api/admin/support/tickets", headers=sup_h).status_code, 200)
        self.assertEqual(self.client.post(f"/api/admin/support/tickets/{self.ticket_id}/messages", json={"message": "We are checking."}, headers=sup_h).status_code, 201)
        self.assertEqual(self.client.get("/api/admin/payments", headers=sup_h).status_code, 403)

        # Reassign support staff to pos_cashier -> old token loses support.view immediately!
        self.assertEqual(self.client.put(f"/api/admin/staff/{sup_id}/roles", json={"role_keys": ["pos_cashier"]}, headers=self.owner_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/support/tickets", headers=sup_h).status_code, 403)

        # Unknown permission key & inactive role rejected
        roles = self.client.get("/api/admin/roles", headers=self.owner_headers).json()["roles"]
        cashier_role_id = next(r["id"] for r in roles if r["role_key"] == "pos_cashier")
        self.assertEqual(self.client.put(f"/api/admin/roles/{cashier_role_id}/permissions", json={"permission_keys": ["fake.perm"]}, headers=self.owner_headers).status_code, 422)

        # Audit logs never contain passwords or tokens
        aud = self.client.get("/api/admin/rbac/audit", headers=self.owner_headers)
        self.assertEqual(aud.status_code, 200)
        self.assertNotIn("TempPass123!", aud.text)
        self.assertNotIn("OwnerPass123!", aud.text)

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_04_self_escalation_and_direct_api_isolation(self):
        # Customer cannot escalate own role/permissions via profile update endpoints
        for ep in ("/api/users/me", "/api/users/me/profile"):
            r = self.client.put(ep, json={"name": "Cust A", "phone": "9000000002", "role": "admin", "permissions": ["settings.manage"]}, headers=self.cust_headers)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["user"]["role"], "customer")
        self.assertEqual(self.client.get("/api/admin/dashboard", headers=self.cust_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/customers", headers=self.cust_headers).status_code, 403)

        # Direct API calls by limited staff (pos_cashier) cannot bypass frontend route guards
        _, pos_h, _ = self._login("pos616@example.com", "TempPass123!")
        for blocked_ep in (
            "/api/admin/customers",
            "/api/admin/payments",
            "/api/admin/reports/summary",
            "/api/admin/settings",
            "/api/admin/staff",
            "/api/admin/roles",
            f"/api/admin/orders/{self.order_id}/refund",
        ):
            method = self.client.post if blocked_ep.endswith("/refund") else self.client.get
            self.assertEqual(method(blocked_ep, headers=pos_h).status_code, 403, blocked_ep)


if __name__ == "__main__":
    unittest.main()
