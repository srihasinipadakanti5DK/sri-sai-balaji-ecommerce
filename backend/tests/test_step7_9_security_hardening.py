import hashlib
import hmac
import http.client
import io
import json
import logging
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step7_9_{os.getpid()}.db")
os.environ["SHOPEASE_ENV"] = "test"
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

import database  # noqa: E402
import main  # noqa: E402

database.DB_PATH = Path(TEMP_DB)


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


PORT = _pick_free_port()


class _Resp:
    def __init__(self, status_code, headers, raw_body):
        self.status_code = status_code
        self.headers = {k.lower(): v for k, v in headers}
        self.raw_body = raw_body
        self.text = raw_body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.text)


class _StdlibClient:
    def __init__(self, host, port):
        self.host = host
        self.port = port

    def request(self, method, path, json_body=None, content=None, headers=None):
        hdrs = dict(headers or {})
        body = None
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif content is not None:
            body = content if isinstance(content, (bytes, bytearray)) else str(content).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")

        conn = http.client.HTTPConnection(self.host, self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read()
            return _Resp(resp.status, resp.getheaders(), raw)
        finally:
            conn.close()

    def get(self, path, headers=None):
        return self.request("GET", path, headers=headers)

    def post(self, path, json=None, content=None, headers=None):
        return self.request("POST", path, json_body=json, content=content, headers=headers)

    def options(self, path, headers=None):
        return self.request("OPTIONS", path, headers=headers)


class Step79SecurityHardeningTests(unittest.TestCase):
    server = None
    thread = None
    client = None

    @classmethod
    def setUpClass(cls):
        for suffix in ("", "-wal", "-shm"):
            p = TEMP_DB + suffix
            if os.path.exists(p):
                os.remove(p)
        database.DB_PATH = Path(TEMP_DB)
        database.init_db()
        main.reset_rate_limiter()

        config = uvicorn.Config(main.app, host="127.0.0.1", port=PORT, proxy_headers=False, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        cls.client = _StdlibClient("127.0.0.1", PORT)
        for _ in range(50):
            try:
                if cls.client.get("/api/health").status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)

        cls.cust_h, cls.cust_id = cls._make_user("sec_cust@test.local", "Password123!", make_admin=False)
        cls.cust2_h, cls.cust2_id = cls._make_user("sec_cust2@test.local", "Password123!", make_admin=False)
        cls.admin_h, cls.admin_id = cls._make_user("sec_admin@test.local", "Password123!", make_admin=True)

        p = cls.client.post("/api/admin/products", json={
            "name": "SecAudit Dal",
            "description": "Security test dal",
            "category": "Groceries",
            "price": 100.0,
            "mrp": 110.0,
            "unit": "kg",
            "sku": "SEC-DAL-1KG",
        }, headers=cls.admin_h)
        assert p.status_code == 201, p.text
        cls.pid = p.json()["product"]["id"]
        cls.vid = p.json()["product"]["variants"][0]["id"]
        st_res = cls.client.post("/api/admin/inventory/restock", json={
            "variant_id": cls.vid, "quantity": 50, "reason": "Security suite setup"
        }, headers=cls.admin_h)
        assert st_res.status_code == 200, st_res.text

        a_ok = cls.client.post("/api/addresses", json={
            "full_name": "Sec Customer",
            "phone": "9000011111",
            "line1": "Main Road",
            "city": "Medak",
            "state": "Telangana",
            "postal_code": "502110",
            "country": "India",
            "is_default": True,
        }, headers=cls.cust_h)
        assert a_ok.status_code == 201, a_ok.text
        cls.medak_addr_id = a_ok.json()["address"]["id"]

        a_bad = cls.client.post("/api/addresses", json={
            "full_name": "Sec Customer Out",
            "phone": "9000011111",
            "line1": "10 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "postal_code": "560001",
            "country": "India",
            "is_default": False,
        }, headers=cls.cust_h)
        assert a_bad.status_code == 201, a_bad.text
        cls.outside_addr_id = a_bad.json()["address"]["id"]

    @classmethod
    def tearDownClass(cls):
        main.reset_rate_limiter()
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)
        for suffix in ("", "-wal", "-shm"):
            p = TEMP_DB + suffix
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    @classmethod
    def _make_user(cls, email, password, make_admin=False):
        r = cls.client.post("/api/auth/register", json={
            "name": email.split("@")[0],
            "email": email,
            "password": password,
            "phone": "9000012345",
        })
        assert r.status_code == 201, r.text
        if make_admin:
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
            database.init_db()
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]

    def setUp(self):
        main.reset_rate_limiter()

    def _create_paid_rzp_order(self, qty=1):
        self.assertEqual(self.client.post(
            "/api/cart/items",
            json={"product_id": self.pid, "variant_id": self.vid, "quantity": qty},
            headers=self.cust_h,
        ).status_code, 201)
        co = self.client.post("/api/orders/checkout", json={
            "fulfillment_type": "store_pickup",
            "payment_method": "RAZORPAY",
        }, headers=self.cust_h)
        self.assertEqual(co.status_code, 201, co.text)
        order = co.json()["order"]
        oid = order["id"]
        rzp_oid = f"order_sec_{oid}"
        rzp_pid = f"pay_sec_{oid}"
        sec = "sec_test_key_secret_xyz"
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_sec", "RAZORPAY_KEY_SECRET": sec, "RAZORPAY_MODE": "test"}), \
             patch.object(main, "razorpay_request", return_value={"id": rzp_oid, "amount": int(round(order["total"] * 100)), "currency": "INR", "status": "created"}):
            cr = self.client.post(f"/api/payments/razorpay/create/{oid}", headers=self.cust_h)
            self.assertEqual(cr.status_code, 200, cr.text)
            sig = hmac.new(sec.encode(), f"{rzp_oid}|{rzp_pid}".encode(), hashlib.sha256).hexdigest()
            vr = self.client.post(f"/api/payments/razorpay/verify/{oid}", json={
                "razorpay_order_id": rzp_oid,
                "razorpay_payment_id": rzp_pid,
                "razorpay_signature": sig,
            }, headers=self.cust_h)
            self.assertEqual(vr.status_code, 200, vr.text)
        return oid

    def test_01_secret_key_validation_and_no_log_leakage(self):
        for bad_val in ("", "   ", "short_secret", "CHANGE_THIS_DEVELOPMENT_SECRET_BEFORE_DEPLOYMENT", "replace-with-a-random-staging-jwt-secret"):
            with self.assertRaises(RuntimeError) as ctx:
                main.resolve_secret_key(env_name="production", raw_secret=bad_val)
            if bad_val.strip():
                self.assertNotIn(bad_val.strip(), str(ctx.exception))

        valid_secret = "a_very_strong_random_production_secret_key_64_chars_long_123456"
        key, is_eph = main.resolve_secret_key(env_name="production", raw_secret=valid_secret)
        self.assertEqual(key, valid_secret)
        self.assertFalse(is_eph)

        buf = io.StringIO()
        handler = logging.StreamHandler(buf)
        main.logger.addHandler(handler)
        try:
            dev_k1, dev_e1 = main.resolve_secret_key(env_name="development", raw_secret="")
            stg_k1, stg_e1 = main.resolve_secret_key(env_name="staging", raw_secret="")
            stg_k2, stg_e2 = main.resolve_secret_key(env_name="staging", raw_secret="")
        finally:
            main.logger.removeHandler(handler)

        self.assertTrue(dev_e1 and len(dev_k1) >= 32)
        self.assertTrue(stg_e1 and stg_e2 and len(stg_k1) >= 32)
        self.assertNotEqual(stg_k1, stg_k2)
        logs = buf.getvalue()
        self.assertNotIn(dev_k1, logs)
        self.assertNotIn(stg_k1, logs)
        self.assertNotIn(stg_k2, logs)

        exp_k, exp_e = main.resolve_secret_key(env_name="staging", raw_secret=valid_secret)
        self.assertEqual(exp_k, valid_secret)
        self.assertFalse(exp_e)

        tok = main.create_access_token({"id": 99, "role": "customer"})
        self.assertIsNotNone(main.decode_access_token(tok))
        with patch.object(main, "SECRET_KEY", "different_secret_after_restart_0000000000000000000"):
            self.assertIsNone(main.decode_access_token(tok))

    def test_02_cors_and_trusted_host_validation(self):
        for bad_cors in ("", "*", "http://shop.example.invalid", "http://localhost:5174", "https://127.0.0.1:5174", "not-a-url"):
            with self.assertRaises(RuntimeError):
                main.resolve_cors_origins(env_name="production", raw_origins=bad_cors)

        prod_origins = main.resolve_cors_origins(env_name="production", raw_origins="https://shop.example.invalid,https://admin.example.invalid/")
        self.assertEqual(prod_origins, ["https://shop.example.invalid", "https://admin.example.invalid"])

        with self.assertRaises(RuntimeError):
            main.resolve_cors_origins(env_name="staging", raw_origins="*")
        stg_origins = main.resolve_cors_origins(env_name="staging", raw_origins="http://localhost:5174")
        self.assertEqual(stg_origins, ["http://localhost:5174"])

        for bad_hosts in (None, "", "*", "*.example.invalid", "localhost", "127.0.0.1", "testserver"):
            with self.assertRaises(RuntimeError):
                main.resolve_allowed_hosts(env_name="production", raw_hosts=bad_hosts)
        self.assertEqual(
            main.resolve_allowed_hosts(env_name="production", raw_hosts="api.example.invalid"),
            ["api.example.invalid"],
        )

        stg_hosts = main.resolve_allowed_hosts(env_name="staging", raw_hosts=None)
        self.assertIn("127.0.0.1", stg_hosts)
        self.assertIn("localhost", stg_hosts)
        self.assertIn("testserver", stg_hosts)

        ok_resp = self.client.get("/api/health", headers={"Host": "localhost"})
        self.assertEqual(ok_resp.status_code, 200)
        bad_host_resp = self.client.get("/api/health", headers={"Host": "evil.attacker.invalid"})
        self.assertEqual(bad_host_resp.status_code, 400)

        allowed_origin = main._CORS_ORIGINS[0]
        pre_ok = self.client.options(
            "/api/auth/login",
            headers={"Host": "127.0.0.1", "Origin": allowed_origin, "Access-Control-Request-Method": "POST"},
        )
        self.assertEqual(pre_ok.status_code, 200)
        self.assertEqual(pre_ok.headers.get("access-control-allow-origin"), allowed_origin)
        self.assertEqual(pre_ok.headers.get("access-control-allow-credentials"), "true")

        pre_bad = self.client.options(
            "/api/auth/login",
            headers={"Host": "127.0.0.1", "Origin": "https://evil.origin.invalid", "Access-Control-Request-Method": "POST"},
        )
        self.assertIsNone(pre_bad.headers.get("access-control-allow-origin"))

    def test_03_auth_and_payment_rate_limiting_and_webhook_unthrottled(self):
        with patch.dict(main.RATE_LIMIT_CONFIG, {"auth_login": (3, 60)}):
            for i in range(3):
                r = self.client.post(
                    "/api/auth/login",
                    json={"email": "sec_cust@test.local", "password": "WrongPassword!"},
                    headers={"X-Forwarded-For": f"10.0.0.{i+1}"},
                )
                self.assertEqual(r.status_code, 401)
            blocked = self.client.post(
                "/api/auth/login",
                json={"email": "sec_cust@test.local", "password": "Password123!"},
                headers={"X-Forwarded-For": "10.0.0.99"},
            )
            self.assertEqual(blocked.status_code, 429)
            self.assertTrue(int(blocked.headers.get("retry-after", "0")) >= 1)

        main.reset_rate_limiter()
        ok_login = self.client.post("/api/auth/login", json={"email": "sec_cust@test.local", "password": "Password123!"})
        self.assertEqual(ok_login.status_code, 200)

        with patch.dict(main.RATE_LIMIT_CONFIG, {"auth_register": (2, 60), "auth_password_change": (2, 60)}):
            self.assertEqual(self.client.post("/api/auth/register", json={"name": "Bad", "email": "bad", "password": "Password123!"}).status_code, 422)
            self.assertEqual(self.client.post("/api/auth/register", json={"name": "Bad2", "email": "bad2", "password": "Password123!"}).status_code, 422)
            reg_429 = self.client.post("/api/auth/register", json={"name": "Ok User", "email": "ok_rl@test.local", "password": "Password123!"})
            self.assertEqual(reg_429.status_code, 429)
            self.assertIn("retry-after", reg_429.headers)

            self.assertEqual(self.client.post("/api/users/me/change-password", json={"current_password": "wrong", "new_password": "Password456!"}, headers=self.cust_h).status_code, 400)
            self.assertEqual(self.client.post("/api/users/me/change-password", json={"current_password": "wrong", "new_password": "Password456!"}, headers=self.cust_h).status_code, 400)
            pw_429 = self.client.post("/api/users/me/change-password", json={"current_password": "Password123!", "new_password": "Password456!"}, headers=self.cust_h)
            self.assertEqual(pw_429.status_code, 429)

        main.reset_rate_limiter()
        with patch.dict(main.RATE_LIMIT_CONFIG, {"payment_create": (2, 60), "payment_verify": (2, 60), "payment_fail": (2, 60)}):
            for _ in range(2):
                self.assertEqual(self.client.post("/api/payments/razorpay/create/999999", headers=self.cust_h).status_code, 404)
            self.assertEqual(self.client.post("/api/payments/razorpay/create/999999", headers=self.cust_h).status_code, 429)

            for _ in range(2):
                self.assertEqual(self.client.post("/api/payments/razorpay/verify/999999", json={"razorpay_order_id": "x", "razorpay_payment_id": "y", "razorpay_signature": "z"}, headers=self.cust_h).status_code, 404)
            self.assertEqual(self.client.post("/api/payments/razorpay/verify/999999", json={"razorpay_order_id": "x", "razorpay_payment_id": "y", "razorpay_signature": "z"}, headers=self.cust_h).status_code, 429)

            for _ in range(2):
                self.assertEqual(self.client.post("/api/payments/razorpay/fail/999999", json={"reason": "x"}, headers=self.cust_h).status_code, 404)
            self.assertEqual(self.client.post("/api/payments/razorpay/fail/999999", json={"reason": "x"}, headers=self.cust_h).status_code, 429)

        wh_sec = "whsec_unthrottled_test"
        with patch.dict(os.environ, {"RAZORPAY_WEBHOOK_SECRET": wh_sec}):
            for idx in range(25):
                payload = json.dumps({"event": "payment.failed", "payload": {"payment": {"entity": {"order_id": f"missing_{idx}"}}}}).encode("utf-8")
                sig = hmac.new(wh_sec.encode(), payload, hashlib.sha256).hexdigest()
                wr = self.client.post("/api/payments/razorpay/webhook", content=payload, headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": f"evt_burst_{idx}"})
                self.assertEqual(wr.status_code, 200)
            bad_sig = self.client.post("/api/payments/razorpay/webhook", content=b"{}", headers={"X-Razorpay-Signature": "invalid"})
            self.assertEqual(bad_sig.status_code, 400)

    def test_04_refund_out_of_order_webhooks_and_multiple_refunds(self):
        wh_sec = "whsec_refund_ooo_79"
        oid_a = self._create_paid_rzp_order(qty=1)
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_sec", "RAZORPAY_KEY_SECRET": "sec_test_key_secret_xyz", "RAZORPAY_WEBHOOK_SECRET": wh_sec, "RAZORPAY_MODE": "test"}):
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_ooo_a1", "status": "pending"}):
                r_init = self.client.post(f"/api/admin/orders/{oid_a}/refund", json={"reason": "Out of order test A"}, headers=self.admin_h)
                self.assertEqual(r_init.status_code, 200, r_init.text)
                self.assertEqual(self.client.get(f"/api/orders/{oid_a}", headers=self.cust_h).json()["order"]["payment_status"], "refund_processing")

            proc_body = json.dumps({"event": "refund.processed", "payload": {"refund": {"entity": {"id": "rfnd_ooo_a1"}}}}).encode("utf-8")
            proc_sig = hmac.new(wh_sec.encode(), proc_body, hashlib.sha256).hexdigest()
            w_proc = self.client.post("/api/payments/razorpay/webhook", content=proc_body, headers={"X-Razorpay-Signature": proc_sig, "X-Razorpay-Event-Id": "evt_ooo_proc_a1"})
            self.assertEqual(w_proc.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid_a}", headers=self.cust_h).json()["order"]["payment_status"], "refunded")

            w_proc_dup = self.client.post("/api/payments/razorpay/webhook", content=proc_body, headers={"X-Razorpay-Signature": proc_sig, "X-Razorpay-Event-Id": "evt_ooo_proc_a1"})
            self.assertEqual(w_proc_dup.status_code, 200)
            self.assertTrue(w_proc_dup.json()["already_processed"])

            fail_body = json.dumps({"event": "refund.failed", "payload": {"refund": {"entity": {"id": "rfnd_ooo_a1"}}}}).encode("utf-8")
            fail_sig = hmac.new(wh_sec.encode(), fail_body, hashlib.sha256).hexdigest()
            w_fail_late = self.client.post("/api/payments/razorpay/webhook", content=fail_body, headers={"X-Razorpay-Signature": fail_sig, "X-Razorpay-Event-Id": "evt_ooo_fail_a1"})
            self.assertEqual(w_fail_late.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid_a}", headers=self.cust_h).json()["order"]["payment_status"], "refunded")
            refs_a = self.client.get(f"/api/orders/{oid_a}/refunds", headers=self.cust_h).json()["refunds"]
            self.assertEqual(refs_a[0]["status"], "succeeded")

        oid_b = self._create_paid_rzp_order(qty=2)
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_test_sec", "RAZORPAY_KEY_SECRET": "sec_test_key_secret_xyz", "RAZORPAY_WEBHOOK_SECRET": wh_sec, "RAZORPAY_MODE": "test"}):
            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_ooo_b1", "status": "pending"}):
                self.assertEqual(self.client.post(f"/api/admin/orders/{oid_b}/refund", json={"amount": 50.0, "reason": "Partial 1"}, headers=self.admin_h).status_code, 200)

            b1_fail = json.dumps({"event": "refund.failed", "payload": {"refund": {"entity": {"id": "rfnd_ooo_b1"}}}}).encode("utf-8")
            b1_fail_sig = hmac.new(wh_sec.encode(), b1_fail, hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post("/api/payments/razorpay/webhook", content=b1_fail, headers={"X-Razorpay-Signature": b1_fail_sig, "X-Razorpay-Event-Id": "evt_b1_fail"}).status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid_b}", headers=self.cust_h).json()["order"]["payment_status"], "refund_failed")

            dup_b1 = self.client.post("/api/payments/razorpay/webhook", content=b1_fail, headers={"X-Razorpay-Signature": b1_fail_sig, "X-Razorpay-Event-Id": "evt_b1_fail"})
            self.assertTrue(dup_b1.json()["already_processed"])

            with patch.object(main, "razorpay_request", return_value={"id": "rfnd_ooo_b2", "status": "pending"}):
                self.assertEqual(self.client.post(f"/api/admin/orders/{oid_b}/refund", json={"reason": "Full retry"}, headers=self.admin_h).status_code, 200)

            b2_proc = json.dumps({"event": "refund.processed", "payload": {"refund": {"entity": {"id": "rfnd_ooo_b2"}}}}).encode("utf-8")
            b2_proc_sig = hmac.new(wh_sec.encode(), b2_proc, hashlib.sha256).hexdigest()
            self.assertEqual(self.client.post("/api/payments/razorpay/webhook", content=b2_proc, headers={"X-Razorpay-Signature": b2_proc_sig, "X-Razorpay-Event-Id": "evt_b2_proc"}).status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid_b}", headers=self.cust_h).json()["order"]["payment_status"], "refunded")

            b1_fail_late = self.client.post("/api/payments/razorpay/webhook", content=b1_fail, headers={"X-Razorpay-Signature": b1_fail_sig, "X-Razorpay-Event-Id": "evt_b1_fail_late"})
            self.assertEqual(b1_fail_late.status_code, 200)
            self.assertEqual(self.client.get(f"/api/orders/{oid_b}", headers=self.cust_h).json()["order"]["payment_status"], "refunded")
            refs_b = self.client.get(f"/api/orders/{oid_b}/refunds", headers=self.cust_h).json()["refunds"]
            by_id = {r["provider_refund_id"]: r["status"] for r in refs_b}
            self.assertEqual(by_id["rfnd_ooo_b1"], "failed")
            self.assertEqual(by_id["rfnd_ooo_b2"], "succeeded")

    def test_05_auth_ownership_and_serviceability_preserved(self):
        self.assertEqual(self.client.get("/api/admin/dashboard", headers=self.cust_h).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/dashboard", headers=self.admin_h).status_code, 200)

        self.assertEqual(self.client.post("/api/cart/items", json={"product_id": self.pid, "variant_id": self.vid, "quantity": 1}, headers=self.cust_h).status_code, 201)
        bad_co = self.client.post("/api/orders/checkout", json={"fulfillment_type": "home_delivery", "address_id": self.outside_addr_id, "payment_method": "COD"}, headers=self.cust_h)
        self.assertEqual(bad_co.status_code, 409)

        ok_co = self.client.post("/api/orders/checkout", json={"fulfillment_type": "home_delivery", "address_id": self.medak_addr_id, "payment_method": "COD"}, headers=self.cust_h)
        self.assertEqual(ok_co.status_code, 201, ok_co.text)
        oid = ok_co.json()["order"]["id"]

        self.assertEqual(self.client.get(f"/api/orders/{oid}", headers=self.cust2_h).status_code, 404)


if __name__ == "__main__":
    unittest.main()
