"""Isolated Phase 9.1 multilingual backend tests (Telugu te-IN and English en-IN)."""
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
import urllib.parse
import urllib.request

import uvicorn

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_phase9_{os.getpid()}.db")
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import database  # noqa: E402
import i18n  # noqa: E402
import main  # noqa: E402
import notifications  # noqa: E402
import pdf_generator  # noqa: E402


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

    def _req(self, method, path, json_body=None, headers=None, params=None):
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req_headers = dict(headers or {})
        data = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return _Resp(resp.status, json.loads(raw) if raw else {})
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                body = json.loads(raw)
            except Exception:
                body = {"detail": raw}
            return _Resp(exc.code, body)

    def get(self, path, headers=None, params=None):
        return self._req("GET", path, headers=headers, params=params)

    def post(self, path, json=None, headers=None):
        return self._req("POST", path, json_body=json, headers=headers)

    def put(self, path, json=None, headers=None):
        return self._req("PUT", path, json_body=json, headers=headers)


class Phase9MultilingualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(TEMP_DB):
            os.remove(TEMP_DB)
        database.init_db()

        admin_hash = main.hash_password("AdminPass@123")
        cust_hash = main.hash_password("CustPass@123")
        conn = database.get_connection()
        try:
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role, is_active, preferred_language) VALUES (?, ?, ?, 'admin', 1, 'te-IN')",
                ("Phase9 Admin", "p9admin@example.com", admin_hash),
            )
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role, is_active, preferred_language) VALUES (?, ?, ?, 'customer', 1, 'te-IN')",
                ("Phase9 Customer", "p9cust@example.com", cust_hash),
            )
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role, is_active, preferred_language) VALUES (?, ?, ?, 'customer', 1, 'en-IN')",
                ("Phase9 English Customer", "p9cust_en@example.com", cust_hash),
            )
            conn.commit()
        finally:
            conn.close()

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        cls.server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(50):
            if cls.server.started:
                break
            time.sleep(0.05)

        cls.client = _HttpClient(f"http://127.0.0.1:{port}")
        cls.admin_token = cls._login("p9admin@example.com", "AdminPass@123")
        cls.cust_token = cls._login("p9cust@example.com", "CustPass@123")

    @classmethod
    def _login(cls, email, password):
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200, res.text
        data = res.json()
        return data.get("access_token") or data["token"]

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        for suffix in ("", "-wal", "-shm"):
            p = TEMP_DB + suffix
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def test_01_i18n_locale_negotiation_and_nfc(self):
        self.assertEqual(i18n.resolve_request_language(), "en-IN")
        self.assertEqual(i18n.resolve_request_language(x_language="te-IN"), "te-IN")
        self.assertEqual(i18n.resolve_request_language(x_language="te"), "te-IN")
        self.assertEqual(i18n.resolve_request_language(accept_language="te-IN,te;q=0.9,en;q=0.8"), "te-IN")
        self.assertEqual(i18n.resolve_request_language(user_preferred="te-IN"), "te-IN")
        self.assertEqual(i18n.normalize_search_text("  సోనా మసూరి  "), "సోనా మసూరి")
        self.assertIn("చెల్లని", i18n.t_msg("auth.invalid_credentials", "te-IN"))

    def test_02_profile_preferred_language_update_and_validation(self):
        headers = {"Authorization": f"Bearer {self.cust_token}"}
        res = self.client.put(
            "/api/users/me/profile",
            json={"name": "Phase9 Customer", "phone": "9876543210", "preferred_language": "en-IN"},
            headers=headers,
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["user"]["preferred_language"], "en-IN")

        res_te = self.client.put(
            "/api/users/me/profile",
            json={"name": "Phase9 Customer", "phone": "9876543210", "preferred_language": "te-IN"},
            headers=headers,
        )
        self.assertEqual(res_te.status_code, 200, res_te.text)
        self.assertEqual(res_te.json()["user"]["preferred_language"], "te-IN")

        bad = self.client.put(
            "/api/users/me/profile",
            json={"name": "Phase9 Customer", "preferred_language": "fr-FR"},
            headers=headers,
        )
        self.assertEqual(bad.status_code, 422)

    def test_03_telugu_content_crud_and_unicode_search(self):
        headers = {"Authorization": f"Bearer {self.admin_token}"}
        cat_res = self.client.post(
            "/api/admin/categories",
            json={
                "name": "Rice & Grains",
                "name_te": "బియ్యం మరియు ధాన్యాలు",
                "description": "Staple grains",
                "description_te": "నిత్యావసర ధాన్యాలు",
            },
            headers=headers,
        )
        self.assertEqual(cat_res.status_code, 201, cat_res.text)
        self.assertEqual(cat_res.json()["category"]["name_te"], "బియ్యం మరియు ధాన్యాలు")

        prod_res = self.client.post(
            "/api/admin/products",
            json={
                "name": "Sona Masoori Rice",
                "name_te": "సోనా మసూరి బియ్యం",
                "description": "Premium aged rice",
                "description_te": "నాణ్యమైన పాత బియ్యం",
                "category": "Rice & Grains",
                "price": 62.0,
                "mrp": 70.0,
                "unit": "kg",
                "sku": "P9-RICE-01",
                "is_active": True,
            },
            headers=headers,
        )
        self.assertEqual(prod_res.status_code, 201, prod_res.text)
        prod = prod_res.json()["product"]
        self.assertEqual(prod["name_te"], "సోనా మసూరి బియ్యం")

        upd = self.client.put(
            f"/api/admin/products/{prod['id']}",
            json={
                "name": "Sona Masoori Rice",
                "name_te": "సోనా మసూరి బియ్యం (సూపర్)",
                "description": "Premium aged rice",
                "description_te": "నాణ్యమైన పాత బియ్యం",
                "category": "Rice & Grains",
                "unit": "kg",
                "is_active": True,
            },
            headers=headers,
        )
        self.assertEqual(upd.status_code, 200, upd.text)
        self.assertEqual(upd.json()["product"]["name_te"], "సోనా మసూరి బియ్యం (సూపర్)")

        search_res = self.client.get("/api/products", params={"search": "సోనా మసూరి"})
        self.assertEqual(search_res.status_code, 200, search_res.text)
        names = [p["name"] for p in search_res.json()["products"]]
        self.assertIn("Sona Masoori Rice", names)

        area_res = self.client.post(
            "/api/admin/delivery-areas",
            json={
                "area_name": "Phase9 Medak Village",
                "area_name_te": "మెదక్ గ్రామం",
                "city": "Medak",
                "postal_code": "502110",
                "delivery_charge": 20.0,
                "is_active": True,
            },
            headers=headers,
        )
        self.assertEqual(area_res.status_code, 201, area_res.text)
        self.assertEqual(area_res.json()["delivery_area"]["area_name_te"], "మెదక్ గ్రామం")

    def test_04_notification_template_translations_resolution(self):
        conn = database.get_connection()
        try:
            te_count = conn.execute(
                "SELECT COUNT(*) FROM notification_template_translations WHERE language='te-IN'"
            ).fetchone()[0]
            self.assertGreaterEqual(te_count, 22)
            te_user = conn.execute("SELECT id FROM users WHERE email='p9cust@example.com'").fetchone()["id"]
            en_user = conn.execute("SELECT id FROM users WHERE email='p9cust_en@example.com'").fetchone()["id"]
        finally:
            conn.close()

        notifications.enqueue_notification(
            None,
            user_id=te_user,
            notification_type="order_placed",
            title="Order Placed",
            message="Order ORD-P9-01 placed",
            template_key="order_placed",
            template_vars={"order_number": "ORD-P9-01", "total": "250.00"},
            essential=True,
        )
        notifications.enqueue_notification(
            None,
            user_id=en_user,
            notification_type="order_placed",
            title="Order Placed",
            message="Order ORD-P9-02 placed",
            template_key="order_placed",
            template_vars={"order_number": "ORD-P9-02", "total": "250.00"},
            essential=True,
        )

        conn = database.get_connection()
        try:
            te_notif = conn.execute(
                "SELECT title, message FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 1",
                (te_user,),
            ).fetchone()
            en_notif = conn.execute(
                "SELECT title, message FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 1",
                (en_user,),
            ).fetchone()
        finally:
            conn.close()

        self.assertIn("ORD-P9-01", te_notif["message"])
        self.assertRegex(te_notif["title"], r"[\u0C00-\u0C7F]")
        self.assertIn("ORD-P9-02", en_notif["message"])
        self.assertNotRegex(en_notif["title"], r"[\u0C00-\u0C7F]")

    def test_05_telugu_and_english_pdf_generation(self):
        invoice = {
            "invoice_number": "INV-P9-001",
            "created_at": "2026-12-28 11:00:00",
            "business_name_snapshot": "Sri Sai Balaji Kirana and General Stores",
            "business_address_snapshot": "Medak, Telangana - 502110",
            "business_phone_snapshot": "9876543210",
            "customer_name_snapshot": "రాజేష్ కుమార్ / Rajesh",
            "customer_phone_snapshot": "9000000001",
            "footer_snapshot": "ధన్యవాదాలు / Thank you",
        }
        order = {
            "order_number": "ORD-P9-100",
            "fulfillment_type": "home_delivery",
            "payment_method": "COD",
            "payment_status": "pending",
            "subtotal": 3500.0,
            "discount": 0.0,
            "delivery_charge": 0.0,
            "total": 3500.0,
        }
        items = [
            {
                "name": f"సోనా మసూరి బియ్యం #{i}",
                "variant": "1 kg",
                "qty": 1,
                "rate": 100.0,
                "total": 100.0,
            }
            for i in range(1, 36)
        ]

        te_pdf = pdf_generator.render_document_pdf(
            title="TAX INVOICE",
            business_name=invoice["business_name_snapshot"],
            business_address=invoice["business_address_snapshot"],
            business_contact=invoice["business_phone_snapshot"],
            doc_number=invoice["invoice_number"],
            doc_date=invoice["created_at"],
            reference_label="Order",
            reference_value=order["order_number"],
            customer_lines=[invoice["customer_name_snapshot"], invoice["customer_phone_snapshot"]],
            items=items,
            summary_lines=[("Total", "3500.00")],
            footer_text=invoice["footer_snapshot"],
            language="te-IN",
        )
        en_pdf = pdf_generator.render_document_pdf(
            title="TAX INVOICE",
            business_name=invoice["business_name_snapshot"],
            business_address=invoice["business_address_snapshot"],
            business_contact=invoice["business_phone_snapshot"],
            doc_number=invoice["invoice_number"],
            doc_date=invoice["created_at"],
            reference_label="Order",
            reference_value=order["order_number"],
            customer_lines=[invoice["customer_name_snapshot"], invoice["customer_phone_snapshot"]],
            items=items,
            summary_lines=[("Total", "3500.00")],
            footer_text=invoice["footer_snapshot"],
            language="en-IN",
        )
        self.assertTrue(te_pdf.startswith(b"%PDF-1.4"))
        self.assertTrue(en_pdf.startswith(b"%PDF-1.4"))
        self.assertGreater(len(te_pdf), 15000)
        self.assertIn(b"NotoSansTelugu", te_pdf)

    def test_06_additive_sqlite_migration_idempotency(self):
        database.init_db()
        conn = sqlite3.connect(TEMP_DB)
        try:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
            self.assertIn("preferred_language", cols)
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            self.assertIn("notification_template_translations", tables)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
