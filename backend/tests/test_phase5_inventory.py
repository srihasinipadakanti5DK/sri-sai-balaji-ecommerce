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


BASE = "http://127.0.0.1:8010"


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


class Phase5InventoryTests(unittest.TestCase):
    server = None
    thread = None

    @classmethod
    def setUpClass(cls):
        cls.db_path = os.getenv("SHOPEASE_DB_PATH")
        assert cls.db_path and "shopease.db" not in cls.db_path.lower()
        config = uvicorn.Config(main.app, host="127.0.0.1", port=8010, log_level="warning")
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
            ("Customer", "cust@p5.local"),
            ("Admin", "admin@p5.local"),
        ]:
            assert api("POST", "/api/auth/register", body={
                "name": name, "email": email, "password": "Password123!", "phone": "9000000000"
            })[0] == 201

        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE users SET role='admin' WHERE email='admin@p5.local'")
        conn.commit()
        conn.close()

        cls.token_cust = api("POST", "/api/auth/login", body={"email": "cust@p5.local", "password": "Password123!"})[1]["access_token"]
        cls.token_admin = api("POST", "/api/auth/login", body={"email": "admin@p5.local", "password": "Password123!"})[1]["access_token"]
        cls.addr_cust = api("POST", "/api/addresses", token=cls.token_cust, body={
            "full_name": "Customer", "phone": "9000000001", "line1": "Medak",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True,
        })[1]["address"]["id"]

        # Create Rice & Oil products
        st, p1 = api("POST", "/api/admin/products", token=cls.token_admin, body={
            "name": "Sona Masoori Rice", "category": "Rice", "brand": "Balaji",
            "price": 60.0, "mrp": 70.0, "unit": "kg", "sku": "RICE-1KG-P5",
        })
        assert st == 201
        cls.rice_id = p1["product"]["id"]
        cls.rice_vid = p1["product"]["variants"][0]["id"]

        st, p2 = api("POST", "/api/admin/products", token=cls.token_admin, body={
            "name": "Cooking Oil", "category": "Oil", "brand": "Freedom",
            "price": 140.0, "mrp": 150.0, "unit": "litre", "sku": "OIL-1L-P5",
        })
        assert st == 201
        cls.oil_id = p2["product"]["id"]
        cls.oil_vid = p2["product"]["variants"][0]["id"]

        # Create inactive variant
        st, v_inact = api("POST", f"/api/admin/products/{cls.oil_id}/variants", token=cls.token_admin, body={
            "variant_name": "500 ml Inactive", "sku": "OIL-500-INACT", "unit": "ml",
            "price": 75.0, "is_active": False,
        })
        assert st == 201
        cls.inact_vid = v_inact["variant"]["id"]

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)

    def test_01_restock_adjust_threshold_and_low_stock(self):
        # Non-admin blocked -> 403
        self.assertEqual(api("POST", "/api/admin/inventory/restock", token=self.token_cust, body={
            "variant_id": self.rice_vid, "quantity": 10, "reason": "Hack"
        })[0], 403)

        # Restock rice_vid by 10 -> 0 -> 10
        st, rs = api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity": 10, "reason": "Supplier delivery",
            "supplier_reference": "SUP-001", "notes": "Morning batch"
        })
        self.assertEqual(st, 200, rs)
        self.assertEqual((rs["stock_before"], rs["stock_after"]), (0, 10))

        # Restock oil_vid by 3 -> 0 -> 3 (<= default threshold 5)
        st, rs2 = api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": self.oil_vid, "quantity": 3, "reason": "Initial stock"
        })
        self.assertEqual(st, 200)

        # Adjust positive (+2) and negative (-1)
        st, adj1 = api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity_change": 2, "reason": "Audit found 2 extra"
        })
        self.assertEqual(st, 200)
        self.assertEqual((adj1["stock_before"], adj1["stock_after"]), (10, 12))

        st, adj2 = api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity_change": -2, "reason": "Damaged bag"
        })
        self.assertEqual(st, 200)
        self.assertEqual((adj2["stock_before"], adj2["stock_after"]), (12, 10))

        # Negative resulting stock rejected -> 409
        self.assertEqual(api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity_change": -99, "reason": "Too much"
        })[0], 409)

        # Threshold update preserves stock; threshold 0 works; negative threshold rejected
        st, vupd = api("PUT", f"/api/admin/products/{self.oil_id}/variants/{self.oil_vid}", token=self.token_admin, body={
            "variant_name": "Standard", "sku": "OIL-1L-P5", "unit": "litre",
            "mrp": 150.0, "price": 140.0, "low_stock_threshold": 0, "is_default": True, "is_active": True
        })
        self.assertEqual(st, 200)
        self.assertEqual(vupd["variant"]["stock"], 3)
        self.assertEqual(vupd["variant"]["low_stock_threshold"], 0)

        self.assertEqual(api("PUT", f"/api/admin/products/{self.oil_id}/variants/{self.oil_vid}", token=self.token_admin, body={
            "variant_name": "Standard", "sku": "OIL-1L-P5", "unit": "litre",
            "price": 140.0, "low_stock_threshold": -1, "is_default": True, "is_active": True
        })[0], 422)

        # Low stock check: oil_vid has stock=3, threshold=0 -> NOT in low stock; set threshold=5 -> appears in approaching_low_stock
        st, ls1 = api("GET", "/api/admin/inventory/low-stock", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertFalse(any(v["variant_id"] == self.oil_vid for v in ls1["approaching_low_stock"]))

        api("PUT", f"/api/admin/products/{self.oil_id}/variants/{self.oil_vid}", token=self.token_admin, body={
            "variant_name": "Standard", "sku": "OIL-1L-P5", "unit": "litre",
            "mrp": 150.0, "price": 140.0, "low_stock_threshold": 5, "is_default": True, "is_active": True
        })
        st, ls2 = api("GET", "/api/admin/inventory/low-stock", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertTrue(any(v["variant_id"] == self.oil_vid for v in ls2["approaching_low_stock"]))

    def test_02_in_store_sale_idempotency_rollback_and_return(self):
        # Ensure rice_vid has 10 and oil_vid has 3
        st, sale = api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-001",
            "payment_method": "CASH",
            "customer_name": "Walk-in Customer",
            "items": [
                {"variant_id": self.rice_vid, "product_id": self.rice_id, "quantity": 3},
                {"variant_id": self.oil_vid, "product_id": self.oil_id, "quantity": 1},
            ],
        })
        self.assertEqual(st, 201, sale)
        self.assertFalse(sale["already_recorded"])
        self.assertEqual(sale["sale"]["total_amount"], 320.0)  # 3*60 + 1*140

        # Duplicate identical sale_reference -> does not deduct twice
        st, dup = api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-001",
            "payment_method": "CASH",
            "customer_name": "Walk-in Customer",
            "items": [
                {"variant_id": self.rice_vid, "product_id": self.rice_id, "quantity": 3},
                {"variant_id": self.oil_vid, "product_id": self.oil_id, "quantity": 1},
            ],
        })
        self.assertEqual(st, 201)
        self.assertTrue(dup["already_recorded"])

        # Reused sale_reference with different contents -> 409
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-001",
            "payment_method": "UPI",
            "items": [{"variant_id": self.rice_vid, "quantity": 1}],
        })[0], 409)

        # Invalid product/variant relationship -> 404
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-BAD-REL",
            "payment_method": "CASH",
            "items": [{"variant_id": self.rice_vid, "product_id": self.oil_id, "quantity": 1}],
        })[0], 404)

        # Inactive variant rejected -> 409
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-INACT",
            "payment_method": "CASH",
            "items": [{"variant_id": self.inact_vid, "quantity": 1}],
        })[0], 409)

        # Multi-item rollback: rice_vid (7 left) ok, oil_vid (2 left) insufficient (5) -> 409, rice_vid stays 7
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-ROLLBACK",
            "payment_method": "CARD",
            "items": [
                {"variant_id": self.rice_vid, "quantity": 2},
                {"variant_id": self.oil_vid, "quantity": 5},
            ],
        })[0], 409)
        rice_now = api("GET", f"/api/products/{self.rice_id}")[1]["product"]["stock"]
        self.assertEqual(rice_now, 7)

        # Return: unsellable rejected (409), sellable accepted (200), duplicate return_reference rejected (409)
        self.assertEqual(api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity": 1, "reason": "Torn bag",
            "return_reference": "RET-BAD", "source_type": "in_store_sale",
            "source_reference": "POS-001", "is_sellable": False,
        })[0], 409)

        st, ret = api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity": 1, "reason": "Unopened pack",
            "return_reference": "RET-001", "source_type": "in_store_sale",
            "source_reference": "POS-001", "is_sellable": True,
        })
        self.assertEqual(st, 200, ret)
        self.assertEqual((ret["stock_before"], ret["stock_after"]), (7, 8))

        self.assertEqual(api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": self.rice_vid, "quantity": 1, "reason": "Duplicate",
            "return_reference": "RET-001", "source_type": "in_store_sale",
            "source_reference": "POS-001", "is_sellable": True,
        })[0], 409)

    def test_03_online_movements_concurrency_and_history(self):
        # Online checkout -> online_sale movement; cancel -> online_cancellation once
        api("DELETE", "/api/cart", token=self.token_cust)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_cust, body={
            "product_id": self.rice_id, "variant_id": self.rice_vid, "quantity": 2
        })[0], 201)
        st, co = api("POST", "/api/orders/checkout", token=self.token_cust, body={
            "address_id": self.addr_cust, "payment_method": "COD"
        })
        self.assertEqual(st, 201)
        oid = co["order"]["id"]
        onum = co["order"]["order_number"]

        st, mv_sale = api("GET", f"/api/admin/inventory/movements?variant_id={self.rice_vid}&movement_type=online_sale", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertTrue(any(m["reference_id"] == onum and m["quantity_change"] == -2 for m in mv_sale["movements"]))

        # Cancel once -> online_cancellation (+2); repeat cancel -> 409, no second movement
        self.assertEqual(api("POST", f"/api/orders/{oid}/cancel", token=self.token_cust)[0], 200)
        self.assertEqual(api("POST", f"/api/orders/{oid}/cancel", token=self.token_cust)[0], 409)

        st, mv_can = api("GET", f"/api/admin/inventory/movements?variant_id={self.rice_vid}&movement_type=online_cancellation", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(sum(1 for m in mv_can["movements"] if m["reference_id"] == onum), 1)

        # Concurrent online checkout vs physical counter sale for the last 1 unit of oil_vid (currently 2 left -> sell 1 first)
        api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
            "variant_id": self.oil_vid, "quantity_change": -1, "reason": "Leave 1 unit for race test"
        })
        api("DELETE", "/api/cart", token=self.token_cust)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_cust, body={
            "product_id": self.oil_id, "variant_id": self.oil_vid, "quantity": 1
        })[0], 201)

        race_results = []

        def online_buy():
            race_results.append(("online", api("POST", "/api/orders/checkout", token=self.token_cust, body={
                "address_id": self.addr_cust, "payment_method": "COD"
            })[0]))

        def counter_buy():
            race_results.append(("counter", api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
                "sale_reference": "POS-RACE-1", "payment_method": "CASH",
                "items": [{"variant_id": self.oil_vid, "quantity": 1}],
            })[0]))

        t1 = threading.Thread(target=online_buy)
        t2 = threading.Thread(target=counter_buy)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        statuses = sorted(r[1] for r in race_results)
        self.assertEqual(statuses, [201, 409], race_results)

        # Movement pagination & FK check
        st, page = api("GET", "/api/admin/inventory/movements?limit=3&offset=0", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(len(page["movements"]), 3)
        self.assertGreaterEqual(page["total"], 5)

        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
