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
from pathlib import Path

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_om_{os.getpid()}.db")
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
BASE = f"http://127.0.0.1:{PORT}"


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


class OrderManagementTests(unittest.TestCase):
    server = None
    thread = None

    @classmethod
    def setUpClass(cls):
        cls.db_path = TEMP_DB
        for suffix in ("", "-wal", "-shm"):
            p = cls.db_path + suffix
            if os.path.exists(p):
                os.remove(p)
        database.DB_PATH = Path(cls.db_path)
        database.init_db()
        main.reset_rate_limiter()

        config = uvicorn.Config(main.app, host="127.0.0.1", port=PORT, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(50):
            try:
                with urllib.request.urlopen(BASE + "/api/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.1)

        # Register Customer A
        st, _ = api("POST", "/api/auth/register", body={
            "name": "Alice Customer",
            "email": "alice@test.local",
            "password": "Password123!",
            "phone": "9000000001",
        })
        assert st == 201
        st, login_a = api("POST", "/api/auth/login", body={
            "email": "alice@test.local",
            "password": "Password123!",
        })
        assert st == 200
        cls.token_a = login_a["access_token"]
        cls.user_a_id = login_a["user"]["id"]

        # Register Customer B
        st, _ = api("POST", "/api/auth/register", body={
            "name": "Bob Customer",
            "email": "bob@test.local",
            "password": "Password123!",
            "phone": "9000000002",
        })
        assert st == 201
        st, login_b = api("POST", "/api/auth/login", body={
            "email": "bob@test.local",
            "password": "Password123!",
        })
        assert st == 200
        cls.token_b = login_b["access_token"]

        # Register Admin user and promote in isolated test DB
        st, _ = api("POST", "/api/auth/register", body={
            "name": "Admin User",
            "email": "admin@test.local",
            "password": "Password123!",
            "phone": "9000000003",
        })
        assert st == 201
        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE users SET role='admin' WHERE email='admin@test.local'")
        conn.commit()
        conn.close()
        database.init_db()
        st, login_admin = api("POST", "/api/auth/login", body={
            "email": "admin@test.local",
            "password": "Password123!",
        })
        assert st == 200
        cls.token_admin = login_admin["access_token"]

        # Create address for Alice using valid Medak Town serviceability PIN 502110
        st, addr = api("POST", "/api/addresses", token=cls.token_a, body={
            "full_name": "Alice Customer",
            "phone": "9000000001",
            "line1": "10 Main Road",
            "city": "Medak",
            "state": "Telangana",
            "postal_code": "502110",
            "country": "India",
            "is_default": True,
        })
        assert st == 201
        cls.addr_a = addr["address"]["id"]

        # Fetch products
        st, prods = api("GET", "/api/products")
        assert st == 200 and len(prods["products"]) >= 2
        cls.prod1 = prods["products"][0]
        cls.prod2 = prods["products"][1]

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)
        for suffix in ("", "-wal", "-shm"):
            p = cls.db_path + suffix
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def _place_order_for_alice(self, product_id, quantity=1, payment_method="COD"):
        st, _ = api("POST", "/api/cart/items", token=self.token_a, body={
            "product_id": product_id,
            "quantity": quantity,
        })
        self.assertEqual(st, 201)
        st, co = api("POST", "/api/orders/checkout", token=self.token_a, body={
            "address_id": self.addr_a,
            "payment_method": payment_method,
        })
        self.assertEqual(st, 201)
        return co["order"]

    def test_01_order_listing_and_details(self):
        order = self._place_order_for_alice(self.prod1["id"], quantity=1)
        oid = order["id"]

        # Missing auth -> 401
        st, _ = api("GET", "/api/orders")
        self.assertEqual(st, 401)
        st, _ = api("GET", f"/api/orders/{oid}")
        self.assertEqual(st, 401)

        # Alice sees her order
        st, res = api("GET", "/api/orders", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertGreaterEqual(res["total"], 1)
        self.assertTrue(any(o["id"] == oid for o in res["orders"]))

        # Bob cannot see Alice's order in list or detail
        st, res_b = api("GET", "/api/orders", token=self.token_b)
        self.assertEqual(st, 200)
        self.assertFalse(any(o["id"] == oid for o in res_b["orders"]))

        st, _ = api("GET", f"/api/orders/{oid}", token=self.token_b)
        self.assertEqual(st, 404)

        # Invalid order ID -> 404
        st, _ = api("GET", "/api/orders/999999", token=self.token_a)
        self.assertEqual(st, 404)

        # Single order details
        st, det = api("GET", f"/api/orders/{oid}", token=self.token_a)
        self.assertEqual(st, 200)
        o = det["order"]
        self.assertEqual(o["id"], oid)
        self.assertEqual(o["order_status"], "placed")
        self.assertEqual(o["payment_status"], "pending")
        self.assertEqual(len(o["items"]), 1)
        self.assertEqual(o["items"][0]["product_name"], self.prod1["name"])
        self.assertTrue(len(o["tracking"]) >= 1)
        self.assertIn("line1", json.loads(o["address_snapshot"]))

    def test_02_order_cancellation_and_stock_restoration(self):
        # 1. Cancel newly placed COD order
        st, p_before = api("GET", f"/api/products/{self.prod1['id']}")
        stock_before = p_before["product"]["stock"]

        order = self._place_order_for_alice(self.prod1["id"], quantity=2)
        oid = order["id"]

        st, p_after_co = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_after_co["product"]["stock"], stock_before - 2)

        st, cancel_res = api("POST", f"/api/orders/{oid}/cancel", token=self.token_a, body={"reason": "Changed mind"})
        self.assertEqual(st, 200)
        self.assertEqual(cancel_res["order"]["order_status"], "cancelled")

        # Stock restored exactly once
        st, p_after_cancel = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_after_cancel["product"]["stock"], stock_before)

        # 2. Cancel already cancelled order -> 409, stock unchanged
        st, _ = api("POST", f"/api/orders/{oid}/cancel", token=self.token_a, body={"reason": "Retry"})
        self.assertEqual(st, 409)
        st, p_still = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_still["product"]["stock"], stock_before)

        # 3. Cancel another customer's order -> 404
        st, _ = api("POST", f"/api/orders/{oid}/cancel", token=self.token_b, body={"reason": "Hack"})
        self.assertEqual(st, 404)

        # 4. Cancel invalid order ID -> 404
        st, _ = api("POST", "/api/orders/999999/cancel", token=self.token_a, body={"reason": "None"})
        self.assertEqual(st, 404)

        # 5. Cancel eligible paid order -> 200, payment_status becomes refund_pending, stock restored, payment record intact
        paid_order = self._place_order_for_alice(self.prod1["id"], quantity=1, payment_method="RAZORPAY")
        paid_oid = paid_order["id"]
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE orders SET payment_status='paid' WHERE id=?", (paid_oid,))
        conn.execute(
            "INSERT INTO payments(order_id,provider,provider_order_id,provider_payment_id,amount,currency,status,signature_verified) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (paid_oid, "razorpay", "order_test_123", "pay_test_123", paid_order["total"], "INR", "paid", 1)
        )
        conn.commit()
        conn.close()

        st, paid_cancel = api("POST", f"/api/orders/{paid_oid}/cancel", token=self.token_a, body={"reason": "Wrong item"})
        self.assertEqual(st, 200, paid_cancel)
        self.assertEqual(paid_cancel["order"]["order_status"], "cancelled")
        self.assertEqual(paid_cancel["order"]["payment_status"], "refund_pending")
        self.assertNotIn("refunded", paid_cancel["message"].lower())
        self.assertEqual(len(paid_cancel["order"]["payments"]), 1)
        self.assertEqual(paid_cancel["order"]["payments"][0]["amount"], paid_order["total"])
        self.assertEqual(paid_cancel["order"]["payments"][0]["status"], "paid")

        st, p_after_paid_cancel = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_after_paid_cancel["product"]["stock"], stock_before)

        # 5b. Admin cancellation of eligible COD order + repeated cancellation guard
        admin_cod = self._place_order_for_alice(self.prod1["id"], quantity=2, payment_method="COD")
        admin_cod_id = admin_cod["id"]
        st, p_mid = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_mid["product"]["stock"], stock_before - 2)

        st, adm_cancel = api("PUT", f"/api/admin/orders/{admin_cod_id}/tracking", token=self.token_admin, body={
            "status": "cancelled",
            "note": "Cancelled by admin",
        })
        self.assertEqual(st, 200, adm_cancel)
        self.assertEqual(adm_cancel["order"]["order_status"], "cancelled")
        self.assertEqual(adm_cancel["order"]["tracking"][-1]["status"], "cancelled")

        st, p_restored = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_restored["product"]["stock"], stock_before)

        # Repeated admin cancellation -> 409, stock NOT restored again
        st, adm_repeat = api("PUT", f"/api/admin/orders/{admin_cod_id}/tracking", token=self.token_admin, body={
            "status": "cancelled",
            "note": "Repeat cancel",
        })
        self.assertEqual(st, 409, adm_repeat)
        st, p_still_same = api("GET", f"/api/products/{self.prod1['id']}")
        self.assertEqual(p_still_same["product"]["stock"], stock_before)

        # 6. Cancel delivered order -> 409
        deliv_order = self._place_order_for_alice(self.prod1["id"], quantity=1)
        deliv_oid = deliv_order["id"]
        for status in ["confirmed", "processing", "packed", "shipped", "out_for_delivery", "delivered"]:
            st, tr = api("PUT", f"/api/admin/orders/{deliv_oid}/tracking", token=self.token_admin, body={
                "status": status,
                "note": f"Moved to {status}",
            })
            self.assertEqual(st, 200, (status, tr))

        st, _ = api("POST", f"/api/orders/{deliv_oid}/cancel", token=self.token_a, body={"reason": "Too late"})
        self.assertEqual(st, 409)

    def test_03_status_transitions(self):
        order = self._place_order_for_alice(self.prod2["id"], quantity=1)
        oid = order["id"]

        # Customer cannot update tracking -> 403
        st, _ = api("PUT", f"/api/admin/orders/{oid}/tracking", token=self.token_a, body={"status": "confirmed"})
        self.assertEqual(st, 403)

        # Invalid jump placed -> delivered -> 409
        st, _ = api("PUT", f"/api/admin/orders/{oid}/tracking", token=self.token_admin, body={"status": "delivered"})
        self.assertEqual(st, 409)

        # Valid step: placed -> confirmed -> processing -> packed
        for status in ["confirmed", "processing", "packed"]:
            st, res = api("PUT", f"/api/admin/orders/{oid}/tracking", token=self.token_admin, body={
                "status": status,
                "note": f"Status is now {status}",
                "location": "Warehouse",
            })
            self.assertEqual(st, 200, (status, res))
            self.assertEqual(res["order"]["order_status"], status)
            self.assertEqual(res["order"]["payment_status"], "pending")

        # Invalid backwards jump packed -> confirmed -> 409
        st, _ = api("PUT", f"/api/admin/orders/{oid}/tracking", token=self.token_admin, body={"status": "confirmed"})
        self.assertEqual(st, 409)

        # Verify tracking history count (placed + confirmed + processing + packed = 4)
        st, det = api("GET", f"/api/orders/{oid}", token=self.token_a)
        self.assertEqual(st, 200)
        self.assertEqual([t["status"] for t in det["order"]["tracking"]], ["placed", "confirmed", "processing", "packed"])

    def _set_variant_stock(self, product_id, variant_id, target_stock):
        st, det = api("GET", f"/api/products/{product_id}")
        self.assertEqual(st, 200)
        cur = [v for v in det["product"]["variants"] if v["id"] == variant_id][0]["stock"]
        delta = int(target_stock) - int(cur)
        if delta != 0:
            st_adj, adj_res = api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
                "variant_id": variant_id,
                "quantity_change": delta,
                "reason": "Test stock setup",
            })
            self.assertEqual(st_adj, 200, adj_res)

    def test_04_reorder(self):
        # Place an order with prod2
        order = self._place_order_for_alice(self.prod2["id"], quantity=1)
        oid = order["id"]
        orig_price = order["items"][0]["unit_price"]
        var2 = self.prod2["variants"][0]
        vid2 = var2["id"]

        # Update prod2 variant price to verify reorder uses current price
        new_price = round(orig_price + 10.0, 2)
        st, var_res = api("PUT", f"/api/admin/products/{self.prod2['id']}/variants/{vid2}", token=self.token_admin, body={
            "variant_name": var2["variant_name"],
            "sku": var2.get("sku"),
            "unit": var2.get("unit") or "piece",
            "mrp": None,
            "price": new_price,
            "low_stock_threshold": var2.get("low_stock_threshold") or 5,
            "is_default": bool(var2.get("is_default", True)),
            "is_active": True,
        })
        self.assertEqual(st, 200, var_res)
        self._set_variant_stock(self.prod2["id"], vid2, 5)

        # Reorder -> 201, adds to cart at current price, original order unchanged
        st, re = api("POST", f"/api/orders/{oid}/reorder", token=self.token_a, body={})
        self.assertEqual(st, 201, re)
        self.assertIn(self.prod2["name"], re["added_products"])
        self.assertEqual(re["cart"]["items"][0]["price"], new_price)

        st, orig_det = api("GET", f"/api/orders/{oid}", token=self.token_a)
        self.assertEqual(orig_det["order"]["items"][0]["unit_price"], orig_price)

        # Clear cart
        api("DELETE", "/api/cart", token=self.token_a)

        # Insufficient stock (ordered 3, only 2 available) -> skipped clearly, no partial quantity added
        self._set_variant_stock(self.prod2["id"], vid2, 10)
        order_qty3 = self._place_order_for_alice(self.prod2["id"], quantity=3)
        oid_qty3 = order_qty3["id"]

        self._set_variant_stock(self.prod2["id"], vid2, 2)
        st, re_insuff = api("POST", f"/api/orders/{oid_qty3}/reorder", token=self.token_a, body={})
        self.assertEqual(st, 201, re_insuff)
        self.assertEqual(re_insuff["added_products"], [])
        self.assertEqual(len(re_insuff["skipped_products"]), 1)
        self.assertEqual(re_insuff["skipped_products"][0]["reason"], "insufficient_stock")
        self.assertEqual(re_insuff["skipped_products"][0]["requested"], 3)
        self.assertEqual(re_insuff["skipped_products"][0]["available"], 2)
        self.assertEqual(re_insuff["cart"]["items"], [])

        st, orig_qty3_det = api("GET", f"/api/orders/{oid_qty3}", token=self.token_a)
        self.assertEqual(orig_qty3_det["order"]["items"][0]["quantity"], 3)

        # Out of stock (0 stock) -> item skipped clearly
        self._set_variant_stock(self.prod2["id"], vid2, 0)
        st, re_oos = api("POST", f"/api/orders/{oid}/reorder", token=self.token_a, body={})
        self.assertEqual(st, 201)
        self.assertEqual(re_oos["added_products"], [])
        self.assertTrue(len(re_oos.get("skipped_products", [])) == 1)
        self.assertEqual(re_oos["skipped_products"][0]["reason"], "out_of_stock")

        # Unavailable (soft-deleted) product -> skipped clearly
        st, _ = api("DELETE", f"/api/products/{self.prod2['id']}", token=self.token_admin)
        self.assertEqual(st, 200)
        st, re_unavail = api("POST", f"/api/orders/{oid}/reorder", token=self.token_a, body={})
        self.assertEqual(st, 201)
        self.assertEqual(re_unavail["added_products"], [])
        self.assertTrue(len(re_unavail.get("skipped_products", [])) == 1)

        # Another customer's order -> 404
        st, _ = api("POST", f"/api/orders/{oid}/reorder", token=self.token_b, body={})
        self.assertEqual(st, 404)

        # Invalid order ID -> 404
        st, _ = api("POST", "/api/orders/999999/reorder", token=self.token_a, body={})
        self.assertEqual(st, 404)

    def test_05_regression_suite(self):
        # Products
        st, prods = api("GET", "/api/products")
        self.assertEqual(st, 200)
        # Addresses
        st, addrs = api("GET", "/api/addresses", token=self.token_a)
        self.assertEqual(st, 200)
        # Wishlist
        st, _ = api("POST", f"/api/wishlist/{self.prod1['id']}", token=self.token_a)
        st, wl = api("GET", "/api/wishlist", token=self.token_a)
        self.assertEqual(st, 200)
        st, _ = api("DELETE", f"/api/wishlist/{self.prod1['id']}", token=self.token_a)
        self.assertEqual(st, 200)
        # Cart & Checkout
        api("DELETE", "/api/cart", token=self.token_a)
        st, _ = api("POST", "/api/cart/items", token=self.token_a, body={"product_id": self.prod1["id"], "quantity": 1})
        self.assertEqual(st, 201)
        st, co = api("POST", "/api/orders/checkout", token=self.token_a, body={"address_id": self.addr_a, "payment_method": "COD"})
        self.assertEqual(st, 201)


if __name__ == "__main__":
    unittest.main(verbosity=2)
