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


BASE = "http://127.0.0.1:8011"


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


class Phase5IntegrationTests(unittest.TestCase):
    server = None
    thread = None

    @classmethod
    def setUpClass(cls):
        cls.db_path = os.getenv("SHOPEASE_DB_PATH")
        assert cls.db_path and "shopease.db" not in cls.db_path.lower()
        config = uvicorn.Config(main.app, host="127.0.0.1", port=8011, log_level="warning")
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
            ("Customer User", "cust@p5c.local"),
            ("Admin User", "admin@p5c.local"),
        ]:
            assert api("POST", "/api/auth/register", body={
                "name": name, "email": email, "password": "Password123!", "phone": "9000000000"
            })[0] == 201

        conn = sqlite3.connect(cls.db_path)
        conn.execute("UPDATE users SET role='admin' WHERE email='admin@p5c.local'")
        conn.commit()
        conn.close()

        cls.token_cust = api("POST", "/api/auth/login", body={"email": "cust@p5c.local", "password": "Password123!"})[1]["access_token"]
        cls.token_admin = api("POST", "/api/auth/login", body={"email": "admin@p5c.local", "password": "Password123!"})[1]["access_token"]
        cls.addr_cust = api("POST", "/api/addresses", token=cls.token_cust, body={
            "full_name": "Customer User", "phone": "9000000001", "line1": "Medak Main Road",
            "city": "Medak", "state": "Telangana", "postal_code": "502110", "is_default": True,
        })[1]["address"]["id"]

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.should_exit = True
        if cls.thread is not None:
            cls.thread.join(timeout=5)

    def test_01_auth_and_validation_across_inventory_endpoints(self):
        # Missing auth -> 401; Customer -> 403
        for method, path, body in [
            ("POST", "/api/admin/inventory/in-store-sale", {"sale_reference": "X", "payment_method": "CASH", "items": [{"variant_id": 1, "quantity": 1}]}),
            ("POST", "/api/admin/inventory/restock", {"variant_id": 1, "quantity": 1, "reason": "Test"}),
            ("POST", "/api/admin/inventory/adjust", {"variant_id": 1, "quantity_change": 1, "reason": "Test"}),
            ("POST", "/api/admin/inventory/return", {"variant_id": 1, "quantity": 1, "reason": "Test", "return_reference": "R1", "source_type": "in_store_sale", "source_reference": "S1", "is_sellable": True}),
            ("GET", "/api/admin/inventory/movements", None),
            ("GET", "/api/admin/inventory/low-stock", None),
            ("GET", "/api/admin/dashboard", None),
        ]:
            self.assertEqual(api(method, path, body=body)[0], 401, path)
            self.assertEqual(api(method, path, token=self.token_cust, body=body)[0], 403, path)

        # Validation errors -> 422
        self.assertEqual(api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": 1, "quantity": 0, "reason": "Zero"
        })[0], 422)
        self.assertEqual(api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
            "variant_id": 1, "quantity_change": 0, "reason": "Zero"
        })[0], 422)
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "EMPTY", "payment_method": "CASH", "items": []
        })[0], 422)

    def test_02_end_to_end_stock_calculation_workflow(self):
        # 1. Create product + variant with 1 initial unit (via restock +1 so movements match 1 + 20 - 2 - 3 - 1 + 1 = 16)
        st, prod = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Toor Dal", "category": "Pulses", "brand": "Balaji",
            "price": 120.0, "mrp": 135.0, "unit": "kg", "sku": "DAL-1KG",
        })
        self.assertEqual(st, 201)
        pid = prod["product"]["id"]
        vid = prod["product"]["variants"][0]["id"]

        st, r0 = api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": vid, "quantity": 1, "reason": "Opening stock"
        })
        self.assertEqual(st, 200)
        self.assertEqual((r0["stock_before"], r0["stock_after"]), (0, 1))

        # 2. Restock 20 units -> 1 + 20 = 21
        st, r1 = api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": vid, "quantity": 20, "reason": "Main supplier delivery", "supplier_reference": "SUP-DAL-1"
        })
        self.assertEqual(st, 200)
        self.assertEqual((r1["stock_before"], r1["stock_after"]), (1, 21))

        # 3. Customer completes online checkout for 2 units -> 21 - 2 = 19
        api("DELETE", "/api/cart", token=self.token_cust)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_cust, body={
            "product_id": pid, "variant_id": vid, "quantity": 2
        })[0], 201)
        st, co = api("POST", "/api/orders/checkout", token=self.token_cust, body={
            "address_id": self.addr_cust, "payment_method": "COD"
        })
        self.assertEqual(st, 201)
        order_number = co["order"]["order_number"]

        # 4. Physical counter sale for 3 units -> 19 - 3 = 16
        st, pos = api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-E2E-1",
            "payment_method": "UPI",
            "items": [{"variant_id": vid, "product_id": pid, "quantity": 3}],
        })
        self.assertEqual(st, 201)
        self.assertEqual(pos["sale"]["total_amount"], 360.0)

        # 5. Adjust stock by -1 for damaged goods -> 16 - 1 = 15
        st, adj = api("POST", "/api/admin/inventory/adjust", token=self.token_admin, body={
            "variant_id": vid, "quantity_change": -1, "reason": "Damaged packet"
        })
        self.assertEqual(st, 200)
        self.assertEqual((adj["stock_before"], adj["stock_after"]), (16, 15))

        # 6. Record sellable return of 1 unit from POS-E2E-1 -> 15 + 1 = 16
        st, ret = api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": vid, "quantity": 1, "reason": "Customer returned sealed packet",
            "return_reference": "RET-E2E-1", "source_type": "in_store_sale",
            "source_reference": "POS-E2E-1", "is_sellable": True,
        })
        self.assertEqual(st, 200)
        self.assertEqual((ret["stock_before"], ret["stock_after"]), (15, 16))

        # 7. Verify movement history (all 6 movements in reverse chronological order)
        st, mvs = api("GET", f"/api/admin/inventory/movements?variant_id={vid}", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(mvs["total"], 6)
        chrono = list(reversed(mvs["movements"]))
        expected_steps = [
            ("restock", 1, 0, 1),
            ("restock", 20, 1, 21),
            ("online_sale", -2, 21, 19),
            ("in_store_sale", -3, 19, 16),
            ("adjustment", -1, 16, 15),
            ("return", 1, 15, 16),
        ]
        for row, exp in zip(chrono, expected_steps):
            self.assertEqual((row["movement_type"], row["quantity_change"], row["stock_before"], row["stock_after"]), exp)
        self.assertEqual(chrono[2]["reference_id"], order_number)

        # 8. Set threshold to 20 -> variant appears in low-stock & dashboard
        api("PUT", f"/api/admin/products/{pid}/variants/{vid}", token=self.token_admin, body={
            "variant_name": "Standard", "sku": "DAL-1KG", "unit": "kg",
            "mrp": 135.0, "price": 120.0, "low_stock_threshold": 20, "is_default": True, "is_active": True
        })
        st, ls = api("GET", "/api/admin/inventory/low-stock", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertTrue(any(x["variant_id"] == vid and x["stock"] == 16 for x in ls["approaching_low_stock"]))

        st, dash = api("GET", "/api/admin/dashboard", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertTrue(any(x["variant_id"] == vid and x["stock"] == 16 for x in dash["low_stock_products"]))

    def test_03_concurrent_idempotency_and_unique_return_index(self):
        # Create product with 10 units
        st, prod = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Sugar", "category": "Staples", "brand": "Balaji",
            "price": 45.0, "unit": "kg", "sku": "SUGAR-1KG",
        })
        self.assertEqual(st, 201)
        pid = prod["product"]["id"]
        vid = prod["product"]["variants"][0]["id"]
        self.assertEqual(api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": vid, "quantity": 10, "reason": "Initial"
        })[0], 200)

        # Parallel identical in-store-sale requests with same sale_reference
        sale_payload = {
            "sale_reference": "POS-CONC-1",
            "payment_method": "CASH",
            "customer_name": "Walk-in",
            "items": [{"variant_id": vid, "product_id": pid, "quantity": 3}],
        }
        sale_results = []

        def run_sale():
            sale_results.append(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body=sale_payload))

        t1 = threading.Thread(target=run_sale)
        t2 = threading.Thread(target=run_sale)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual([r[0] for r in sale_results], [201, 201], sale_results)
        self.assertEqual(sorted(r[1]["already_recorded"] for r in sale_results), [False, True])
        # Stock deducted only once: 10 - 3 = 7
        self.assertEqual(api("GET", f"/api/products/{pid}")[1]["product"]["stock"], 7)

        # Different contents with same sale_reference -> 409
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-CONC-1",
            "payment_method": "UPI",
            "items": [{"variant_id": vid, "product_id": pid, "quantity": 2}],
        })[0], 409)

        # Parallel identical return requests with same return_reference
        ret_payload = {
            "variant_id": vid, "quantity": 1, "reason": "Return 1",
            "return_reference": "RET-CONC-1", "source_type": "in_store_sale",
            "source_reference": "POS-CONC-1", "is_sellable": True,
        }
        ret_results = []

        def run_ret():
            ret_results.append(api("POST", "/api/admin/inventory/return", token=self.token_admin, body=ret_payload)[0])

        rt1 = threading.Thread(target=run_ret)
        rt2 = threading.Thread(target=run_ret)
        rt1.start()
        rt2.start()
        rt1.join()
        rt2.join()

        self.assertEqual(sorted(ret_results), [200, 409], ret_results)
        # Stock added only once: 7 + 1 = 8
        self.assertEqual(api("GET", f"/api/products/{pid}")[1]["product"]["stock"], 8)

        # Verify DB-level partial unique index exists & blocks direct duplicate insert
        conn = sqlite3.connect(self.db_path)
        idx = conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='idx_stock_movements_return_ref'").fetchone()
        self.assertIsNotNone(idx)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO stock_movements(product_id,variant_id,movement_type,quantity_change,stock_before,stock_after,reason,reference_id)
                VALUES(?,?,?,?,?,?,?,?)
            """, (pid, vid, "return", 1, 8, 9, "Bypass test", "RET-CONC-1"))
        conn.close()

    def test_04_structured_source_reference_and_wildcard_safety(self):
        # Create product with 10 units
        st, prod = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Jaggery", "category": "Staples", "brand": "Balaji",
            "price": 55.0, "unit": "kg", "sku": "JAG-1KG",
        })
        self.assertEqual(st, 201)
        pid = prod["product"]["id"]
        vid = prod["product"]["variants"][0]["id"]
        self.assertEqual(api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": vid, "quantity": 10, "reason": "Initial"
        })[0], 200)

        # Two in-store sales: one with % and _ in reference, one that would match a LIKE wildcard
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-100%_A",
            "payment_method": "CASH",
            "items": [{"variant_id": vid, "product_id": pid, "quantity": 2}],
        })[0], 201)
        self.assertEqual(api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-100XYA",
            "payment_method": "CASH",
            "items": [{"variant_id": vid, "product_id": pid, "quantity": 2}],
        })[0], 201)

        # Return 1 + 1 cumulatively from POS-100%_A, then 1 more exceeds (409)
        st, r1 = api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": vid, "quantity": 1, "reason": "First return",
            "return_reference": "RET-WC-1", "source_type": "in_store_sale",
            "source_reference": "POS-100%_A", "is_sellable": True,
        })
        self.assertEqual(st, 200, r1)

        # POS-100XYA must still allow returning 2 (unaffected by POS-100%_A return!)
        st, r_other = api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": vid, "quantity": 2, "reason": "Exact match check",
            "return_reference": "RET-WC-2", "source_type": "in_store_sale",
            "source_reference": "POS-100XYA", "is_sellable": True,
        })
        self.assertEqual(st, 200, r_other)

        # Second return of 1 from POS-100%_A succeeds (total 2 of 2)
        self.assertEqual(api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": vid, "quantity": 1, "reason": "Second return",
            "return_reference": "RET-WC-3", "source_type": "in_store_sale",
            "source_reference": "POS-100%_A", "is_sellable": True,
        })[0], 200)

        # Exceeding sold quantity (3rd unit on POS-100%_A) -> 409
        self.assertEqual(api("POST", "/api/admin/inventory/return", token=self.token_admin, body={
            "variant_id": vid, "quantity": 1, "reason": "Exceeds",
            "return_reference": "RET-WC-4", "source_type": "in_store_sale",
            "source_reference": "POS-100%_A", "is_sellable": True,
        })[0], 409)

        # Verify structured columns in movements API
        st, mvs = api("GET", f"/api/admin/inventory/movements?variant_id={vid}&movement_type=return", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(mvs["total"], 3)
        self.assertTrue(any(m["source_type"] == "in_store_sale" and m["source_reference"] == "POS-100%_A" for m in mvs["movements"]))

    def test_05_legacy_null_variant_cancel_duplicate_sale_variant_and_date_filters(self):
        # 1. Legacy order cancellation with variant_id IS NULL
        st, prod = api("POST", "/api/admin/products", token=self.token_admin, body={
            "name": "Legacy Test Spice", "category": "Spices", "brand": "Balaji",
            "price": 30.0, "unit": "packet", "sku": "SPICE-LEG-1",
        })
        self.assertEqual(st, 201)
        pid = prod["product"]["id"]
        vid = prod["product"]["variants"][0]["id"]
        self.assertEqual(api("POST", "/api/admin/inventory/restock", token=self.token_admin, body={
            "variant_id": vid, "quantity": 10, "reason": "Initial"
        })[0], 200)

        api("DELETE", "/api/cart", token=self.token_cust)
        self.assertEqual(api("POST", "/api/cart/items", token=self.token_cust, body={
            "product_id": pid, "variant_id": vid, "quantity": 2
        })[0], 201)
        st, co = api("POST", "/api/orders/checkout", token=self.token_cust, body={
            "address_id": self.addr_cust, "payment_method": "COD"
        })
        self.assertEqual(st, 201)
        oid = co["order"]["id"]
        onum = co["order"]["order_number"]

        # Simulate historical order_item with variant_id = NULL
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE order_items SET variant_id=NULL WHERE order_id=?", (oid,))
        conn.commit()
        conn.close()

        # Cancel once -> restores default variant stock 8 -> 10 & logs online_cancellation
        self.assertEqual(api("POST", f"/api/orders/{oid}/cancel", token=self.token_cust)[0], 200)
        self.assertEqual(api("GET", f"/api/products/{pid}")[1]["product"]["stock"], 10)
        # Repeat cancel -> 409, stock stays 10
        self.assertEqual(api("POST", f"/api/orders/{oid}/cancel", token=self.token_cust)[0], 409)
        self.assertEqual(api("GET", f"/api/products/{pid}")[1]["product"]["stock"], 10)

        st, mv_can = api("GET", f"/api/admin/inventory/movements?variant_id={vid}&movement_type=online_cancellation", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(sum(1 for m in mv_can["movements"] if m["reference_id"] == onum), 1)

        # 2. Physical sale duplicate variant_id in same request -> 422, nothing recorded
        st_dup, _ = api("POST", "/api/admin/inventory/in-store-sale", token=self.token_admin, body={
            "sale_reference": "POS-DUP-VAR-422",
            "payment_method": "CASH",
            "items": [
                {"variant_id": vid, "quantity": 1},
                {"variant_id": vid, "quantity": 2},
            ],
        })
        self.assertEqual(st_dup, 422)
        self.assertEqual(api("GET", f"/api/products/{pid}")[1]["product"]["stock"], 10)
        conn = sqlite3.connect(self.db_path)
        self.assertIsNone(conn.execute("SELECT id FROM in_store_sales WHERE sale_reference='POS-DUP-VAR-422'").fetchone())
        conn.close()

        # 3. Movement history date_from and date_to filters
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE stock_movements SET created_at='2026-12-01 10:00:00' WHERE variant_id=? AND movement_type='restock'", (vid,))
        conn.execute("UPDATE stock_movements SET created_at='2026-12-05 10:00:00' WHERE variant_id=? AND movement_type='online_sale'", (vid,))
        conn.execute("UPDATE stock_movements SET created_at='2026-12-08 10:00:00' WHERE variant_id=? AND movement_type='online_cancellation'", (vid,))
        conn.commit()
        conn.close()

        # date_from only (boundary inclusive)
        st, f1 = api("GET", f"/api/admin/inventory/movements?variant_id={vid}&date_from=2026-12-05%2010:00:00", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(f1["total"], 2)

        # date_to only (boundary inclusive)
        st, f2 = api("GET", f"/api/admin/inventory/movements?variant_id={vid}&date_to=2026-12-05%2010:00:00", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(f2["total"], 2)

        # Both date_from and date_to together
        st, f3 = api("GET", f"/api/admin/inventory/movements?variant_id={vid}&date_from=2026-12-02%2000:00:00&date_to=2026-12-06%2000:00:00", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(f3["total"], 1)
        self.assertEqual(f3["movements"][0]["movement_type"], "online_sale")

        # Non-matching / invalid date range returns 200 with 0 records
        st, f4 = api("GET", f"/api/admin/inventory/movements?variant_id={vid}&date_from=2099-01-01&date_to=2099-01-02", token=self.token_admin)
        self.assertEqual(st, 200)
        self.assertEqual(f4["total"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
