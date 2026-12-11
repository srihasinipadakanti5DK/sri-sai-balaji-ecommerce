import datetime as dt
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step8_4_{os.getpid()}.db")
os.environ["SHOPEASE_ENV"] = "test"
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

import database  # noqa: E402
import db_adapter  # noqa: E402
import main  # noqa: E402
import notifications  # noqa: E402

database.DB_PATH = Path(TEMP_DB)


class _SpyPGCursor:
    def __init__(self, conn, sql_text, params):
        self._conn = conn
        self._sql = sql_text
        self._params = params
        self.rowcount = 1
        self.lastrowid = None

    def fetchone(self):
        upper = self._sql.upper()
        if "ON CONFLICT DO NOTHING" in upper and self._conn.simulate_conflict:
            return None
        if "RETURNING" in upper:
            return {"id": 91}
        if "SELECT 1" in upper:
            return {"?column?": 1}
        return None

    def fetchall(self):
        if "FROM PRODUCT_VARIANTS" in self._sql.upper():
            ids = list(self._params[0]) if self._params else []
            return [{"id": vid, "product_id": 1, "stock": 10} for vid in ids]
        return []


class _SpyPGConn:
    def __init__(self, simulate_conflict=False):
        self.calls = []
        self.simulate_conflict = simulate_conflict
        self.committed = 0
        self.rolled_back = 0
        self.closed = False

    def cursor(self):
        conn_ref = self

        class _C:
            def execute(self, sql, params=()):
                conn_ref.calls.append((sql, tuple(params)))
                self._inner = _SpyPGCursor(conn_ref, sql, params)

            def fetchone(self):
                return self._inner.fetchone()

            def fetchall(self):
                return self._inner.fetchall()

            @property
            def rowcount(self):
                return self._inner.rowcount

            @property
            def lastrowid(self):
                return None

        return _C()

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def close(self):
        self.closed = True


class Step84SQLCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(TEMP_DB):
            os.remove(TEMP_DB)
        database.DB_PATH = Path(TEMP_DB)
        database.init_db()

    @classmethod
    def tearDownClass(cls):
        database.close_db_pool()
        for suffix in ("", "-wal", "-shm"):
            p = TEMP_DB + suffix
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def test_01_conflict_handling_sqlite_and_mocked_pg(self):
        cat_name = f"Dals & Pulses {os.getpid()}"
        with database.get_connection() as conn:
            first_id = db_adapter.insert_on_conflict_nothing_returning_id(
                conn,
                "INSERT INTO categories(name) VALUES(?) ON CONFLICT DO NOTHING",
                (cat_name,),
            )
            dup_id = db_adapter.insert_on_conflict_nothing_returning_id(
                conn,
                "INSERT INTO categories(name) VALUES(?) ON CONFLICT DO NOTHING",
                (cat_name.lower(),),
            )
            self.assertIsNotNone(first_id)
            self.assertIsNone(dup_id)
            conn.commit()

        pg_insert = _SpyPGConn(simulate_conflict=False)
        pg_wrapped = db_adapter.DBConnection(pg_insert, "postgresql")
        inserted_pg_id = db_adapter.insert_on_conflict_nothing_returning_id(
            pg_wrapped,
            "INSERT INTO notification_outbox(idempotency_key) VALUES(?) ON CONFLICT DO NOTHING",
            ("key-1",),
        )
        self.assertEqual(inserted_pg_id, 91)
        self.assertIn("RETURNING id", pg_insert.calls[-1][0])

        pg_conflict = _SpyPGConn(simulate_conflict=True)
        pg_wrapped_dup = db_adapter.DBConnection(pg_conflict, "postgresql")
        dup_pg_id = db_adapter.insert_on_conflict_nothing_returning_id(
            pg_wrapped_dup,
            "INSERT INTO notification_outbox(idempotency_key) VALUES(?) ON CONFLICT DO NOTHING",
            ("key-1",),
        )
        self.assertIsNone(dup_pg_id)

    def test_02_notifications_idempotent_in_app_and_skip_locked_outbox(self):
        email = f"step84_n_{os.getpid()}@example.com"
        with database.get_connection() as conn:
            uid = db_adapter.insert_returning_id(
                conn,
                "INSERT INTO users(name, email, password_hash, role) VALUES(?,?,?,?)",
                ("Notif Test", email, "hash", "customer"),
            )
            nid1 = notifications.enqueue_notification(
                conn,
                user_id=uid,
                notification_type="order_placed",
                title="Order Placed",
                message="Placed #1",
                idempotency_key=f"s84:{os.getpid()}:1",
                channels=[],
                essential=True,
            )
            nid2 = notifications.enqueue_notification(
                conn,
                user_id=uid,
                notification_type="order_placed",
                title="Order Placed",
                message="Placed #1",
                idempotency_key=f"s84:{os.getpid()}:1",
                channels=[],
                essential=True,
            )
            self.assertIsNotNone(nid1)
            self.assertEqual(nid1, nid2)
            logs = conn.execute(
                "SELECT COUNT(*) AS cnt FROM notification_delivery_logs WHERE notification_id=?",
                (nid1,),
            ).fetchone()["cnt"]
            self.assertEqual(int(logs), 1)
            conn.commit()

        # Verify PostgreSQL outbox claim emits FOR UPDATE SKIP LOCKED
        spy = _SpyPGConn()
        pg_conn = db_adapter.DBConnection(spy, "postgresql")
        with patch.object(notifications, "get_connection", return_value=pg_conn):
            notifications.process_notification_outbox(limit=5)
        self.assertTrue(any("FOR UPDATE SKIP LOCKED" in sql for sql, _ in spy.calls))

    def test_03_dialect_helpers_order_dates_and_normalization(self):
        self.assertEqual(db_adapter.ci_order_by("area_name", "ASC", "sqlite"), "area_name COLLATE NOCASE ASC")
        self.assertEqual(db_adapter.ci_order_by("area_name", "asc", "postgresql"), "LOWER(area_name) ASC, area_name ASC")
        with self.assertRaises(ValueError):
            db_adapter.ci_order_by("name", "INVALID", "postgresql")

        self.assertEqual(
            db_adapter.ist_timestamp_expr("created_at", "sqlite"),
            "datetime(created_at, '+5 hours', '+30 minutes')",
        )
        self.assertEqual(
            db_adapter.ist_timestamp_expr("created_at", "postgresql"),
            "((created_at)::timestamptz AT TIME ZONE 'Asia/Kolkata')::timestamp",
        )
        self.assertEqual(db_adapter.timestamp_param_expr("sqlite"), "?")
        self.assertEqual(db_adapter.timestamp_param_expr("postgresql"), "(%s)::timestamp")
        self.assertEqual(db_adapter.date_param_expr("sqlite"), "date(?)")
        self.assertEqual(db_adapter.date_param_expr("postgresql"), "(%s)::date")

        self.assertEqual(main._norm_day_str(dt.date(2026, 12, 10)), "2026-12-10")
        self.assertEqual(main._norm_day_str("2026-12-10"), "2026-12-10")

    def test_04_loyalty_expiry_and_case_insensitive_search_sort_sqlite(self):
        with database.get_connection() as conn:
            uid = db_adapter.insert_returning_id(
                conn,
                "INSERT INTO users(name, email, password_hash, role) VALUES(?,?,?,?)",
                ("Loyal Buyer", f"loyal_{os.getpid()}@example.com", "hash", "customer"),
            )
            conn.execute(
                "INSERT INTO loyalty_ledger(user_id, points_change, entry_type, reason, created_at) VALUES(?,?,?,?,?)",
                (uid, 50, "earn", "Recent earn", "2099-01-01 00:00:00"),
            )
            conn.execute(
                "INSERT INTO loyalty_ledger(user_id, points_change, entry_type, reason, created_at) VALUES(?,?,?,?,?)",
                (uid, 100, "earn", "Expired earn", "2000-01-01 00:00:00"),
            )
            bal = main._get_customer_loyalty_balance(conn, uid, expiry_days=30)
            self.assertEqual(bal, 50)

            db_adapter.insert_returning_id(
                conn,
                "INSERT INTO products(name, description, price, category, stock, is_active) VALUES(?,?,?,?,?,1)",
                (f"Toor Dal {os.getpid()}", "Premium yellow dal", 140.0, "Pulses", 10),
            )
            conn.commit()

        res = main.list_products(search="toor dal", sort="name")
        self.assertEqual(res["status"], "success")
        self.assertGreaterEqual(res["total"], 1)

    def test_05_deterministic_variant_locking_for_sqlite_and_pg(self):
        spy = _SpyPGConn()
        pg_conn = db_adapter.DBConnection(spy, "postgresql")
        locked = db_adapter.lock_variants_for_update(pg_conn, [9, 3, 9, 5])
        self.assertEqual(list(locked.keys()), [3, 5, 9])
        sql, params = spy.calls[-1]
        self.assertIn("ORDER BY id ASC FOR UPDATE", sql)
        self.assertEqual(params, ([3, 5, 9],))

    def test_06_init_db_skips_sqlite_ddl_in_postgresql_mode(self):
        spy = _SpyPGConn()
        pg_conn = db_adapter.DBConnection(spy, "postgresql")
        with patch.object(database, "get_db_engine", return_value="postgresql"):
            with patch.object(database, "get_connection", return_value=pg_conn):
                database.init_db()
        self.assertEqual(len(spy.calls), 1)
        self.assertEqual(spy.calls[0][0], "SELECT 1")
        for sql, _ in spy.calls:
            self.assertNotIn("PRAGMA", sql.upper())
            self.assertNotIn("AUTOINCREMENT", sql.upper())

    def test_07_startup_fails_loudly_on_invalid_postgresql_config(self):
        with patch.dict(os.environ, {"SHOPEASE_DB_ENGINE": "postgresql", "DATABASE_URL": "mysql://bad"}):
            with self.assertRaises(RuntimeError):
                main.startup()

    def test_08_runtime_modules_free_of_unabstracted_sqlite_only_sql(self):
        forbidden = [
            ("INSERT OR IGNORE", re.compile(r"INSERT\s+OR\s+IGNORE", re.I)),
            ("INSERT OR REPLACE", re.compile(r"INSERT\s+OR\s+REPLACE", re.I)),
            ("COLLATE NOCASE", re.compile(r"COLLATE\s+NOCASE", re.I)),
            ("lastrowid", re.compile(r"\.lastrowid\b")),
            ("PRAGMA", re.compile(r"\bPRAGMA\b", re.I)),
            ("sqlite_master", re.compile(r"sqlite_master", re.I)),
        ]
        for mod_name in ("main.py", "notifications.py"):
            text = (BACKEND_DIR / mod_name).read_text(encoding="utf-8")
            for label, rx in forbidden:
                self.assertIsNone(
                    rx.search(text),
                    msg=f"Found forbidden SQLite-only pattern '{label}' in {mod_name}",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
