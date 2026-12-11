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


BASE = "http://127.0.0.1:8009"
TEST_KEY_ID = "rzp_test_step3"
TEST_KEY_SECRET = "secret_step3_xyz"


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


class VariantCheckoutTests(unittest.TestCase):
    server = None
    thread = None

    @classmethod
    def setUpClass(cls):
        cls.db_path = os.getenv("SHOPEASE_DB_PATH")
        assert cls.db_path and "shopease.db" not in cls.db_path.lower()
        os.environ["RAZORPAY_KEY_ID"] = TEST_KEY_ID
        os.environ["RAZORPAY_KEY_SECRET"] = TEST_KEY_SECRET
        os.environ["RAZORPAY_MODE"] = "test"

        cls.rp_counter = 0

        def mock_rp(path, method="POST", payload=None):
            cls.rp_counter += 1
            return {
                "id": f"order_s3_{cls.rp_counter}",
                "amount": payload["amount"],
                "currency": "INR",
                "status": "created",
            }

        main.razorpay_request = mock_rp

        config = uvicorn.Config(main.app, host="127.0.0.1", port=8009, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(40):
            try:
                if api("GET", "/api/health")[0] == 200:
                    break
            except Exception:
                time.sleep(0.1)

        for name, email in [
            ("Alice", "alice@s3.local"),
            ("Bob", "bob@s3.local"),
            ("Admin", "admin@s3.local"),
        ]:
            assert api("POST", "/api/auth/register", body={
                "name": name, "email": email, "password": "Password123!", "phone": "9000000000"
            })[0] == 201

        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE users SET role='admin' WHERE email='admin@s3.local'")
        conn.commit()
        conn.close()

        cls.token_a = api("POST", "/api/auth/login", body={"email": "alice@s3.local", "password": "Password123!"})[1]["access_token"]
        cls.token_b = api("POST", "/api/auth/login", body={"email": "bob@s3.local", "password": "Password123!"})[1]["access_token"]
        cls.token_admin = api("POST", "/api/auth/login", body={"email": "admin@s3.local", "password": "Password123!"})[1]["access_token"]

        cls.addr_a = api("POST", "/api/addresses", token=cls.token_a, body={
            "full_name": "Alice", "phone": "9000000001", "line1": "Medak Road",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True,
        })[1]["address"]["id"]
        cls.addr_b = api("POST", "/api/addresses", token=cls.token_b, body={
            "full_name": "Bob", "phone": "9000000002", "line1": "Station Road",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True,
        })[1]["address"]["id"]

        # Create Rice product with 1kg (default, price=60) and 5kg (price=280) variants
        st, p1 = api("POST", "/api/admin/products", token=cls.token_admin, body={
            "name": "Sona Masoori Rice", "category": "Rice & Grains", "brand": "Balaji",
            "price": 60.0, "mrp": 70.0, "unit": "kg", "sku": "RICE-1KG",
        })
        assert st == 201
        cls.rice_id = p1["product"]["id"]
        cls.rice_1kg_vid = p1["product"]["variants"][0]["id"]

        st, v5 = api("POST", f"/api/admin/products/{cls.rice_id}/variants", token=cls.token_admin, body={
            "variant_name": "5 kg Bag", "sku": "RICE-5KG", "unit": "kg", "mrp": 330.0, "price": 280.0,
        })
        assert st == 201
        cls.rice_5kg_vid = v5["variant"]["id"]

        # Create Oil product with inactive variant & another product
        st, p2 = api("POST", "/api/admin/products", token=cls.token_admin, body={
            "name": "Cooking Oil", "category": "Oil", "brand": "Freedom",
            "price": 140.0, "mrp": 155.0, "unit": "litre", "sku": "OIL-1L",
        })
        assert st == 201
        cls.oil_id = p2["product"]["id"]
        cls.oil_1l_vid = p2["product"]["variants"][0]["id"]

        # Set stock in isolated DB for testing
        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE product_variants SET stock=10 WHERE id=?", (cls.rice_1kg_vid,))
        conn.execute("UPDATE product_variants SET stock=5 WHERE id=?", (cls.rice_5kg_vid,))
        conn.execute("UPDATE product_variants SET stock=1 WHERE id=?", (cls.oil_1l_vid,))
        conn.commit()
        conn.close()

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)

    def test_01_variant_cart_and_validation(self):
        api("DELETE", "/api/cart", token=self.token_a)

        # 1. Add default variant (omitting variant_id)
        st, c1 = api("POST", "/api/cart/items", token=self.token_a, body={"product_id": self.rice_id, "quantity": 1})
        self.assertEqual(st, 201, c1)
        self.assertEqual(c1["items"][0]["variant_id"], self.rice_1kg_vid)

        # 2. Add second variant of same product -> separate cart row
        st, c2 = api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.rice_5kg_vid, "quantity": 1
        })
        self.assertEqual(st, 201, c2)
        self.assertEqual(len(c2["items"]), 2)
        self.assertEqual(c2["subtotal"], 340.0)  # 60 + 280

        # 3. Add same variant again -> updates quantity, not duplicate row
        st, c3 = api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.rice_1kg_vid, "quantity": 2
        })
        self.assertEqual(st, 201)
        self.assertEqual(len(c3["items"]), 2)
        self.assertEqual(c3["subtotal"], 460.0)  # 3*60 + 280

        # 4 & 5 & 6. Reject invalid qty, variant of another product, inactive variant, inactive product
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.rice_1kg_vid, "quantity": 0
        })[0], 422)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.oil_1l_vid, "quantity": 1
        })[0], 404)

        api("PATCH", f"/api/admin/products/{self.rice_id}/variants/{self.rice_5kg_vid}/status",
            token=self.token_admin, body={"is_active": False})
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.rice_5kg_vid, "quantity": 1
        })[0], 404)
        api("PATCH", f"/api/admin/products/{self.rice_id}/variants/{self.rice_5kg_vid}/status",
            token=self.token_admin, body={"is_active": True})

        api("DELETE", "/api/cart", token=self.token_a)

    def test_02_checkout_rollback_and_concurrency(self):
        # Multi-item rollback: rice_1kg (stock ok) + oil_1l (stock=1, drop to 0 before checkout)
        api("DELETE", "/api/cart", token=self.token_a)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.rice_1kg_vid, "quantity": 2
        })[0], 201)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.oil_id, "variant_id": self.oil_1l_vid, "quantity": 1
        })[0], 201)

        conn = sqlite3.connect(self.db_path)
        rice_stock_before = conn.execute("SELECT stock FROM product_variants WHERE id=?", (self.rice_1kg_vid,)).fetchone()[0]
        conn.execute("UPDATE product_variants SET stock=0 WHERE id=?", (self.oil_1l_vid,))
        conn.commit()
        conn.close()

        # Checkout fails -> 409, rice_1kg stock NOT deducted
        st, _ = api("POST", "/api/orders/checkout", token=self.token_a, body={
            "address_id": self.addr_a, "payment_method": "COD", "price": 1.0  # client price ignored
        })
        self.assertEqual(st, 409)
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("SELECT stock FROM product_variants WHERE id=?", (self.rice_1kg_vid,)).fetchone()[0], rice_stock_before)
        conn.execute("UPDATE product_variants SET stock=1 WHERE id=?", (self.oil_1l_vid,))
        conn.commit()
        conn.close()

        # Concurrent checkout on oil_1l (stock=1): Alice & Bob both have 1 in cart
        api("DELETE", "/api/cart", token=self.token_a)
        api("DELETE", "/api/cart", token=self.token_b)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.oil_id, "variant_id": self.oil_1l_vid, "quantity": 1
        })[0], 201)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_b, body={
            "product_id": self.oil_id, "variant_id": self.oil_1l_vid, "quantity": 1
        })[0], 201)

        results = []

        def do_co(tok, addr):
            results.append(api("POST", "/api/orders/checkout", token=tok, body={"address_id": addr, "payment_method": "COD"})[0])

        t1 = threading.Thread(target=do_co, args=(self.token_a, self.addr_a))
        t2 = threading.Thread(target=do_co, args=(self.token_b, self.addr_b))
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        self.assertEqual(sorted(results), [201, 409], results)

    def test_03_cancel_reorder_and_razorpay(self):
        api("DELETE", "/api/cart", token=self.token_a)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": self.rice_id, "variant_id": self.rice_5kg_vid, "quantity": 2
        })[0], 201)

        # Razorpay checkout uses DB price (2 * 280 = 560 + 49 delivery = 609)
        st, co = api("POST", "/api/orders/checkout", token=self.token_a, body={
            "address_id": self.addr_a, "payment_method": "RAZORPAY"
        })
        self.assertEqual(st, 201, co)
        oid = co["order"]["id"]
        self.assertEqual(co["order"]["total"], 609.0)
        self.assertEqual(co["order"]["items"][0]["variant_id"], self.rice_5kg_vid)
        self.assertEqual(co["order"]["items"][0]["variant_label"], "5 kg Bag")
        self.assertEqual(co["order"]["items"][0]["sku"], "RICE-5KG")

        st, rp = api("POST", f"/api/payments/razorpay/create/{oid}", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertEqual(rp["amount"], 60900)
        sig = hmac.new(TEST_KEY_SECRET.encode(), f"{rp['razorpay_order_id']}|pay_s3_1".encode(), hashlib.sha256).hexdigest()
        self.assertEqual(api("POST", f"/api/payments/razorpay/verify/{oid}", token=self.token_a, body={
            "razorpay_order_id": rp["razorpay_order_id"], "razorpay_payment_id": "pay_s3_1", "razorpay_signature": sig
        })[0], 200)

        # Cancel paid order -> stock restored once, payment_status=refund_pending
        conn = sqlite3.connect(self.db_path)
        stock_before_cancel = conn.execute("SELECT stock FROM product_variants WHERE id=?", (self.rice_5kg_vid,)).fetchone()[0]
        conn.close()
        st, can = api("POST", f"/api/orders/{oid}/cancel", token=self.token_a, body={"reason": "Test"})
        self.assertEqual(st, 200)
        self.assertEqual(can["order"]["payment_status"], "refund_pending")
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("SELECT stock FROM product_variants WHERE id=?", (self.rice_5kg_vid,)).fetchone()[0], stock_before_cancel + 2)
        conn.close()
        # Repeat cancel -> 409, stock not restored twice
        self.assertEqual(api("POST", f"/api/orders/{oid}/cancel", token=self.token_a)[0], 409)

        # Reorder reuses exact variant (5kg Bag)
        api("DELETE", "/api/cart", token=self.token_a)
        st, re = api("POST", f"/api/orders/{oid}/reorder", token=self.token_a)
        self.assertEqual(st, 201, re)
        self.assertEqual(re["cart"]["items"][0]["variant_id"], self.rice_5kg_vid)

        # Deactivate 5kg variant -> reorder skips it instead of substituting 1kg
        api("DELETE", "/api/cart", token=self.token_a)
        api("PATCH", f"/api/admin/products/{self.rice_id}/variants/{self.rice_5kg_vid}/status",
            token=self.token_admin, body={"is_active": False})
        st, re_skip = api("POST", f"/api/orders/{oid}/reorder", token=self.token_a)
        self.assertEqual(st, 201)
        self.assertEqual(re_skip["added_products"], [])
        self.assertEqual(re_skip["skipped_products"][0]["reason"], "variant_unavailable")


if __name__ == "__main__":
    unittest.main(verbosity=2)
