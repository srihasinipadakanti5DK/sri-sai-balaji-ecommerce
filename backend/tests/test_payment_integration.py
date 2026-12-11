import hashlib
import hmac
import json
import os
import sqlite3
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402


BASE = "http://127.0.0.1:8007"
TEST_KEY_ID = "rzp_test_mockkey123"
TEST_KEY_SECRET = "mock_razorpay_secret_xyz"
TEST_WEBHOOK_SECRET = "mock_webhook_secret_abc"


def api(method, path, token=None, body=None, headers=None):
    req_headers = dict(headers or {})
    data = None
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    if token:
        req_headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = raw
        return exc.code, parsed


class MockGatewayState:
    counter = 0
    refund_status = "processed"

    @classmethod
    def mock_razorpay_request(cls, path: str, method="POST", payload=None):
        cls.counter += 1
        if path == "orders":
            return {
                "id": f"order_mock_{cls.counter}",
                "amount": payload["amount"],
                "currency": payload.get("currency", "INR"),
                "receipt": payload.get("receipt"),
                "status": "created",
            }
        if path.endswith("/refund"):
            return {
                "id": f"rfnd_mock_{cls.counter}",
                "amount": payload["amount"],
                "status": cls.refund_status,
            }
        raise RuntimeError(f"Unexpected mock gateway path: {path}")


class PaymentIntegrationTests(unittest.TestCase):
    server = None
    thread = None

    @classmethod
    def setUpClass(cls):
        cls.db_path = os.getenv("SHOPEASE_DB_PATH")
        assert cls.db_path and "shopease.db" not in cls.db_path.lower(), (
            f"Refusing to run against non-isolated DB: {cls.db_path}"
        )
        os.environ["RAZORPAY_KEY_ID"] = TEST_KEY_ID
        os.environ["RAZORPAY_KEY_SECRET"] = TEST_KEY_SECRET
        os.environ["RAZORPAY_WEBHOOK_SECRET"] = TEST_WEBHOOK_SECRET
        os.environ["RAZORPAY_MODE"] = "test"

        main.razorpay_request = MockGatewayState.mock_razorpay_request

        config = uvicorn.Config(main.app, host="127.0.0.1", port=8007, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(40):
            try:
                st, _ = api("GET", "/api/health")
                if st == 200:
                    break
            except Exception:
                time.sleep(0.1)

        # Register Alice, Bob, and Admin
        for name, email in [
            ("Alice Customer", "alice@paytest.local"),
            ("Bob Customer", "bob@paytest.local"),
            ("Admin User", "admin@paytest.local"),
        ]:
            st, _ = api("POST", "/api/auth/register", body={
                "name": name, "email": email, "password": "Password123!", "phone": "9000000000"
            })
            assert st == 201

        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE users SET role='admin' WHERE email='admin@paytest.local'")
        conn.commit()
        conn.close()

        cls.token_a = api("POST", "/api/auth/login", body={"email": "alice@paytest.local", "password": "Password123!"})[1]["access_token"]
        cls.token_b = api("POST", "/api/auth/login", body={"email": "bob@paytest.local", "password": "Password123!"})[1]["access_token"]
        cls.token_admin = api("POST", "/api/auth/login", body={"email": "admin@paytest.local", "password": "Password123!"})[1]["access_token"]

        st, addr = api("POST", "/api/addresses", token=cls.token_a, body={
            "full_name": "Alice Customer",
            "phone": "9000000001",
            "line1": "Medak Main Road",
            "city": "Medak",
            "state": "Telangana",
            "postal_code": "502110",
            "country": "India",
            "is_default": True,
        })
        assert st == 201
        cls.addr_a = addr["address"]["id"]

        st, prods = api("GET", "/api/products")
        assert st == 200 and len(prods["products"]) >= 1
        cls.prod1 = prods["products"][0]

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)

    def _create_order(self, payment_method="COD", fulfillment_type="home_delivery"):
        api("DELETE", "/api/cart", token=self.token_a)
        st, _ = api("POST", "/api/cart/items", token=self.token_a, body={"product_id": self.prod1["id"], "quantity": 1})
        self.assertEqual(st, 201)
        payload = {"payment_method": payment_method, "fulfillment_type": fulfillment_type}
        if fulfillment_type == "home_delivery":
            payload["address_id"] = self.addr_a
        st, co = api("POST", "/api/orders/checkout", token=self.token_a, body=payload)
        self.assertEqual(st, 201, co)
        return co["order"]

    def _sign(self, rp_order_id, rp_payment_id):
        msg = f"{rp_order_id}|{rp_payment_id}".encode()
        return hmac.new(TEST_KEY_SECRET.encode(), msg, hashlib.sha256).hexdigest()

    def test_01_cod_home_delivery_and_store_pickup(self):
        # COD Home delivery
        order = self._create_order("COD", "home_delivery")
        oid = order["id"]
        self.assertEqual(order["payment_status"], "pending")
        self.assertEqual(order["fulfillment_type"], "home_delivery")
        self.assertEqual(len(order["payments"]), 1)
        self.assertEqual(order["payments"][0]["provider"], "cod")
        self.assertEqual(order["payments"][0]["status"], "pending")

        # Cannot call Razorpay create on COD order -> 400
        st, _ = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        self.assertEqual(st, 400)

        # Customer cannot mark COD collected -> 403
        st, _ = api("PUT", f"/api/admin/payments/cod/{oid}", token=self.token_a, body={"status": "collected"})
        self.assertEqual(st, 403)

        # Admin marks COD collected -> 200
        st, res = api("PUT", f"/api/admin/payments/cod/{oid}", token=self.token_admin, body={"status": "collected"})
        self.assertEqual(st, 200, res)
        self.assertEqual(res["order"]["payment_status"], "paid")
        self.assertEqual(res["order"]["payments"][0]["status"], "collected")

        # Store pickup COD -> delivery_charge 0.0, failed COD state
        pickup = self._create_order("COD", "store_pickup")
        self.assertEqual(pickup["delivery_charge"], 0.0)
        self.assertEqual(pickup["fulfillment_type"], "store_pickup")
        st, fail_cod = api("PUT", f"/api/admin/payments/cod/{pickup['id']}", token=self.token_admin, body={
            "status": "failed", "note": "Customer did not pick up"
        })
        self.assertEqual(st, 200)
        self.assertEqual(fail_cod["order"]["payment_status"], "failed")
        self.assertEqual(fail_cod["order"]["payments"][0]["status"], "failed")

    def test_02_razorpay_create_verify_and_guards(self):
        order = self._create_order("RAZORPAY")
        oid = order["id"]
        expected_paise = int(round(order["total"] * 100))

        # Unauthorized -> 401; other customer -> 404
        st, _ = api("POST", f"/api/payments/razorpay/create/{oid}")
        self.assertEqual(st, 401)
        st, _ = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_b)
        self.assertEqual(st, 404)

        # Create Razorpay order -> 200
        st, cr1 = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        self.assertEqual(st, 200, cr1)
        self.assertEqual(cr1["amount"], expected_paise)
        self.assertEqual(cr1["currency"], "INR")
        self.assertEqual(cr1["key_id"], TEST_KEY_ID)
        rp_oid = cr1["razorpay_order_id"]

        # Repeat create reuses existing created attempt
        st, cr2 = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertEqual(cr2["razorpay_order_id"], rp_oid)
        self.assertTrue(cr2.get("reused"))

        # Wrong gateway order ID -> 404
        st, _ = api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": "order_wrong_999",
            "razorpay_payment_id": "pay_mock_1",
            "razorpay_signature": self._sign("order_wrong_999", "pay_mock_1"),
        })
        self.assertEqual(st, 404)

        # Wrong amount -> 400
        st, _ = api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp_oid,
            "razorpay_payment_id": "pay_mock_1",
            "razorpay_signature": self._sign(rp_oid, "pay_mock_1"),
            "amount": expected_paise + 100,
        })
        self.assertEqual(st, 400)

        # Invalid signature -> 400, order stays unpaid
        st, _ = api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp_oid,
            "razorpay_payment_id": "pay_mock_1",
            "razorpay_signature": "bad_signature",
        })
        self.assertEqual(st, 400)
        st, check_unpaid = api("GET", f"/api/orders/{oid}", token=self.token_a)
        self.assertNotEqual(check_unpaid["order"]["payment_status"], "paid")

        # Valid verification -> 200
        st, ver = api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp_oid,
            "razorpay_payment_id": "pay_mock_1",
            "razorpay_signature": self._sign(rp_oid, "pay_mock_1"),
            "amount": expected_paise,
        })
        self.assertEqual(st, 200, ver)
        self.assertEqual(ver["order"]["payment_status"], "paid")

        # Duplicate verification -> 409
        st, _ = api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp_oid,
            "razorpay_payment_id": "pay_mock_1",
            "razorpay_signature": self._sign(rp_oid, "pay_mock_1"),
        })
        self.assertEqual(st, 409)

    def test_03_failure_retry_and_cancelled_order_guard(self):
        # Failed payment -> retry -> succeed
        order = self._create_order("RAZORPAY")
        oid = order["id"]
        st, cr1 = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        self.assertEqual(st, 200)
        rp_oid1 = cr1["razorpay_order_id"]

        st, fail_res = api("POST", f"/api/payments/razorpay/fail/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp_oid1,
            "reason": "User closed checkout modal",
        })
        self.assertEqual(st, 200, fail_res)
        self.assertEqual(fail_res["order"]["payment_status"], "failed")

        # Retry creates a new gateway order
        st, cr2 = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertNotEqual(cr2["razorpay_order_id"], rp_oid1)

        # Cancelled order cannot create/verify/fail payment
        cancelled = self._create_order("RAZORPAY")
        c_oid = cancelled["id"]
        st, cr_c = api("POST", f"/api/payments/razorpay/create/{c_oid}", token=self.token_a)
        self.assertEqual(st, 200)
        c_rp_oid = cr_c["razorpay_order_id"]

        st, _ = api("POST", f"/api/orders/{c_oid}/cancel", token=self.token_a, body={"reason": "No longer needed"})
        self.assertEqual(st, 200)

        st, _ = api("POST", f"/api/payments/razorpay/create/{c_oid}", token=self.token_a)
        self.assertEqual(st, 409)
        st, _ = api("POST", f"/api/payments/razorpay/verify/{c_oid}", token=self.token_a, body={
            "razorpay_order_id": c_rp_oid,
            "razorpay_payment_id": "pay_late",
            "razorpay_signature": self._sign(c_rp_oid, "pay_late"),
        })
        self.assertEqual(st, 409)
        st, _ = api("POST", f"/api/payments/razorpay/fail/{c_oid}", token=self.token_a, body={"razorpay_order_id": c_rp_oid})
        self.assertEqual(st, 409)

    def test_04_payment_history_and_refunds_and_webhooks(self):
        # Create paid Razorpay order
        order = self._create_order("RAZORPAY")
        oid = order["id"]
        st, cr = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        rp_oid = cr["razorpay_order_id"]
        st, _ = api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp_oid,
            "razorpay_payment_id": "pay_ref_1",
            "razorpay_signature": self._sign(rp_oid, "pay_ref_1"),
        })
        self.assertEqual(st, 200)

        # Payment history ownership
        st, hist_a = api("GET", "/api/payments", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertTrue(any(p["order_id"] == oid for p in hist_a["payments"]))

        st, hist_b = api("GET", "/api/payments", token=self.token_b)
        self.assertEqual(st, 200)
        self.assertFalse(any(p["order_id"] == oid for p in hist_b["payments"]))

        st, _ = api("GET", f"/api/orders/{oid}/payments", token=self.token_b)
        self.assertEqual(st, 404)
        st, op_a = api("GET", f"/api/orders/{oid}/payments", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertEqual(len(op_a["payments"]), 1)

        st, _ = api("GET", "/api/admin/payments", token=self.token_a)
        self.assertEqual(st, 403)
        st, adm_p = api("GET", "/api/admin/payments", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(adm_p["payments"]), 1)

        # Cancel paid order -> refund_pending
        st, _ = api("POST", f"/api/orders/{oid}/cancel", token=self.token_a, body={"reason": "Refund test"})
        self.assertEqual(st, 200)

        # Refund pending at gateway -> processing (not falsely marked refunded)
        MockGatewayState.refund_status = "pending"
        st, ref1 = api("POST", f"/api/admin/orders/{oid}/refund", token=self.token_admin, body={"reason": "Customer cancelled"})
        self.assertEqual(st, 200, ref1)
        self.assertEqual(ref1["refund"]["status"], "processing")
        self.assertEqual(ref1["order"]["payment_status"], "refund_processing")
        rfnd_id = ref1["refund"]["provider_refund_id"]

        # Duplicate refund while processing -> 409
        st, _ = api("POST", f"/api/admin/orders/{oid}/refund", token=self.token_admin, body={"reason": "Duplicate"})
        self.assertEqual(st, 409)

        # Webhook: invalid signature -> 400
        wh_body = json.dumps({
            "event": "refund.processed",
            "payload": {"refund": {"entity": {"id": rfnd_id}}},
        }).encode("utf-8")
        st, _ = api("POST", "/api/payments/razorpay/webhook", body=wh_body, headers={
            "X-Razorpay-Signature": "invalid",
            "X-Razorpay-Event-Id": "evt_test_1",
        })
        self.assertEqual(st, 400)

        # Webhook: valid signature -> updates refund to succeeded & order to refunded
        wh_sig = hmac.new(TEST_WEBHOOK_SECRET.encode(), wh_body, hashlib.sha256).hexdigest()
        st, wh1 = api("POST", "/api/payments/razorpay/webhook", body=wh_body, headers={
            "X-Razorpay-Signature": wh_sig,
            "X-Razorpay-Event-Id": "evt_test_1",
        })
        self.assertEqual(st, 200, wh1)
        self.assertFalse(wh1["already_processed"])

        st, det_after = api("GET", f"/api/orders/{oid}", token=self.token_a)
        self.assertEqual(det_after["order"]["payment_status"], "refunded")
        self.assertEqual(det_after["order"]["refunds"][0]["status"], "succeeded")

        # Duplicate webhook delivery -> idempotent 200, already_processed=True
        st, wh2 = api("POST", "/api/payments/razorpay/webhook", body=wh_body, headers={
            "X-Razorpay-Signature": wh_sig,
            "X-Razorpay-Event-Id": "evt_test_1",
        })
        self.assertEqual(st, 200)
        self.assertTrue(wh2["already_processed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
