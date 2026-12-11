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
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step7_4_{os.getpid()}.db")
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


class Step74RazorpayStagingQATests(unittest.TestCase):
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

        cls.admin_h, _ = cls._reg_login("Owner74", "owner74@example.com", "OwnerPass123!", make_admin=True)
        cls.cust_h, _ = cls._reg_login("Cust74A", "custa74@example.com", "CustPass123!")
        cls.other_h, _ = cls._reg_login("Cust74B", "custb74@example.com", "CustPass123!")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Moong Dal 74", "description": "QA", "category": "Groceries", "price": 80.0, "is_active": True
        }, headers=cls.admin_h)
        cls.pid = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.pid}/variants", json={
            "variant_name": "1 kg", "sku": "MD74-1KG", "unit": "kg", "mrp": 90.0, "price": 80.0, "is_default": True, "is_active": True
        }, headers=cls.admin_h)
        cls.vid = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.vid, "quantity": 60, "reason": "Init74"}, headers=cls.admin_h)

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
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]

    def _new_order(self, qty=2, payment_method="RAZORPAY"):
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.pid, "variant_id": self.vid, "quantity": qty}, headers=self.cust_h).status_code, 201)
        co = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": payment_method}, headers=self.cust_h)
        self.assertEqual(co.status_code, 201, co.text)
        return co.json()["order"]

    def _send_wh(self, payload, wh_sec, event_id, sig_override=None):
        body = json.dumps(payload).encode("utf-8")
        sig = sig_override if sig_override is not None else hmac.new(wh_sec.encode(), body, hashlib.sha256).hexdigest()
        return self.client.post(
            "/api/payments/razorpay/webhook",
            content=body,
            headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
        )

    def test_01_webhook_amount_currency_and_entity_validation(self):
        order = self._new_order(qty=2)  # Rs 160.00 -> 16000 paise
        oid = order["id"]
        rzp_oid = "order_rzp_74_amt"
        wh_sec = "whsec_74_amt"

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_74", "RAZORPAY_KEY_SECRET": "sec_74", "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": rzp_oid, "amount": 16000, "currency": "INR", "status": "created"}):
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).status_code, 200)

        with patch.dict(os.environ, {"RAZORPAY_WEBHOOK_SECRET": wh_sec}):
            # Invalid webhook signature -> 400
            self.assertEqual(
                self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": rzp_oid, "amount": 16000, "currency": "INR"}}}}, wh_sec, "e_bad_sig", sig_override="invalid").status_code,
                400,
            )
            # Missing entity fields -> 400
            self.assertEqual(
                self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "amount": 16000, "currency": "INR"}}}}, wh_sec, "e_miss_oid").status_code,
                400,
            )
            self.assertEqual(
                self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": rzp_oid, "currency": "INR"}}}}, wh_sec, "e_miss_amt").status_code,
                400,
            )
            # Lower captured amount -> 400
            self.assertEqual(
                self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": rzp_oid, "amount": 15900, "currency": "INR"}}}}, wh_sec, "e_low").status_code,
                400,
            )
            # Higher captured amount -> 400
            self.assertEqual(
                self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": rzp_oid, "amount": 16100, "currency": "INR"}}}}, wh_sec, "e_high").status_code,
                400,
            )
            # Wrong currency -> 400
            self.assertEqual(
                self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": rzp_oid, "amount": 16000, "currency": "USD"}}}}, wh_sec, "e_curr").status_code,
                400,
            )
            # Order still unpaid after all rejected webhooks
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "pending")

            # Wrong Razorpay order reference -> ignored, local order stays pending
            r_wrong_ref = self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_x", "order_id": "order_nonexistent_74", "amount": 16000, "currency": "INR"}}}}, wh_sec, "e_wrong_ref")
            self.assertEqual(r_wrong_ref.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "pending")

            # Exact amount + INR -> marks paid
            r_ok = self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_ok_74", "order_id": rzp_oid, "amount": 16000, "currency": "INR"}}}}, wh_sec, "e_ok_74")
            self.assertEqual(r_ok.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "paid")

            # Duplicate & captured after already-paid + out-of-order payment.failed
            r_dup = self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_ok_74", "order_id": rzp_oid, "amount": 16000, "currency": "INR"}}}}, wh_sec, "e_ok_74")
            self.assertTrue(r_dup.json().get("already_processed"))
            r_cap2 = self._send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_ok_74", "order_id": rzp_oid, "amount": 16000, "currency": "INR"}}}}, wh_sec, "e_ok_74_2")
            self.assertEqual(r_cap2.status_code, 200)
            r_late_fail = self._send_wh({"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_ok_74", "order_id": rzp_oid, "error_description": "Late"}}}}, wh_sec, "e_late_fail_74")
            self.assertEqual(r_late_fail.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "paid")

    def test_02_checkout_verify_fail_dismiss_retry_and_cod_isolation(self):
        order = self._new_order(qty=1)  # Rs 80.00
        oid = order["id"]
        sec = "sec_74_flow"
        cnt = [0]
        def _gw(_p, method="POST", payload=None):
            cnt[0] += 1
            return {"id": f"order_rzp_74_f_{cnt[0]}", "amount": payload["amount"], "currency": "INR", "status": "created"}

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_74", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", side_effect=_gw):
            c1 = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).json()
            # Checkout dismissed / failed
            self.assertEqual(self.client.post(f"/api/payments/razorpay/fail/{oid}", json={"razorpay_order_id": c1["razorpay_order_id"], "reason": "Payment cancelled by user"}, headers=self.cust_h).status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "failed")

            # Retry creates fresh order, verify succeeds, duplicate verify rejected
            c2 = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).json()
            self.assertNotEqual(c2["razorpay_order_id"], c1["razorpay_order_id"])
            pid = "pay_74_retry_ok"
            sig = hmac.new(sec.encode(), f"{c2['razorpay_order_id']}|{pid}".encode(), hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post(f"/api/payments/razorpay/verify/{oid}", json={"razorpay_order_id": c2["razorpay_order_id"], "razorpay_payment_id": pid, "razorpay_signature": sig}, headers=self.cust_h).status_code, 200)
            self.assertEqual(self.client.post(f"/api/payments/razorpay/verify/{oid}", json={"razorpay_order_id": c2["razorpay_order_id"], "razorpay_payment_id": pid, "razorpay_signature": sig}, headers=self.cust_h).status_code, 409)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.other_h).status_code, 404)

        # COD isolation: cannot use Razorpay refund or Razorpay create
        cod_order = self._new_order(qty=1, payment_method="COD")
        self.assertEqual(self.client.post(f"/api/admin/orders/{cod_order['id']}/refund", json={"reason": "COD"}, headers=self.admin_h).status_code, 400)

    def test_03_refund_lifecycle_auth_and_inventory_preservation(self):
        order = self._new_order(qty=2)  # Rs 160.00
        oid = order["id"]
        sec = "sec_74_ref"
        wh_sec = "whsec_74_ref"
        rzp_oid = "order_rzp_74_ref"
        rzp_pid = "pay_rzp_74_ref"

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_74", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": rzp_oid, "amount": 16000, "currency": "INR", "status": "created"}):
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).status_code, 200)
            sig = hmac.new(sec.encode(), f"{rzp_oid}|{rzp_pid}".encode(), hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post(f"/api/payments/razorpay/verify/{oid}", json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": rzp_pid, "razorpay_signature": sig}, headers=self.cust_h).status_code, 200)

        stock_before = self.client.get(f"/api/products/{self.pid}").json()["product"]["variants"][0]["stock"]

        # Unauthenticated & customer cannot initiate refund
        self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"reason": "No auth"}).status_code, 401)
        self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"reason": "Cust"}, headers=self.cust_h).status_code, 403)

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_74", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_WEBHOOK_SECRET": wh_sec, "RAZORPAY_MODE": "test"}):
            # Over-refund rejected
            self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"amount": 200.0}, headers=self.admin_h).status_code, 400)
            # Partial refund -> processing; duplicate -> 409; refund.failed webhook -> refund_failed; retry full -> refunded
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_74_1", "status": "pending"}):
                self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"amount": 60.0, "reason": "Partial"}, headers=self.admin_h).status_code, 200)
            self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"amount": 60.0}, headers=self.admin_h).status_code, 409)
            self.assertEqual(self._send_wh({"event": "refund.failed", "payload": {"refund": {"entity": {"id": "rfnd_74_1"}}}}, wh_sec, "e_rf_fail_74").status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "refund_failed")

            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_74_2", "status": "processed"}):
                self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"reason": "Full"}, headers=self.admin_h).status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "refunded")

        # Inventory preserved (refund alone does not alter stock)
        self.assertEqual(self.client.get(f"/api/products/{self.pid}").json()["product"]["variants"][0]["stock"], stock_before)
        self.assertEqual(database.fetch_all("PRAGMA foreign_key_check"), [])


if __name__ == "__main__":
    unittest.main()
