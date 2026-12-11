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

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_test_step615_{os.getpid()}.db")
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

    def delete(self, path, headers=None):
        return self._req("DELETE", path, headers=headers)


class Step615HomepageContentTests(unittest.TestCase):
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

        cls.admin_headers = cls._register_and_login("Store Admin", "admin615@example.com", "AdminPass123!", role="admin")
        cls.cust_headers = cls._register_and_login("Customer A", "custa615@example.com", "CustPass123!")

        p_res = cls.client.post("/api/admin/products", json={
            "name": "Moong Dal", "description": "Split yellow dal", "category": "Groceries", "price": 140.0, "is_active": True
        }, headers=cls.admin_headers)
        cls.product_id = p_res.json()["product"]["id"]
        cls.cat_id = cls.client.get("/api/categories").json()["categories"][0]["id"]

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
    def _register_and_login(cls, name, email, password, role="customer"):
        cls.client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
        if role == "admin":
            database.execute("UPDATE users SET role='admin' WHERE email=?", (email,))
        res = cls.client.post("/api/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_01_public_endpoints_and_all_default_pages_and_auth(self):
        hp = self.client.get("/api/store/homepage")
        self.assertEqual(hp.status_code, 200)
        keys = [s["section_key"] for s in hp.json()["sections"]]
        for expected in ("hero", "featured_categories", "featured_products", "store_intro", "delivery_pickup_info", "why_shop_with_us", "support_contact"):
            self.assertIn(expected, keys)
        self.assertNotIn("updated_by", hp.json()["sections"][0])

        for slug in ("about", "contact", "delivery-policy", "return-policy", "cancellation-policy", "privacy-policy", "terms"):
            res = self.client.get(f"/api/store/pages/{slug}")
            self.assertEqual(res.status_code, 200, slug)
            self.assertNotIn("updated_by", res.json()["page"])

        self.assertEqual(self.client.get("/api/store/pages/nonexistent-slug").status_code, 404)
        self.assertEqual(self.client.get("/api/store/faqs").status_code, 200)

        for ep in ("/api/admin/content/homepage", "/api/admin/content/banners", "/api/admin/content/pages", "/api/admin/content/faqs"):
            self.assertEqual(self.client.get(ep).status_code, 401)
            self.assertEqual(self.client.get(ep, headers=self.cust_headers).status_code, 403)

    def test_02_homepage_sections_ordering_enable_disable_and_selected_ids(self):
        # Reject nonexistent category/product IDs
        bad_cat = self.client.put("/api/admin/content/homepage", json={
            "sections": [{"section_key": "featured_categories", "selected_ids": [99999], "is_enabled": True, "display_order": 2}]
        }, headers=self.admin_headers)
        self.assertEqual(bad_cat.status_code, 422)

        bad_prod = self.client.put("/api/admin/content/homepage", json={
            "sections": [{"section_key": "featured_products", "selected_ids": [99999], "is_enabled": True, "display_order": 3}]
        }, headers=self.admin_headers)
        self.assertEqual(bad_prod.status_code, 422)

        # Update section ordering, disable why_shop_with_us, and attach real category/product IDs
        upd = self.client.put("/api/admin/content/homepage", json={
            "sections": [
                {"section_key": "hero", "heading": "Welcome to Sri Sai Balaji", "is_enabled": True, "display_order": 1},
                {"section_key": "support_contact", "heading": "Need Help?", "is_enabled": True, "display_order": 2},
                {"section_key": "featured_categories", "heading": "Categories", "selected_ids": [self.cat_id], "is_enabled": True, "display_order": 3},
                {"section_key": "featured_products", "heading": "Top Picks", "selected_ids": [self.product_id], "is_enabled": True, "display_order": 4},
                {"section_key": "why_shop_with_us", "heading": "Hidden Section", "is_enabled": False, "display_order": 5},
            ]
        }, headers=self.admin_headers)
        self.assertEqual(upd.status_code, 200, upd.text)

        pub = self.client.get("/api/store/homepage").json()["sections"]
        pub_keys = [s["section_key"] for s in pub]
        self.assertNotIn("why_shop_with_us", pub_keys)
        self.assertLess(pub_keys.index("support_contact"), pub_keys.index("featured_categories"))
        fc = next(s for s in pub if s["section_key"] == "featured_categories")
        fp = next(s for s in pub if s["section_key"] == "featured_products")
        self.assertEqual(fc["selected_ids"], [self.cat_id])
        self.assertEqual(fp["selected_ids"], [self.product_id])

    def test_03_banners_date_filtering_pages_and_faqs(self):
        # Active banner, inactive banner, expired banner, future banner
        b_act = self.client.post("/api/admin/content/banners", json={
            "title": "Active Banner", "button_text": "Shop", "button_url": "/", "is_active": True, "display_order": 1
        }, headers=self.admin_headers)
        b_inact = self.client.post("/api/admin/content/banners", json={
            "title": "Inactive Banner", "is_active": False, "display_order": 2
        }, headers=self.admin_headers)
        b_past = self.client.post("/api/admin/content/banners", json={
            "title": "Expired Banner", "is_active": True, "start_date": "2020-01-01", "end_date": "2020-01-31", "display_order": 3
        }, headers=self.admin_headers)
        b_future = self.client.post("/api/admin/content/banners", json={
            "title": "Future Banner", "is_active": True, "start_date": "2099-01-01", "end_date": "2099-01-31", "display_order": 4
        }, headers=self.admin_headers)
        for b in (b_act, b_inact, b_past, b_future):
            self.assertEqual(b.status_code, 201)

        pub_titles = [b["title"] for b in self.client.get("/api/store/banners").json()["banners"]]
        self.assertIn("Active Banner", pub_titles)
        self.assertNotIn("Inactive Banner", pub_titles)
        self.assertNotIn("Expired Banner", pub_titles)
        self.assertNotIn("Future Banner", pub_titles)

        self.assertEqual(self.client.delete(f"/api/admin/content/banners/{b_inact.json()['banner']['id']}", headers=self.admin_headers).status_code, 200)

        # Page publish/unpublish
        self.assertEqual(self.client.put("/api/admin/content/pages/terms", json={
            "title": "Terms", "content": "Draft terms", "is_published": False
        }, headers=self.admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/store/pages/terms").status_code, 404)
        self.assertEqual(self.client.put("/api/admin/content/pages/terms", json={
            "title": "Terms", "content": "Published terms", "is_published": True
        }, headers=self.admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/store/pages/terms").status_code, 200)

        # FAQ create/edit/deactivate/delete
        f1 = self.client.post("/api/admin/content/faqs", json={
            "question": "FAQ Active?", "answer": "Yes.", "is_active": True, "display_order": 1
        }, headers=self.admin_headers)
        f2 = self.client.post("/api/admin/content/faqs", json={
            "question": "FAQ Hidden?", "answer": "No.", "is_active": False, "display_order": 2
        }, headers=self.admin_headers)
        pub_faq_qs = [f["question"] for f in self.client.get("/api/store/faqs").json()["faqs"]]
        self.assertIn("FAQ Active?", pub_faq_qs)
        self.assertNotIn("FAQ Hidden?", pub_faq_qs)
        self.assertEqual(self.client.delete(f"/api/admin/content/faqs/{f2.json()['faq']['id']}", headers=self.admin_headers).status_code, 200)

    def test_04_security_validation_and_preservation(self):
        for bad_url in ("javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "//evil.com", "ftp://files"):
            self.assertEqual(self.client.post("/api/admin/content/banners", json={
                "title": "Bad URL", "button_url": bad_url
            }, headers=self.admin_headers).status_code, 422)

        for xss in ("<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<iframe src='x'></iframe>"):
            self.assertEqual(self.client.post("/api/admin/content/banners", json={"title": xss}, headers=self.admin_headers).status_code, 422)

        self.assertEqual(self.client.post("/api/admin/content/banners", json={
            "title": "Bad Dates", "start_date": "2026-12-20", "end_date": "2026-12-01"
        }, headers=self.admin_headers).status_code, 422)
        self.assertEqual(self.client.post("/api/admin/content/faqs", json={
            "question": "Q?", "answer": "A.", "display_order": -1
        }, headers=self.admin_headers).status_code, 422)
        self.assertEqual(self.client.put("/api/admin/content/pages/about", json={
            "title": "About", "content": "x" * 10001, "is_published": True
        }, headers=self.admin_headers).status_code, 422)

        # Preservation of delivery area & store settings & DB integrity
        medak = database.fetch_one("SELECT delivery_charge, free_delivery_above FROM delivery_areas WHERE postal_code='502110'")
        self.assertEqual(medak["delivery_charge"], 49.0)
        self.assertEqual(medak["free_delivery_above"], 999.0)
        self.assertIsNotNone(database.fetch_one("SELECT id FROM products WHERE id=?", (self.product_id,)))

        with sqlite3.connect(TEMP_DB) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])


if __name__ == "__main__":
    unittest.main()
