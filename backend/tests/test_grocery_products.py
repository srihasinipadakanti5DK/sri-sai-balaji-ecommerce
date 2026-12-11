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


BASE = "http://127.0.0.1:8008"


def api(method, path, token=None, body=None):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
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


class GroceryProductVariantTests(unittest.TestCase):
    server = None
    thread = None

    @classmethod
    def setUpClass(cls):
        cls.db_path = os.getenv("SHOPEASE_DB_PATH")
        assert cls.db_path and "shopease.db" not in cls.db_path.lower(), (
            f"Refusing to run against non-isolated DB: {cls.db_path}"
        )
        config = uvicorn.Config(main.app, host="127.0.0.1", port=8008, log_level="warning")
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

        for name, email in [
            ("Customer One", "cust@grocery.local"),
            ("Store Admin", "admin@grocery.local"),
        ]:
            st, _ = api("POST", "/api/auth/register", body={
                "name": name, "email": email, "password": "Password123!", "phone": "9000000000"
            })
            assert st == 201

        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE users SET role='admin' WHERE email='admin@grocery.local'")
        conn.commit()
        conn.close()

        cls.token_cust = api("POST", "/api/auth/login", body={"email": "cust@grocery.local", "password": "Password123!"})[1]["access_token"]
        cls.token_admin = api("POST", "/api/auth/login", body={"email": "admin@grocery.local", "password": "Password123!"})[1]["access_token"]

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)

    def test_01_admin_auth_and_product_crud(self):
        # Non-admin & unauthenticated blocked
        st, _ = api("POST", "/api/admin/products", body={
            "name": "Rice", "category": "Staples", "price": 60.0
        })
        self.assertEqual(st, 401)
        st, _ = api("POST", "/api/admin/products", token=self.token_cust, body={
            "name": "Rice", "category": "Staples", "price": 60.0
        })
        self.assertEqual(st, 403)
        st, _ = api("PUT", "/api/admin/products/1", token=self.token_cust, body={
            "name": "Hacked", "category": "Staples"
        })
        self.assertEqual(st, 403)

        # Admin creates grocery product
        st, created = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Sona Masoori Rice",
            "description": "Premium aged rice",
            "category": "Rice & Grains",
            "brand": "Balaji Select",
            "image_url": "/images/rice.jpg",
            "price": 62.0,
            "mrp": 70.0,
            "unit": "kg",
            "sku": "RICE-STD-1KG",
        })
        self.assertEqual(st, 201, created)
        prod = created["product"]
        pid = prod["id"]
        self.assertEqual(prod["brand"], "Balaji Select")
        self.assertEqual(prod["unit"], "kg")
        self.assertEqual(len(prod["variants"]), 1)

        # Verify stock unchanged by metadata update
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE products SET stock=25 WHERE id=?", (pid,))
        conn.execute("UPDATE product_variants SET stock=25 WHERE product_id=?", (pid,))
        conn.commit()
        conn.close()

        st, upd = api("PUT", f"/api/admin/products/{pid}", token=self.token_admin, body={
            "name": "Sona Masoori Rice (Aged)",
            "description": "Updated description",
            "category": "Rice & Grains",
            "brand": "Sri Sai Balaji",
            "image_url": "/images/rice-v2.jpg",
            "unit": "kg",
            "is_active": True,
        })
        self.assertEqual(st, 200, upd)
        self.assertEqual(upd["product"]["stock"], 25)
        self.assertEqual(upd["product"]["variants"][0]["stock"], 25)
        self.assertEqual(upd["product"]["variants"][0]["price"], 62.0)

        # Public listing & detail
        st, pub_list = api("GET", "/api/products?search=Balaji")
        self.assertEqual(st, 200)
        self.assertTrue(any(p["id"] == pid for p in pub_list["products"]))
        st, pub_one = api("GET", f"/api/products/{pid}")
        self.assertEqual(st, 200)
        self.assertIn("price", pub_one["product"])
        self.assertIn("stock", pub_one["product"])

    def test_02_variants_sku_mrp_and_visibility(self):
        # Create cooking oil product
        st, oil = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Sunflower Cooking Oil",
            "description": "Refined cooking oil",
            "category": "Cooking Oil",
            "brand": "Freedom",
            "price": 135.0,
            "mrp": 150.0,
            "unit": "litre",
            "sku": "OIL-1L",
        })
        self.assertEqual(st, 201)
        pid = oil["product"]["id"]

        # Add 500 ml and 5 litres variants
        st, v500 = api("POST", f"/api/admin/products/{pid}/variants", token=self.token_admin, body={
            "variant_name": "500 ml Pouch",
            "sku": "OIL-500ML",
            "unit": "ml",
            "mrp": 80.0,
            "price": 72.0,
        })
        self.assertEqual(st, 201, v500)
        v500_id = v500["variant"]["id"]

        st, v5l = api("POST", f"/api/admin/products/{pid}/variants", token=self.token_admin, body={
            "variant_name": "5 Litre Can",
            "sku": "OIL-5L",
            "unit": "litre",
            "mrp": 740.0,
            "price": 680.0,
        })
        self.assertEqual(st, 201, v5l)

        # Multiple variants represented cleanly without overwriting legacy product.price
        st, pub_oil = api("GET", f"/api/products/{pid}")
        self.assertEqual(st, 200)
        self.assertTrue(pub_oil["product"]["has_multiple_variants"])
        self.assertEqual(pub_oil["product"]["variant_count"], 3)
        self.assertEqual(pub_oil["product"]["price"], 135.0)
        self.assertEqual(pub_oil["product"]["price_range"], {"min": 72.0, "max": 680.0})

        # Duplicate SKU rejected -> 409
        st, _ = api("POST", f"/api/admin/products/{pid}/variants", token=self.token_admin, body={
            "variant_name": "Duplicate",
            "sku": "OIL-500ML",
            "unit": "ml",
            "price": 75.0,
        })
        self.assertEqual(st, 409)

        # Invalid MRP < price -> 422; negative price -> 422
        st, _ = api("POST", f"/api/admin/products/{pid}/variants", token=self.token_admin, body={
            "variant_name": "Bad MRP",
            "sku": "OIL-BAD-MRP",
            "unit": "ml",
            "mrp": 50.0,
            "price": 70.0,
        })
        self.assertEqual(st, 422)
        st, _ = api("POST", f"/api/admin/products/{pid}/variants", token=self.token_admin, body={
            "variant_name": "Neg Price",
            "unit": "ml",
            "price": -5.0,
        })
        self.assertEqual(st, 422)

        # Invalid product/variant relationship -> 404
        st, _ = api("GET", f"/api/admin/products/1/variants/{v500_id}", token=self.token_admin)
        self.assertEqual(st, 404)

        # Update variant preserves stock
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE product_variants SET stock=14 WHERE id=?", (v500_id,))
        conn.commit()
        conn.close()
        st, v_upd = api("PUT", f"/api/admin/products/{pid}/variants/{v500_id}", token=self.token_admin, body={
            "variant_name": "500 ml Pouch (New Pack)",
            "sku": "OIL-500ML",
            "unit": "ml",
            "mrp": 82.0,
            "price": 74.0,
            "is_default": False,
            "is_active": True,
        })
        self.assertEqual(st, 200)
        self.assertEqual(v_upd["variant"]["stock"], 14)

        # Deactivate variant -> hidden from public, visible to admin
        st, _ = api("PATCH", f"/api/admin/products/{pid}/variants/{v500_id}/status", token=self.token_admin, body={"is_active": False})
        self.assertEqual(st, 200)
        st, pub_vars = api("GET", f"/api/products/{pid}/variants")
        self.assertEqual(st, 200)
        self.assertFalse(any(v["id"] == v500_id for v in pub_vars["variants"]))
        st, adm_vars = api("GET", f"/api/admin/products/{pid}/variants", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertTrue(any(v["id"] == v500_id for v in adm_vars["variants"]))

        # Deactivate product -> hidden from public & cannot add active variant (409)
        st, _ = api("PATCH", f"/api/admin/products/{pid}/status", token=self.token_admin, body={"is_active": False})
        self.assertEqual(st, 200)
        st, _ = api("GET", f"/api/products/{pid}")
        self.assertEqual(st, 404)
        st, _ = api("POST", f"/api/admin/products/{pid}/variants", token=self.token_admin, body={
            "variant_name": "2 Litre",
            "sku": "OIL-2L",
            "unit": "litre",
            "price": 260.0,
            "is_active": True,
        })
        self.assertEqual(st, 409)

    def test_03_admin_categories_crud(self):
        # Customer blocked -> 403
        self.assertEqual(api("POST", "/api/admin/categories", token=self.token_cust, body={"name": "Spices"})[0], 403)

        # Create category -> 201
        st, c1 = api("POST", "/api/admin/categories", token=self.token_admin, body={
            "name": "Dal & Pulses", "description": "Lentils and pulses"
        })
        self.assertEqual(st, 201, c1)
        cid = c1["category"]["id"]

        # Duplicate category -> 409
        self.assertEqual(api("POST", "/api/admin/categories", token=self.token_admin, body={
            "name": "dal & pulses"
        })[0], 409)

        # Create product in that category & rename category -> product follows
        st, p = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Moong Dal", "category": "Dal & Pulses", "price": 110.0, "low_stock_threshold": 8
        })
        self.assertEqual(st, 201)
        self.assertEqual(p["product"]["variants"][0]["low_stock_threshold"], 8)

        st, upd = api("PUT", f"/api/admin/categories/{cid}", token=self.token_admin, body={
            "name": "Pulses & Lentils", "description": "Updated desc"
        })
        self.assertEqual(st, 200, upd)
        st, p_after = api("GET", f"/api/admin/products/{p['product']['id']}", token=self.token_admin)
        self.assertEqual(p_after["product"]["category"], "Pulses & Lentils")


if __name__ == "__main__":
    unittest.main(verbosity=2)
