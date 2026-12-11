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
from unittest.mock import patch

import uvicorn

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step612_{os.getpid()}.db")
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB
os.environ["RAZORPAY_KEY_ID"] = "rzp_test_step612_key"
os.environ["RAZORPAY_KEY_SECRET"] = "rzp_test_step612_secret"
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "rzp_test_step612_webhook"

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import database  # noqa: E402
import main  # noqa: E402
import notifications  # noqa: E402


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
        if json_body is not None:
            raw = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif content is not None:
            raw = content if isinstance(content, bytes) else str(content).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        else:
            raw = None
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

    def patch(self, path, json=None, headers=None):
        return self._req("PATCH", path, json_body=json, headers=headers)


class Step612NotificationTests(unittest.TestCase):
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

        base_url = f"http://127.0.0.1:{port}"
        cls.client = _HttpClient(base_url)
        for _ in range(50):
            try:
                if cls.client.get("/api/health").status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)

        cls.admin_headers = cls._register_and_login("Store Admin", "admin612@example.com", "AdminPass123!", role="admin")
        cls.cust_a_headers, cls.cust_a_id = cls._register_and_login_with_id("Customer A", "custa612@example.com", "CustPass123!", phone="9876543210")
        cls.cust_b_headers, cls.cust_b_id = cls._register_and_login_with_id("Customer B", "custb612@example.com", "CustPass123!", phone="9876543211")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Sona Masoori Rice",
            "description": "Premium aged rice",
            "category": "Groceries",
            "brand": "Sri Sai Balaji",
            "price": 320.0,
            "is_active": True,
        }, headers=cls.admin_headers)
        assert p_res.status_code == 201, p_res.text
        cls.product_id = p_res.json()["product"]["id"]

        v_res = cls.client.post(f"/api/admin/products/{cls.product_id}/variants", json={
            "variant_name": "5 kg",
            "sku": "RICE-5KG-612",
            "unit": "kg",
            "mrp": 350.0,
            "price": 320.0,
            "is_default": True,
            "is_active": True,
        }, headers=cls.admin_headers)
        assert v_res.status_code == 201, v_res.text
        cls.variant_id = v_res.json()["variant"]["id"]

        r_res = cls.client.post("/api/admin/inventory/restock", json={
            "variant_id": cls.variant_id,
            "quantity": 100,
            "reason": "Initial test stock",
        }, headers=cls.admin_headers)
        assert r_res.status_code in (200, 201), r_res.text

        addr_res = cls.client.post("/api/addresses", json={
            "full_name": "Customer A",
            "phone": "9876543210",
            "line1": "Main Road, Medak",
            "city": "Medak",
            "state": "Telangana",
            "postal_code": "502110",
            "is_default": True,
        }, headers=cls.cust_a_headers)
        assert addr_res.status_code in (200, 201), addr_res.text
        cls.cust_a_addr_id = addr_res.json()["address"]["id"]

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
        headers, _ = cls._register_and_login_with_id(name, email, password, role=role, phone=phone)
        return headers

    @classmethod
    def _register_and_login_with_id(cls, name, email, password, role="customer", phone="9000000000"):
        cls.client.post("/api/auth/register", json={
            "name": name, "email": email, "password": password, "phone": phone
        })
        if role == "admin":
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
        login_res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        assert login_res.status_code == 200, login_res.text
        token = login_res.json()["access_token"]
        uid = login_res.json()["user"]["id"]
        return {"Authorization": f"Bearer {token}"}, uid

    def _place_order(self, headers, fulfillment_type="home_delivery", payment_method="COD", address_id=None):
        res = self.client.post("/api/cart/items", json={
            "product_id": self.product_id,
            "variant_id": self.variant_id,
            "quantity": 1,
        }, headers=headers)
        self.assertIn(res.status_code, (200, 201), res.text)
        payload = {"fulfillment_type": fulfillment_type, "payment_method": payment_method}
        if fulfillment_type == "home_delivery":
            payload["address_id"] = address_id or self.cust_a_addr_id
        chk = self.client.post("/api/orders/checkout", json=payload, headers=headers)
        self.assertEqual(chk.status_code, 201, chk.text)
        return chk.json()["order"]["id"], chk.json()["order"]["order_number"]

    def _get_notifications(self, headers):
        res = self.client.get("/api/notifications?limit=100", headers=headers)
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_01_order_lifecycle_delivery_and_pickup_and_timing_notes(self):
        order_id, _ = self._place_order(self.cust_a_headers, "home_delivery", "COD")
        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        placed = [n for n in notifs if n["related_entity_id"] == order_id and n["notification_type"] == "order_placed"]
        self.assertEqual(len(placed), 1)

        adm_notifs = self._get_notifications(self.admin_headers)["notifications"]
        self.assertTrue(any(n["notification_type"] == "admin_new_order" and n["related_entity_id"] == order_id for n in adm_notifs))

        note_text = "Store confirmed delivery between 5 PM and 6 PM today."
        t1 = self.client.put(f"/api/admin/orders/{order_id}/tracking", json={
            "status": "placed", "note": note_text
        }, headers=self.admin_headers)
        self.assertEqual(t1.status_code, 200)
        t1_dup = self.client.put(f"/api/admin/orders/{order_id}/tracking", json={
            "status": "placed", "note": note_text
        }, headers=self.admin_headers)
        self.assertEqual(t1_dup.status_code, 200)

        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        timing_notifs = [n for n in notifs if n["related_entity_id"] == order_id and n["notification_type"] == "delivery_timing_updated"]
        self.assertEqual(len(timing_notifs), 1)
        self.assertIn(note_text, timing_notifs[0]["message"])

        for st in ("confirmed", "processing", "packed", "shipped", "out_for_delivery", "delivered"):
            upd = self.client.put(f"/api/admin/orders/{order_id}/tracking", json={"status": st}, headers=self.admin_headers)
            self.assertEqual(upd.status_code, 200, upd.text)

        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        types = [n["notification_type"] for n in notifs if n["related_entity_id"] == order_id]
        for expected in ("order_confirmed", "order_processing", "order_packed", "order_shipped", "out_for_delivery", "order_delivered"):
            self.assertIn(expected, types)

        pickup_id, _ = self._place_order(self.cust_a_headers, "store_pickup", "COD")
        for st in ("confirmed", "processing", "packed", "delivered"):
            upd = self.client.put(f"/api/admin/orders/{pickup_id}/tracking", json={"status": st}, headers=self.admin_headers)
            self.assertEqual(upd.status_code, 200, upd.text)

        p_notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        p_types = [n["notification_type"] for n in p_notifs if n["related_entity_id"] == pickup_id]
        self.assertIn("ready_for_pickup", p_types)
        self.assertIn("order_picked_up", p_types)
        self.assertNotIn("order_shipped", p_types)
        self.assertNotIn("out_for_delivery", p_types)
        self.assertNotIn("order_delivered", p_types)
        self.assertGreaterEqual(len(p_types), 5)

    def test_02_payment_and_refund_notifications_and_webhook_idempotency(self):
        order_id, _ = self._place_order(self.cust_a_headers, "home_delivery", "RAZORPAY")
        with patch.object(main, "razorpay_request", return_value={"id": "order_rzp_612_1", "amount": 36900, "currency": "INR"}):
            cr = self.client.post(f"/api/payments/razorpay/create/{order_id}", headers=self.cust_a_headers)
            self.assertEqual(cr.status_code, 200, cr.text)

        rp_order_id = "order_rzp_612_1"
        rp_pay_id = "pay_rzp_612_1"
        sig = hmac.new(b"rzp_test_step612_secret", f"{rp_order_id}|{rp_pay_id}".encode(), hashlib.sha256).hexdigest()
        ver = self.client.post(f"/api/payments/razorpay/verify/{order_id}", json={
            "razorpay_order_id": rp_order_id,
            "razorpay_payment_id": rp_pay_id,
            "razorpay_signature": sig,
        }, headers=self.cust_a_headers)
        self.assertEqual(ver.status_code, 200, ver.text)

        wh_body = json.dumps({
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": rp_pay_id, "order_id": rp_order_id}}},
        }).encode()
        wh_sig = hmac.new(b"rzp_test_step612_webhook", wh_body, hashlib.sha256).hexdigest()
        wh1 = self.client.post("/api/payments/razorpay/webhook", content=wh_body, headers={
            "x-razorpay-signature": wh_sig, "x-razorpay-event-id": "evt_612_1"
        })
        self.assertEqual(wh1.status_code, 200)

        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        pay_succ = [n for n in notifs if n["related_entity_id"] == order_id and n["notification_type"] == "payment_success"]
        self.assertEqual(len(pay_succ), 1)

        with patch.object(main, "razorpay_request", return_value={"id": "rfnd_612_1", "status": "pending"}):
            rf = self.client.post(f"/api/admin/orders/{order_id}/refund", json={"reason": "Customer requested"}, headers=self.admin_headers)
            self.assertEqual(rf.status_code, 200, rf.text)

        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        self.assertTrue(any(n["related_entity_id"] == order_id and n["notification_type"] == "refund_processing" for n in notifs))
        self.assertFalse(any(n["related_entity_id"] == order_id and n["notification_type"] == "refund_succeeded" for n in notifs))

        rf_wh_body = json.dumps({
            "event": "refund.processed",
            "payload": {"refund": {"entity": {"id": "rfnd_612_1"}}},
        }).encode()
        rf_wh_sig = hmac.new(b"rzp_test_step612_webhook", rf_wh_body, hashlib.sha256).hexdigest()
        rf_wh = self.client.post("/api/payments/razorpay/webhook", content=rf_wh_body, headers={
            "x-razorpay-signature": rf_wh_sig, "x-razorpay-event-id": "evt_612_rf_1"
        })
        self.assertEqual(rf_wh.status_code, 200)

        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        self.assertTrue(any(n["related_entity_id"] == order_id and n["notification_type"] == "refund_succeeded" for n in notifs))

        fail_order_id, _ = self._place_order(self.cust_a_headers, "home_delivery", "RAZORPAY")
        with patch.object(main, "razorpay_request", return_value={"id": "order_rzp_612_fail", "amount": 36900, "currency": "INR"}):
            self.client.post(f"/api/payments/razorpay/create/{fail_order_id}", headers=self.cust_a_headers)
        f_res = self.client.post(f"/api/payments/razorpay/fail/{fail_order_id}", json={
            "razorpay_order_id": "order_rzp_612_fail", "reason": "Bank declined"
        }, headers=self.cust_a_headers)
        self.assertEqual(f_res.status_code, 200)
        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        self.assertTrue(any(n["related_entity_id"] == fail_order_id and n["notification_type"] == "payment_failed" for n in notifs))

        cod_order_id, _ = self._place_order(self.cust_a_headers, "home_delivery", "COD")
        c_res = self.client.put(f"/api/admin/payments/cod/{cod_order_id}", json={"status": "collected"}, headers=self.admin_headers)
        self.assertEqual(c_res.status_code, 200)
        notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        self.assertTrue(any(n["related_entity_id"] == cod_order_id and n["notification_type"] == "cod_collected" for n in notifs))

    def test_03_discounts_and_loyalty_notifications_and_consent(self):
        self.client.put("/api/notifications/preferences", json={
            "promotional_updates_enabled": True,
            "loyalty_updates_enabled": True,
        }, headers=self.cust_a_headers)
        self.client.put("/api/notifications/preferences", json={
            "promotional_updates_enabled": False,
            "loyalty_updates_enabled": True,
        }, headers=self.cust_b_headers)

        d_res = self.client.post("/api/admin/discounts", json={
            "name": "VIP Customer A Offer",
            "discount_category": "customer_bill",
            "customer_id": self.cust_a_id,
            "discount_type": "fixed",
            "discount_value": 25.0,
            "channel": "online",
            "is_active": True,
        }, headers=self.admin_headers)
        self.assertEqual(d_res.status_code, 201, d_res.text)
        did = d_res.json()["discount"]["id"]

        a_notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        b_notifs = self._get_notifications(self.cust_b_headers)["notifications"]
        self.assertTrue(any(n["notification_type"] == "discount_offer" and n["related_entity_id"] == did for n in a_notifs))
        self.assertFalse(any(n["notification_type"] == "discount_offer" and n["related_entity_id"] == did for n in b_notifs))

        exp_res = self.client.post("/api/admin/discounts", json={
            "name": "Expired Offer",
            "discount_category": "bill_offer",
            "discount_type": "fixed",
            "discount_value": 10.0,
            "end_date": "2020-01-01",
            "channel": "online",
            "is_active": True,
        }, headers=self.admin_headers)
        self.assertEqual(exp_res.status_code, 201)
        exp_id = exp_res.json()["discount"]["id"]
        a_notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        self.assertFalse(any(n["notification_type"] == "discount_offer" and n["related_entity_id"] == exp_id for n in a_notifs))

        self.client.put("/api/admin/loyalty/settings", json={
            "earning_enabled": True,
            "redemption_enabled": True,
            "points_per_amount": 5,
            "spend_unit_amount": 100,
            "earning_channel": "both",
            "point_value_rupees": 1.0,
        }, headers=self.admin_headers)
        l_order_id, _ = self._place_order(self.cust_a_headers, "store_pickup", "COD")
        self.client.put(f"/api/admin/orders/{l_order_id}/tracking", json={"status": "confirmed"}, headers=self.admin_headers)
        self.client.put(f"/api/admin/orders/{l_order_id}/tracking", json={"status": "packed"}, headers=self.admin_headers)
        self.client.put(f"/api/admin/orders/{l_order_id}/tracking", json={"status": "delivered"}, headers=self.admin_headers)
        self.client.put(f"/api/admin/payments/cod/{l_order_id}", json={"status": "collected"}, headers=self.admin_headers)

        a_notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        earn_notifs = [n for n in a_notifs if n["notification_type"] == "loyalty_earned" and n["related_entity_id"] == l_order_id]
        self.assertEqual(len(earn_notifs), 1)
        self.assertIn("15", earn_notifs[0]["message"])

        with database.get_connection() as conn:
            pts_again = main._maybe_award_loyalty_points_for_order(conn, l_order_id)
            self.assertEqual(pts_again, 0)
            conn.commit()
        a_notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        earn_notifs_after = [n for n in a_notifs if n["notification_type"] == "loyalty_earned" and n["related_entity_id"] == l_order_id]
        self.assertEqual(len(earn_notifs_after), 1)

    def test_04_customer_privacy_and_authorization(self):
        self.assertEqual(self.client.get("/api/notifications").status_code, 401)
        self.assertEqual(self.client.get("/api/notifications/unread-count").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/notifications").status_code, 401)

        self.assertEqual(self.client.get("/api/admin/notifications", headers=self.cust_a_headers).status_code, 403)
        self.assertEqual(self.client.post("/api/admin/notifications/announcement", json={
            "title": "Hack", "message": "Unauthorized", "category": "promotional"
        }, headers=self.cust_a_headers).status_code, 403)

        a_list = self._get_notifications(self.cust_a_headers)["notifications"]
        self.assertTrue(len(a_list) > 0)
        target_id = a_list[0]["id"]

        b_list = self._get_notifications(self.cust_b_headers)["notifications"]
        self.assertFalse(any(n["id"] == target_id for n in b_list))
        self.assertEqual(self.client.patch(f"/api/notifications/{target_id}/read", headers=self.cust_b_headers).status_code, 404)

        self.assertEqual(self.client.patch(f"/api/notifications/{target_id}/read", headers=self.cust_a_headers).status_code, 200)
        self.assertEqual(self.client.post("/api/notifications/read-all", headers=self.cust_a_headers).status_code, 200)
        cnt = self.client.get("/api/notifications/unread-count", headers=self.cust_a_headers).json()["unread_count"]
        self.assertEqual(cnt, 0)

    def test_05_outbox_reliability_retries_and_failure_isolation(self):
        self.client.put("/api/notifications/preferences", json={
            "email_enabled": True,
            "promotional_updates_enabled": True,
        }, headers=self.cust_a_headers)

        stock_before = database.fetch_one("SELECT stock FROM product_variants WHERE id=?", (self.variant_id,))["stock"]
        with patch.object(main, "enqueue_notification", side_effect=RuntimeError("Simulated notification crash")):
            order_id, _ = self._place_order(self.cust_a_headers, "home_delivery", "COD")
        stock_after = database.fetch_one("SELECT stock FROM product_variants WHERE id=?", (self.variant_id,))["stock"]
        self.assertEqual(stock_after, stock_before - 1)
        self.assertIsNotNone(database.fetch_one("SELECT id FROM orders WHERE id=?", (order_id,)))

        with database.get_connection() as conn:
            notifications.enqueue_notification(
                conn,
                user_id=self.cust_a_id,
                notification_type="order_confirmed",
                title="Test Outbox",
                message="Outbox message",
                idempotency_key="outbox_test_unique_612",
                channels=["email"],
            )
            notifications.enqueue_notification(
                conn,
                user_id=self.cust_a_id,
                notification_type="order_confirmed",
                title="Test Outbox",
                message="Outbox message",
                idempotency_key="outbox_test_unique_612",
                channels=["email"],
            )
            conn.commit()
        email_rows = database.fetch_all(
            "SELECT * FROM notification_outbox WHERE idempotency_key='outbox_test_unique_612:email'"
        )
        self.assertEqual(len(email_rows), 1)
        oid = email_rows[0]["id"]

        failing_adapter = {"email": lambda *args: (False, None, "SMTP timeout")}
        for _ in range(3):
            database.execute("UPDATE notification_outbox SET next_attempt_at=NULL WHERE id=?", (oid,))
            notifications.process_notification_outbox(limit=20, adapter_overrides=failing_adapter)

        row_after_fail = database.fetch_one("SELECT * FROM notification_outbox WHERE id=?", (oid,))
        self.assertEqual(row_after_fail["status"], "permanently_failed")
        self.assertEqual(row_after_fail["attempt_count"], 3)

        retry_res = self.client.post(f"/api/admin/notifications/outbox/{oid}/retry", headers=self.admin_headers)
        self.assertEqual(retry_res.status_code, 200)

        send_calls = []
        def ok_adapter(recipient, subject, body, payload):
            send_calls.append(recipient)
            return True, "msg_ok_612", None

        res1 = notifications.process_notification_outbox(limit=20, adapter_overrides={"email": ok_adapter})
        res2 = notifications.process_notification_outbox(limit=20, adapter_overrides={"email": ok_adapter})
        self.assertGreaterEqual(res1["sent"], 1)
        self.assertEqual(res2["sent"], 0)
        self.assertEqual(send_calls.count("custa612@example.com"), 1)

        logs = database.fetch_all("SELECT * FROM notification_delivery_logs WHERE outbox_id=? ORDER BY id DESC", (oid,))
        self.assertTrue(any(l["result"] == "sent" and l["provider_reference"] == "msg_ok_612" for l in logs))
        self.assertTrue(any(l["result"] == "failed" and "SMTP timeout" in (l["error_detail"] or "") for l in logs))

    def test_06_admin_templates_announcements_and_db_integrity(self):
        self.assertEqual(self.client.get("/api/admin/notifications/summary", headers=self.admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/notifications", headers=self.admin_headers).status_code, 200)
        prov = self.client.get("/api/admin/notifications/providers/status", headers=self.admin_headers).json()["providers"]
        self.assertTrue(prov["in_app"]["configured"])
        self.assertFalse(prov["email"]["configured"])

        tpls = self.client.get("/api/admin/notifications/templates", headers=self.admin_headers).json()["templates"]
        tid = tpls[0]["id"]
        bad_script = self.client.put(f"/api/admin/notifications/templates/{tid}", json={
            "subject": "Hello",
            "body": "<script>alert(1)</script>",
            "is_active": True,
        }, headers=self.admin_headers)
        self.assertEqual(bad_script.status_code, 422)

        bad_var = self.client.put(f"/api/admin/notifications/templates/{tid}", json={
            "subject": "Hello",
            "body": "Secret {{jwt_token}}",
            "is_active": True,
        }, headers=self.admin_headers)
        self.assertEqual(bad_var.status_code, 422)

        ann = self.client.post("/api/admin/notifications/announcement", json={
            "title": "Weekend Fresh Arrival",
            "message": "Fresh grains and cooking oil stocked at Sri Sai Balaji Medak.",
            "category": "promotional",
            "audience": "all_opted_in",
            "channels": ["in_app"],
        }, headers=self.admin_headers)
        self.assertEqual(ann.status_code, 201, ann.text)
        ann_id = ann.json()["announcement_id"]
        a_notifs = self._get_notifications(self.cust_a_headers)["notifications"]
        b_notifs = self._get_notifications(self.cust_b_headers)["notifications"]
        self.assertTrue(any(n["notification_type"] == "announcement" and n["related_entity_id"] == ann_id for n in a_notifs))
        self.assertFalse(any(n["notification_type"] == "announcement" and n["related_entity_id"] == ann_id for n in b_notifs))

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            idx_names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
            for expected_idx in ("idx_notifications_user_read", "idx_outbox_status_next", "idx_delivery_logs_outbox"):
                self.assertIn(expected_idx, idx_names)


if __name__ == "__main__":
    unittest.main()
