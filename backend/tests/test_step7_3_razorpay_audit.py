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

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step7_3_{os.getpid()}.db")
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


class Step73RazorpayAuditTests(unittest.TestCase):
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

        cls.admin_h, _ = cls._reg_login("Owner73", "owner73@example.com", "OwnerPass123!", make_admin=True)
        cls.cust_h, _ = cls._reg_login("Cust73A", "custa73@example.com", "CustPass123!")
        cls.other_h, _ = cls._reg_login("Cust73B", "custb73@example.com", "CustPass123!")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Toor Dal 73", "description": "Audit", "category": "Groceries", "price": 65.0, "is_active": True
        }, headers=cls.admin_h)
        cls.pid = p_res.json()["product"]["id"]
        v_res = cls.client.post(f"/api/admin/products/{cls.pid}/variants", json={
            "variant_name": "1 kg", "sku": "TD73-1KG", "unit": "kg", "mrp": 75.0, "price": 65.0, "is_default": True, "is_active": True
        }, headers=cls.admin_h)
        cls.vid = v_res.json()["variant"]["id"]
        cls.client.post("/api/admin/inventory/restock", json={"variant_id": cls.vid, "quantity": 50, "reason": "Init73"}, headers=cls.admin_h)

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

    def _new_rzp_order(self, qty=2, payment_method="RAZORPAY"):
        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.pid, "variant_id": self.vid, "quantity": qty}, headers=self.cust_h).status_code, 201)
        co = self.client.post("/api/orders/checkout", json={"fulfillment_type": "store_pickup", "payment_method": payment_method}, headers=self.cust_h)
        self.assertEqual(co.status_code, 201, co.text)
        return co.json()["order"]

    def test_01_config_guards_and_order_creation(self):
        ord_rzp = self._new_rzp_order(qty=2)
        oid = ord_rzp["id"]

        # Missing credentials -> 503
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "", "RAZORPAY_MODE": "test"}):
            r_missing = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h)
            self.assertEqual(r_missing.status_code, 503)

        # Live key blocked while RAZORPAY_MODE=test -> 503
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_live_blocked", "RAZORPAY_KEY_SECRET": "sec", "RAZORPAY_MODE": "test"}):
            r_live = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h)
            self.assertEqual(r_live.status_code, 503)

        # Order creation: amount in paise, INR, unique order id, idempotent reuse, ownership & COD guards
        seen_payloads = []
        def _fake_gw(path, method="POST", payload=None):
            seen_payloads.append((path, payload))
            return {"id": f"order_rzp_73_{len(seen_payloads)}", "amount": payload["amount"], "currency": payload["currency"], "status": "created"}

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": "sec_test_73", "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", side_effect=_fake_gw):
            c1 = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h)
            self.assertEqual(c1.status_code, 200, c1.text)
            self.assertEqual(c1.json()["amount"], 13000)
            self.assertEqual(c1.json()["currency"], "INR")
            # Calling create again reuses open pending Razorpay order without calling gateway a second time
            c2 = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h)
            self.assertEqual(c2.status_code, 200)
            self.assertEqual(c2.json()["razorpay_order_id"], c1.json()["razorpay_order_id"])
            self.assertEqual(len(seen_payloads), 1)
            # Ownership guard
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.other_h).status_code, 404)

        cod_ord = self._new_rzp_order(qty=1, payment_method="COD")
        self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{cod_ord['id']}", headers=self.cust_h).status_code, 400)

    def test_02_successful_payment_and_security_guards(self):
        ord_rzp = self._new_rzp_order(qty=2)
        oid = ord_rzp["id"]
        sec = "sec_test_73_verify"

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": "order_rzp_73_ok", "amount": 13000, "currency": "INR", "status": "created"}):
            cr = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h)
            self.assertEqual(cr.status_code, 200)
            rzp_oid = cr.json()["razorpay_order_id"]

            # Invalid signature rejected, order stays pending
            bad_ver = self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_bad", "razorpay_signature": "bad_sig"
            }, headers=self.cust_h)
            self.assertEqual(bad_ver.status_code, 400)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "pending")

            # Other customer rejected
            pid = "pay_rzp_73_ok"
            good_sig = hmac.new(sec.encode(), f"{rzp_oid}|{pid}".encode(), hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": rzp_oid, "razorpay_payment_id": pid, "razorpay_signature": good_sig
            }, headers=self.other_h).status_code, 404)

            # Valid verify succeeds, invoice exists
            ver = self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": rzp_oid, "razorpay_payment_id": pid, "razorpay_signature": good_sig
            }, headers=self.cust_h)
            self.assertEqual(ver.status_code, 200, ver.text)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "paid")
            self.assertEqual(self.client.get(f"/api/orders/{oid}/invoice", headers=self.cust_h).status_code, 200)

            # Duplicate verify is safe
            ver2 = self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": rzp_oid, "razorpay_payment_id": pid, "razorpay_signature": good_sig
            }, headers=self.cust_h)
            self.assertIn(ver2.status_code, (200, 409))

    def test_03_failed_cancelled_timeout_and_retry_flows(self):
        ord_rzp = self._new_rzp_order(qty=1)
        oid = ord_rzp["id"]
        sec = "sec_test_73_fail"
        cnt = [0]
        def _gw(_p, method="POST", payload=None):
            cnt[0] += 1
            return {"id": f"order_rzp_73_retry_{cnt[0]}", "amount": payload["amount"], "currency": "INR", "status": "created"}

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", side_effect=_gw):
            c1 = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).json()
            # Timeout / checkout dismissed
            f1 = self.client.post(f"/api/payments/razorpay/fail/{oid}", json={"razorpay_order_id": c1["razorpay_order_id"], "reason": "Payment timed out"}, headers=self.cust_h)
            self.assertEqual(f1.status_code, 200)
            # Duplicate fail callback does not break state
            f2 = self.client.post(f"/api/payments/razorpay/fail/{oid}", json={"razorpay_order_id": c1["razorpay_order_id"], "reason": "Checkout closed"}, headers=self.cust_h)
            self.assertIn(f2.status_code, (200, 409))
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "failed")

            # Retry creates fresh Razorpay order
            c2 = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).json()
            self.assertNotEqual(c2["razorpay_order_id"], c1["razorpay_order_id"])

        # Cancelled order cannot be paid
        self.assertEqual(self.client.post(f"/api/orders/{oid}/cancel", json={"reason": "Cancel"}, headers=self.cust_h).status_code, 200)
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}):
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).status_code, 409)

    def test_04_webhooks_and_out_of_order_events(self):
        ord_rzp = self._new_rzp_order(qty=1)
        oid = ord_rzp["id"]
        wh_sec = "whsec_test_73"
        rzp_oid = "order_rzp_73_wh"

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": "sec_73", "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": rzp_oid, "amount": 6500, "currency": "INR", "status": "created"}):
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).status_code, 200)

        with patch.dict(os.environ, {"RAZORPAY_WEBHOOK_SECRET": wh_sec}):
            cap_body = json.dumps({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"id": "pay_wh_73", "order_id": rzp_oid, "amount": 6500, "currency": "INR", "status": "captured"}}},
            }).encode("utf-8")
            # Missing & invalid signature
            self.assertEqual(self.client.post("/api/payments/razorpay/webhook", content=cap_body).status_code, 400)
            self.assertEqual(self.client.post("/api/payments/razorpay/webhook", content=cap_body, headers={"X-Razorpay-Signature": "wrong"}).status_code, 400)

            # Valid payment.captured
            cap_sig = hmac.new(wh_sec.encode(), cap_body, hashlib.sha256).hexdigest()
            w1 = self.client.post("/api/payments/razorpay/webhook", content=cap_body, headers={"X-Razorpay-Signature": cap_sig, "X-Razorpay-Event-Id": "evt_cap_73"})
            self.assertEqual(w1.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "paid")

            # Duplicate & replayed event
            w2 = self.client.post("/api/payments/razorpay/webhook", content=cap_body, headers={"X-Razorpay-Signature": cap_sig, "X-Razorpay-Event-Id": "evt_cap_73"})
            self.assertEqual(w2.status_code, 200)
            self.assertTrue(w2.json().get("already_processed"))

            # Out-of-order payment.failed after paid must NOT downgrade order payment_status
            fail_body = json.dumps({
                "event": "payment.failed",
                "payload": {"payment": {"entity": {"id": "pay_wh_73", "order_id": rzp_oid, "error_description": "Late failure"}}},
            }).encode("utf-8")
            fail_sig = hmac.new(wh_sec.encode(), fail_body, hashlib.sha256).hexdigest()
            wf = self.client.post("/api/payments/razorpay/webhook", content=fail_body, headers={"X-Razorpay-Signature": fail_sig, "X-Razorpay-Event-Id": "evt_fail_late_73"})
            self.assertEqual(wf.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "paid")

    def test_05_refunds_full_partial_duplicate_failed_and_db_integrity(self):
        ord_rzp = self._new_rzp_order(qty=2)  # Rs 130.00
        oid = ord_rzp["id"]
        sec = "sec_73_ref"
        wh_sec = "whsec_73_ref"
        rzp_oid = "order_rzp_73_ref"
        rzp_pid = "pay_rzp_73_ref"

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": rzp_oid, "amount": 13000, "currency": "INR", "status": "created"}):
            self.assertEqual(self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h).status_code, 200)
            sig = hmac.new(sec.encode(), f"{rzp_oid}|{rzp_pid}".encode(), hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": rzp_oid, "razorpay_payment_id": rzp_pid, "razorpay_signature": sig
            }, headers=self.cust_h).status_code, 200)

        stock_before = self.client.get(f"/api/products/{self.pid}").json()["product"]["variants"][0]["stock"]

        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_73", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_WEBHOOK_SECRET": wh_sec, "RAZORPAY_MODE": "test"}):
            # Exceeding paid amount -> 400
            self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"amount": 999.0, "reason": "Too high"}, headers=self.admin_h).status_code, 400)

            # Partial refund in processing state
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_73_1", "status": "pending"}):
                r_part = self.client.post(f"/api/admin/orders/{oid}/refund", json={"amount": 50.0, "reason": "Partial"}, headers=self.admin_h)
                self.assertEqual(r_part.status_code, 200, r_part.text)
                self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "refund_processing")

            # Duplicate refund while processing -> 409
            self.assertEqual(self.client.post(f"/api/admin/orders/{oid}/refund", json={"amount": 50.0, "reason": "Dup"}, headers=self.admin_h).status_code, 409)

            # Webhook marks refund failed -> order becomes refund_failed
            rf_fail_body = json.dumps({"event": "refund.failed", "payload": {"refund": {"entity": {"id": "rfnd_73_1"}}}}).encode("utf-8")
            rf_fail_sig = hmac.new(wh_sec.encode(), rf_fail_body, hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post("/api/payments/razorpay/webhook", content=rf_fail_body, headers={"X-Razorpay-Signature": rf_fail_sig, "X-Razorpay-Event-Id": "evt_rf_fail_73"}).status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "refund_failed")

            # Retry full refund -> processed -> refunded
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_73_2", "status": "processed"}):
                r_full = self.client.post(f"/api/admin/orders/{oid}/refund", json={"reason": "Full retry"}, headers=self.admin_h)
                self.assertEqual(r_full.status_code, 200, r_full.text)
                self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust_h).json()["order"]["payment_status"], "refunded")

        # Refund alone must NOT auto-restore inventory
        self.assertEqual(self.client.get(f"/api/products/{self.pid}").json()["product"]["variants"][0]["stock"], stock_before)
        # Foreign key integrity on isolated DB
        self.assertEqual(database.fetch_all("PRAGMA foreign_key_check"), [])


if __name__ == "__main__":
    unittest.main()
