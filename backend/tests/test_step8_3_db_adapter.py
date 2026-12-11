import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step8_3_{os.getpid()}.db")
os.environ["SHOPEASE_ENV"] = "test"
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

import database  # noqa: E402
import db_adapter  # noqa: E402
import main  # noqa: E402
import notifications  # noqa: E402

database.DB_PATH = Path(TEMP_DB)


class _FakePGError(Exception):
    def __init__(self, msg: str, sqlstate: str):
        super().__init__(msg)
        self.sqlstate = sqlstate


class _FakePGCursor:
    def __init__(self, conn, results=None, rowcount=1):
        self._conn = conn
        self._results = list(results or [])
        self.rowcount = rowcount
        self.lastrowid = None

    def execute(self, sql, params=()):
        self._conn.executed.append((sql, tuple(params)))
        if "RETURNING" in sql.upper() and "last_seq" in sql:
            self._results = [{"last_seq": 7}]
        elif "RETURNING" in sql.upper():
            self._results = [{"id": 42}]
        elif "FROM product_variants" in sql:
            self._results = [
                {"id": 2, "product_id": 1, "stock": 5},
                {"id": 1, "product_id": 1, "stock": 10},
            ]
        return self

    def executemany(self, sql, seq_of_params):
        self._conn.executed.append((sql, list(seq_of_params)))
        self.rowcount = len(seq_of_params)
        return self

    def fetchone(self):
        return self._results[0] if self._results else None

    def fetchall(self):
        return list(self._results)


class _FakePGConnection:
    def __init__(self):
        self.executed = []
        self.committed = 0
        self.rolled_back = 0
        self.closed = False

    def cursor(self):
        return _FakePGCursor(self)

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def close(self):
        self.closed = True


class Step83DatabaseAdapterTests(unittest.TestCase):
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

    def test_01_config_defaults_validation_and_redaction(self):
        cfg = db_adapter.resolve_db_config(
            sqlite_path=Path(TEMP_DB),
            env_engine="",
            database_url="",
            test_database_url="",
            shopease_env="test",
        )
        self.assertEqual(cfg.engine, "sqlite")
        self.assertEqual(cfg.sqlite_path, Path(TEMP_DB))

        cfg_explicit = db_adapter.resolve_db_config(
            sqlite_path=Path(TEMP_DB),
            env_engine="SQLITE",
            shopease_env="staging",
        )
        self.assertEqual(cfg_explicit.engine, "sqlite")

        redacted = db_adapter.redact_db_url("postgresql://shopuser:SuperSecret123@db.example.com:5432/shopease?sslmode=require")
        self.assertNotIn("SuperSecret123", redacted)
        self.assertIn("***", redacted)
        self.assertIn("db.example.com:5432/shopease", redacted)

        with self.assertRaises(RuntimeError):
            db_adapter.resolve_db_config(env_engine="mysql")

        with self.assertRaises(RuntimeError):
            db_adapter.resolve_db_config(env_engine="postgresql", database_url="", test_database_url="", shopease_env="production")

        with self.assertRaises(RuntimeError):
            db_adapter.resolve_db_config(env_engine="postgresql", database_url="http://invalid-scheme", shopease_env="production")

        with patch.dict(os.environ, {"SHOPEASE_ENV": "staging"}):
            orig_path = database.DB_PATH
            try:
                database.DB_PATH = database._PROD_DB_PATH
                with self.assertRaises(RuntimeError):
                    database.get_connection()
            finally:
                database.DB_PATH = orig_path

    def test_02_postgresql_without_psycopg_fails_loudly_no_sqlite_fallback(self):
        with patch.object(db_adapter, "PSYCOPG_AVAILABLE", False):
            with self.assertRaises(RuntimeError) as ctx:
                db_adapter.open_connection(
                    env_engine="postgresql",
                    database_url="postgresql://user:pass@127.0.0.1:5432/shopease_test",
                    shopease_env="production",
                )
        self.assertIn("psycopg", str(ctx.exception).lower())

    def test_03_sqlite_connection_crud_binding_and_close(self):
        with database.get_connection() as conn:
            self.assertEqual(conn.engine, "sqlite")
            self.assertTrue(db_adapter.ping_connection(conn))

            new_id = db_adapter.insert_returning_id(
                conn,
                "INSERT INTO products(name, description, price, category, stock, is_active) VALUES(?,?,?,?,?,1)",
                ("Adapter Sugar", "Test product", 48.5, "Staples", 12),
            )
            self.assertGreater(new_id, 0)

            row = conn.execute("SELECT id, name, price FROM products WHERE id=?", (new_id,)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["name"], "Adapter Sugar")
            self.assertEqual(row[1], "Adapter Sugar")
            self.assertEqual(dict(row)["price"], 48.5)

            upd = conn.execute("UPDATE products SET price=? WHERE id=?", (52.0, new_id))
            self.assertEqual(upd.rowcount, 1)

            conn.executemany(
                "INSERT INTO categories(name, description) VALUES(?,?)",
                [
                    (f"Adapter Cat A {os.getpid()}", "Desc A"),
                    (f"Adapter Cat B {os.getpid()}", "Desc B"),
                ],
            )
            cats = conn.execute("SELECT name FROM categories WHERE name LIKE ? ORDER BY name", (f"Adapter Cat % {os.getpid()}",)).fetchall()
            self.assertEqual([c["name"] for c in cats], [f"Adapter Cat A {os.getpid()}", f"Adapter Cat B {os.getpid()}"])

            dlt = conn.execute("DELETE FROM products WHERE id=?", (new_id,))
            self.assertEqual(dlt.rowcount, 1)

        # Idempotent close on already-closed wrapper
        conn.close()

    def test_04_transactions_rollback_and_savepoints(self):
        with db_adapter.write_transaction(database.get_connection) as conn:
            db_adapter.insert_returning_id(
                conn,
                "INSERT INTO categories(name, description) VALUES(?,?)",
                (f"Savepoint Outer {os.getpid()}", "Outer"),
            )
            with self.assertRaises(ValueError):
                with db_adapter.savepoint(conn, "inner_sp"):
                    conn.execute(
                        "INSERT INTO categories(name, description) VALUES(?,?)",
                        (f"Savepoint Inner {os.getpid()}", "Inner"),
                    )
                    raise ValueError("Force inner rollback")

        with database.get_connection() as conn:
            outer = conn.execute("SELECT id FROM categories WHERE name=?", (f"Savepoint Outer {os.getpid()}",)).fetchone()
            inner = conn.execute("SELECT id FROM categories WHERE name=?", (f"Savepoint Inner {os.getpid()}",)).fetchone()
            self.assertIsNotNone(outer)
            self.assertIsNone(inner)

        with self.assertRaises(RuntimeError):
            with db_adapter.write_transaction(database.get_connection) as conn:
                conn.execute(
                    "INSERT INTO categories(name, description) VALUES(?,?)",
                    (f"Should Rollback {os.getpid()}", "RB"),
                )
                raise RuntimeError("Abort outer tx")

        with database.get_connection() as conn:
            rb = conn.execute("SELECT id FROM categories WHERE name=?", (f"Should Rollback {os.getpid()}",)).fetchone()
            self.assertIsNone(rb)

    def test_05_integrity_and_operational_error_classification(self):
        cat_name = f"Uniq Cat {os.getpid()}"
        with database.get_connection() as conn:
            conn.execute("INSERT INTO categories(name, description) VALUES(?,?)", (cat_name, "d"))
            conn.commit()

            with self.assertRaises(sqlite3.IntegrityError) as uniq_ctx:
                conn.execute("INSERT INTO categories(name, description) VALUES(?,?)", (cat_name, "d"))
            self.assertTrue(db_adapter.is_integrity_error(uniq_ctx.exception))
            self.assertTrue(db_adapter.is_unique_violation(uniq_ctx.exception))
            self.assertFalse(db_adapter.is_foreign_key_violation(uniq_ctx.exception))

            with self.assertRaises(sqlite3.IntegrityError) as chk_ctx:
                conn.execute("INSERT INTO products(name, price, stock, is_active) VALUES(?,?,?,1)", ("Bad Price", -5.0, 1))
            self.assertTrue(db_adapter.is_integrity_error(chk_ctx.exception))
            self.assertTrue(db_adapter.is_check_violation(chk_ctx.exception))

            with self.assertRaises(sqlite3.IntegrityError) as fk_ctx:
                conn.execute(
                    "INSERT INTO product_variants(product_id, variant_name, sku, price, stock, is_active) VALUES(?,?,?,?,?,1)",
                    (9999999, "1kg", f"SKU-FK-{os.getpid()}", 10.0, 1),
                )
            self.assertTrue(db_adapter.is_integrity_error(fk_ctx.exception))
            self.assertTrue(db_adapter.is_foreign_key_violation(fk_ctx.exception))

            with self.assertRaises(sqlite3.OperationalError) as op_ctx:
                conn.execute("SELECT * FROM non_existent_table_xyz")
            self.assertTrue(db_adapter.is_operational_error(op_ctx.exception))

        # Mocked PostgreSQL SQLSTATE coverage
        self.assertTrue(db_adapter.is_unique_violation(_FakePGError("dup", "23505")))
        self.assertTrue(db_adapter.is_foreign_key_violation(_FakePGError("fk", "23503")))
        self.assertTrue(db_adapter.is_check_violation(_FakePGError("chk", "23514")))
        self.assertTrue(db_adapter.is_integrity_error(_FakePGError("not null", "23502")))
        self.assertTrue(db_adapter.is_operational_error(_FakePGError("conn lost", "08006")))
        self.assertTrue(db_adapter.is_operational_error(_FakePGError("admin shutdown", "57P01")))

    def test_06_placeholder_scanner_edge_cases(self):
        sql = (
            "SELECT '?' AS literal_q, \"col?name\" AS ident_q, id "
            "FROM docs -- comment with ? here\n"
            "WHERE a = ? /* block ? comment */ "
            "AND b = $tag$dollar ? quoted$tag$ "
            "AND payload ?| array['k1', 'k2'] "
            "AND payload ?& array['k1'] "
            "AND c = ?"
        )
        converted = db_adapter.convert_qmark_to_percent_s(sql)
        self.assertIn("'?'", converted)
        self.assertIn('"col?name"', converted)
        self.assertIn("-- comment with ? here", converted)
        self.assertIn("/* block ? comment */", converted)
        self.assertIn("$tag$dollar ? quoted$tag$", converted)
        self.assertIn("payload ?| array['k1', 'k2']", converted)
        self.assertIn("payload ?& array['k1']", converted)
        self.assertIn("WHERE a = %s", converted)
        self.assertTrue(converted.endswith("AND c = %s"))
        self.assertEqual(converted.count("%s"), 2)

    def test_07_dialect_helpers_and_mocked_postgresql_execution(self):
        self.assertEqual(db_adapter.ci_eq("email", "sqlite"), "email = ? COLLATE NOCASE")
        self.assertEqual(db_adapter.ci_eq("email", "postgresql"), "LOWER(email) = LOWER(%s)")
        self.assertEqual(db_adapter.ilike("name", "sqlite"), "name LIKE ?")
        self.assertEqual(db_adapter.ilike("name", "postgresql"), "name ILIKE %s")
        self.assertEqual(db_adapter.for_update_clause("sqlite"), "")
        self.assertEqual(db_adapter.for_update_clause("postgresql"), " FOR UPDATE")
        self.assertEqual(db_adapter.for_update_clause("postgresql", skip_locked=True), " FOR UPDATE SKIP LOCKED")
        self.assertEqual(db_adapter.date_col_expr("created_at", "postgresql"), "(created_at)::date")
        self.assertIn("Asia/Kolkata", db_adapter.ist_date_expr("created_at", "postgresql"))

        raw_pg = _FakePGConnection()
        pg_conn = db_adapter.DBConnection(raw_pg, "postgresql")
        pg_conn.execute("BEGIN IMMEDIATE")
        self.assertEqual(raw_pg.executed[0][0], "BEGIN")

        new_id = db_adapter.insert_returning_id(pg_conn, "INSERT INTO products(name, price) VALUES(?, ?)", ("Millet", 65.0))
        self.assertEqual(new_id, 42)
        self.assertIn("RETURNING id", raw_pg.executed[-1][0])

        doc_num = database.next_document_number(pg_conn, "invoice", prefix="INV-SSB-", fy_format="YYYY-YY")
        self.assertRegex(doc_num, r"^INV-SSB-\d{4}-\d{2}-000007$")
        self.assertIn("ON CONFLICT (doc_key, financial_year)", raw_pg.executed[-1][0])

        locked = db_adapter.lock_variants_for_update(pg_conn, [2, 1, 2])
        self.assertEqual(sorted(locked.keys()), [1, 2])
        self.assertIn("FOR UPDATE", raw_pg.executed[-1][0])

        with database.get_connection() as sq_conn:
            doc1 = database.next_document_number(sq_conn, "adapter_test_doc", prefix="TST-", fy_format="YYYY-YY")
            doc2 = database.next_document_number(sq_conn, "adapter_test_doc", prefix="TST-", fy_format="YYYY-YY")
            self.assertNotEqual(doc1, doc2)
            sq_conn.commit()

    def test_08_notifications_python_computed_backoff(self):
        with database.get_connection() as conn:
            conn.execute(
                "INSERT INTO users(name, email, password_hash, role) VALUES(?,?,?,?)",
                ("Notify User", f"notify_{os.getpid()}@example.com", "hash", "customer"),
            )
            uid = conn.execute("SELECT id FROM users WHERE email=?", (f"notify_{os.getpid()}@example.com",)).fetchone()["id"]
            notifications.get_or_create_preferences(conn, uid)
            conn.execute("UPDATE notification_preferences SET email_enabled=1 WHERE user_id=?", (uid,))
            nid = notifications.enqueue_notification(
                conn,
                user_id=uid,
                notification_type="order_placed",
                title="Order Placed",
                message="Order placed test",
                channels=("email",),
            )
            self.assertIsNotNone(nid)
            conn.execute("UPDATE notification_outbox SET max_attempts=2 WHERE notification_id=? AND channel='email'", (nid,))
            conn.commit()

        summary = notifications.process_notification_outbox(
            limit=10,
            adapter_overrides={"email": lambda row: (False, "Simulated SMTP timeout")},
        )
        self.assertGreaterEqual(summary["failed"], 1)

        with database.get_connection() as conn:
            outbox_row = conn.execute(
                "SELECT status, attempt_count, next_attempt_at FROM notification_outbox WHERE notification_id=? AND channel='email'",
                (nid,),
            ).fetchone()
            self.assertEqual(outbox_row["status"], "failed")
            self.assertEqual(outbox_row["attempt_count"], 1)
            self.assertIsNotNone(outbox_row["next_attempt_at"])
            self.assertRegex(outbox_row["next_attempt_at"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")

            # Exhaust remaining attempt
            conn.execute(
                "UPDATE notification_outbox SET next_attempt_at='2000-01-01 00:00:00' WHERE notification_id=? AND channel='email'",
                (nid,),
            )
            conn.commit()

        summary2 = notifications.process_notification_outbox(
            limit=10,
            adapter_overrides={"email": lambda row: (False, "Simulated SMTP permanent failure")},
        )
        self.assertGreaterEqual(summary2["permanently_failed"], 1)

        with database.get_connection() as conn:
            outbox_row2 = conn.execute(
                "SELECT status, attempt_count, next_attempt_at FROM notification_outbox WHERE notification_id=? AND channel='email'",
                (nid,),
            ).fetchone()
            self.assertEqual(outbox_row2["status"], "permanently_failed")
            self.assertIsNone(outbox_row2["next_attempt_at"])

    def test_09_database_and_app_lifecycle_exports(self):
        self.assertEqual(database.get_db_engine(), "sqlite")
        self.assertIsNone(database.init_db_pool())
        self.assertTrue(database.ping_db())
        main.startup()
        main.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
