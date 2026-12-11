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
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import uvicorn

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step617_{os.getpid()}.db")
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

    def get_raw(self, path, headers=None):
        req = urllib.request.Request(f"{self.base_url}{path}", method="GET", headers=dict(headers or {}))
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()


class Step617InvoicesReceiptsTests(unittest.TestCase):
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

        cls.owner_headers = cls._register_and_login("Store Owner", "owner617@example.com", "OwnerPass123!", make_admin=True)
        cls.cust_a_headers = cls._register_and_login("Customer A", "custa617@example.com", "CustPass123!")
        cls.cust_b_headers = cls._register_and_login("Customer B", "custb617@example.com", "CustPass123!")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Chana Dal", "description": "Split Bengal gram", "category": "Groceries", "price": 110.0, "is_active": True
        }, headers=cls.owner_headers)
        cls.product_id = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "1 kg", "sku": "CD-1KG-617", "unit": "kg", "mrp": 125.0, "price": 110.0, "is_default": True, "is_active": True
        }, headers=cls.owner_headers)
        cls.variant_id = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.variant_id, "quantity": 50, "reason": "Init"}, headers=cls.owner_headers)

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
    def _register_and_login(cls, name, email, password, make_admin=False):
        cls.client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
        if make_admin:
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
            database.init_db()
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_01_online_invoice_snapshots_ownership_and_immutability(self):
        self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 2}, headers=self.cust_a_headers)
        ord1 = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=self.cust_a_headers).json()["order"]
        o1_id = ord1["id"]

        inv1 = self.client.get(f"/api/orders/{o1_id}/invoice", headers=self.cust_a_headers)
        self.assertEqual(inv1.status_code, 200, inv1.text)
        self.assertEqual(inv1.json()["invoice"]["business_name_snapshot"], "Sri Sai Balaji Kirana and General Stores")
        self.assertTrue(inv1.json()["invoice"]["invoice_number"].startswith("INV-SHP-"))

        # Customer B cannot access Customer A's invoice; unauthenticated returns 401
        self.assertEqual(self.client.get(f"/api/orders/{o1_id}/invoice", headers=self.cust_b_headers).status_code, 404)
        self.assertEqual(self.client.get(f"/api/orders/{o1_id}/invoice").status_code, 401)

        # Update invoice settings -> historical invoice 1 stays unchanged, new order gets new snapshot
        self.client.put("/api/admin/settings", json={
            "settings": {
                "invoice_business_name": "Sri Sai Balaji Updated Name",
                "invoice_prefix": "SSB-2026-",
            }
        }, headers=self.owner_headers)

        inv1_after = self.client.get(f"/api/orders/{o1_id}/invoice", headers=self.cust_a_headers).json()["invoice"]
        self.assertEqual(inv1_after["business_name_snapshot"], "Sri Sai Balaji Kirana and General Stores")

        self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_a_headers)
        ord2 = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=self.cust_a_headers).json()["order"]
        inv2 = self.client.get(f"/api/orders/{ord2['id']}/invoice", headers=self.cust_a_headers).json()["invoice"]
        self.assertEqual(inv2["business_name_snapshot"], "Sri Sai Balaji Updated Name")
        self.assertTrue(inv2["invoice_number"].startswith("SSB-2026-"))

        # Admin invoice endpoints
        self.assertEqual(self.client.get(f"/api/admin/orders/{o1_id}/invoice", headers=self.owner_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/invoices", headers=self.owner_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/invoices", headers=self.cust_a_headers).status_code, 403)

    def test_02_pos_receipts_and_db_integrity(self):
        pos = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-RCP-617-1",
            "payment_method": "CASH",
            "items": [{"variant_id": self.variant_id, "quantity": 2}],
        }, headers=self.owner_headers)
        self.assertEqual(pos.status_code, 201, pos.text)
        sale_id = pos.json()["sale"]["id"]
        rcp_num = pos.json()["receipt"]["receipt_number"]
        self.assertTrue(rcp_num.startswith("RCP-"))

        rcp_res = self.client.get(f"/api/admin/inventory/in-store-sales/{sale_id}/receipt", headers=self.owner_headers)
        self.assertEqual(rcp_res.status_code, 200)
        self.assertEqual(rcp_res.json()["receipt"]["receipt_number"], rcp_num)
        self.assertEqual(len(rcp_res.json()["items"]), 1)

        list_res = self.client.get("/api/admin/receipts", headers=self.owner_headers)
        self.assertEqual(list_res.status_code, 200)
        self.assertTrue(any(r["receipt_number"] == rcp_num for r in list_res.json()["receipts"]))
        self.assertEqual(self.client.get("/api/admin/receipts", headers=self.cust_a_headers).status_code, 403)

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_03_pdf_generation_payment_receipts_cod_and_refunds(self):
        # 1. Historical price snapshot: place order at 110.0, then change variant price to 150.0
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_a_headers).status_code, 201)
        ord_rzp = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "RAZORPAY"}, headers=self.cust_a_headers).json()["order"]
        oid = ord_rzp["id"]
        self.assertEqual(self.client.put(f"/api/admin/products/{self.product_id}/variants/{self.variant_id}", json={
            "variant_name": "1 kg", "sku": "CD-1KG-617", "unit": "kg", "mrp": 160.0, "price": 150.0, "is_default": True, "is_active": True
        }, headers=self.owner_headers).status_code, 200)
        inv_detail = self.client.get(f"/api/orders/{oid}/invoice", headers=self.cust_a_headers).json()
        self.assertEqual(inv_detail["invoice"]["grand_total_snapshot"], 110.0)
        # Restore price back to 110.0 for remaining tests
        self.client.put(f"/api/admin/products/{self.product_id}/variants/{self.variant_id}", json={
            "variant_name": "1 kg", "sku": "CD-1KG-617", "unit": "kg", "mrp": 125.0, "price": 110.0, "is_default": True, "is_active": True
        }, headers=self.owner_headers)

        # Customer A invoice list, detail, PDF; Customer B blocked
        my_invs = self.client.get("/api/invoices", headers=self.cust_a_headers).json()["invoices"]
        inv_id = next(i["id"] for i in my_invs if i["order_id"] == oid)
        st_pdf, pdf_bytes = self.client.get_raw(f"/api/invoices/{inv_id}/pdf", headers=self.cust_a_headers)
        self.assertEqual(st_pdf, 200)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertEqual(self.client.get_raw(f"/api/invoices/{inv_id}/pdf", headers=self.cust_b_headers)[0], 404)
        self.assertEqual(self.client.get_raw(f"/api/admin/invoices/{inv_id}/pdf", headers=self.owner_headers)[0], 200)

        # 2. Pending & failed Razorpay must NOT generate a payment receipt
        sec = "sec_617_rzp"
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_617", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": "order_rzp_617", "amount": 11000, "currency": "INR", "status": "created"}):
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_a_headers).status_code, 200)
            self.assertEqual(self.client.post(f"/api/payments/razorpay/fail/{oid}", json={"razorpay_order_id": "order_rzp_617", "reason": "Dismissed"}, headers=self.cust_a_headers).status_code, 200)
            self.assertFalse(any(r["order_id"] == oid for r in self.client.get("/api/receipts", headers=self.cust_a_headers).json()["receipts"]))

            # Verify payment -> creates exactly 1 online_payment receipt
            sig = hmac.new(sec.encode(), b"order_rzp_617|pay_617_ok", hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": "order_rzp_617", "razorpay_payment_id": "pay_617_ok", "razorpay_signature": sig
            }, headers=self.cust_a_headers).status_code, 200)
            rcpts = [r for r in self.client.get("/api/receipts", headers=self.cust_a_headers).json()["receipts"] if r["order_id"] == oid]
            self.assertEqual(len(rcpts), 1)
            self.assertEqual(rcpts[0]["receipt_type"], "online_payment")
            st_rpdf, rpdf = self.client.get_raw(f"/api/receipts/{rcpts[0]['id']}/pdf", headers=self.cust_a_headers)
            self.assertEqual(st_rpdf, 200)
            self.assertTrue(rpdf.startswith(b"%PDF-1.4"))
            self.assertEqual(self.client.get_raw(f"/api/receipts/{rcpts[0]['id']}/pdf", headers=self.cust_b_headers)[0], 404)

            # Failed refund does NOT generate refund_confirmation; succeeded refund generates 1
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_617_fail", "status": "failed"}):
                self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"reason": "Fail"}, headers=self.owner_headers).status_code, 200)
            self.assertFalse(any(r["order_id"] == oid and r["receipt_type"] == "refund_confirmation" for r in self.client.get("/api/receipts", headers=self.cust_a_headers).json()["receipts"]))
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_617_ok", "status": "processed"}):
                self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"reason": "Refund"}, headers=self.owner_headers).status_code, 200)
            ref_rcpts = [r for r in self.client.get("/api/receipts", headers=self.cust_a_headers).json()["receipts"] if r["order_id"] == oid and r["receipt_type"] == "refund_confirmation"]
            self.assertEqual(len(ref_rcpts), 1)

        # 3. COD pending -> no cod_collection receipt; COD collected -> 1 cod_collection receipt
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.product_id, "variant_id": self.variant_id, "quantity": 1}, headers=self.cust_a_headers).status_code, 201)
        cod_ord = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": "COD"}, headers=self.cust_a_headers).json()["order"]
        self.assertFalse(any(r["order_id"] == cod_ord["id"] for r in self.client.get("/api/receipts", headers=self.cust_a_headers).json()["receipts"]))
        self.assertEqual(self.client.put(f"/api/admin/payments/cod/{cod_ord['id']}", json={"status": "collected"}, headers=self.owner_headers).status_code, 200)
        cod_rcpts = [r for r in self.client.get("/api/receipts", headers=self.cust_a_headers).json()["receipts"] if r["order_id"] == cod_ord["id"] and r["receipt_type"] == "cod_collection"]
        self.assertEqual(len(cod_rcpts), 1)

        # 4. POS receipt PDF download does NOT change stock
        pos = self.client.post("/api/admin/inventory/in-store-sale", json={
            "sale_reference": "POS-PDF-617", "payment_method": "CASH", "items": [{"variant_id": self.variant_id, "quantity": 1}]
        }, headers=self.owner_headers)
        sale_id = pos.json()["sale"]["id"]
        stock_after_sale = self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"]
        st_pos_pdf, pos_pdf = self.client.get_raw(f"/api/admin/inventory/in-store-sales/{sale_id}/receipt/pdf", headers=self.owner_headers)
        self.assertEqual(st_pos_pdf, 200)
        self.assertTrue(pos_pdf.startswith(b"%PDF-1.4"))
        self.assertEqual(self.client.get(f"/api/products/{self.product_id}").json()["product"]["variants"][0]["stock"], stock_after_sale)

    def test_04_concurrency_config_validation_and_rbac(self):
        # Invalid GSTIN rejected (422), valid config saved (200)
        self.assertEqual(self.client.put("/api/admin/invoices/config", json={"invoice_gstin": "BAD"}, headers=self.owner_headers).status_code, 422)
        self.assertEqual(self.client.put("/api/admin/invoices/config", json={"invoice_prefix": "SSB-", "invoice_fy_format": "YYYY-YY"}, headers=self.owner_headers).status_code, 200)

        # Staff RBAC: pos_cashier cannot access invoices config or online invoices
        self.client.post("/api/admin/staff", json={
            "name": "Cashier617", "email": "cashier617@example.com", "temporary_password": "TempPass123!", "role_key": "pos_cashier"
        }, headers=self.owner_headers)
        ch = self._register_and_login_existing("cashier617@example.com", "TempPass123!")
        self.assertEqual(self.client.get("/api/admin/invoices/config", headers=ch).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/invoices/config", json={"invoice_prefix": "HACK-"}, headers=ch).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/invoices", headers=ch).status_code, 403)

        # Concurrent sequential document numbering produces 4 unique numbers
        def _next_num(_i):
            with database.get_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                n = database.next_document_number(conn, "conc_test", "CONC-", "YYYY-YY")
                conn.commit()
                return n

        with ThreadPoolExecutor(max_workers=4) as pool:
            nums = list(pool.map(_next_num, range(4)))
        self.assertEqual(len(set(nums)), 4, f"Duplicate numbers generated: {nums}")

    @classmethod
    def _register_and_login_existing(cls, email, password):
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}


if __name__ == "__main__":
    unittest.main()
