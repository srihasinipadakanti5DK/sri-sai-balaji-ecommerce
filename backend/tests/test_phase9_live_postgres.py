"""Live PostgreSQL Phase 9.1 verification tests against shopease_phase9_disposable_test."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

BACKEND_DIR = Path(__file__).resolve().parents[1]
PG_DIR = BACKEND_DIR / "postgresql"
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(PG_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import psycopg_pool  # noqa: E402

import database  # noqa: E402
import db_adapter  # noqa: E402
import postgres_test_config as pg_cfg  # noqa: E402


@unittest.skipUnless(
    pg_cfg.is_live_postgres_authorized(),
    "Live PostgreSQL Phase 9 tests skipped until SHOPEASE_PG_DISPOSABLE_TEST_URL is set.",
)
class Phase9LivePostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target = pg_cfg.get_disposable_pg_target_from_env()
        if cls.target.database_name != "shopease_phase9_disposable_test":
            raise RuntimeError(
                f"Refusing to run Phase 9 live tests on unexpected DB '{cls.target.database_name}'."
            )

    def test_01_live_adapter_identity_savepoint_and_rollback(self):
        with db_adapter.open_connection(
            env_engine="postgresql",
            database_url=self.target.raw_url,
            shopease_env="test",
        ) as conn:
            ident = conn.execute(
                "SELECT current_database() AS db, current_user AS usr, "
                "inet_server_addr()::text AS addr, inet_server_port() AS port"
            ).fetchone()
            self.assertEqual(ident["db"], "shopease_phase9_disposable_test")
            self.assertEqual(ident["usr"], "shopease_test_user")
            self.assertIn("127.0.0.1", ident["addr"])
            self.assertEqual(int(ident["port"]), 5432)

            conn.execute("SAVEPOINT sp_p9_test")
            conn.execute(
                "INSERT INTO categories(name, name_te, description, description_te) "
                "VALUES(%s, %s, %s, %s)",
                ("P9TempCat", "తాత్కాలిక వర్గం", "Temp", "తాత్కాలిక వివరణ"),
            )
            row = conn.execute(
                "SELECT name_te FROM categories WHERE name=%s", ("P9TempCat",)
            ).fetchone()
            self.assertEqual(row["name_te"], "తాత్కాలిక వర్గం")
            conn.execute("ROLLBACK TO SAVEPOINT sp_p9_test")
            gone = conn.execute(
                "SELECT id FROM categories WHERE name=%s", ("P9TempCat",)
            ).fetchone()
            self.assertIsNone(gone)
            conn.rollback()

    def test_02_connection_pool_bounded_concurrency(self):
        # 1. Direct psycopg_pool.ConnectionPool bounded concurrency
        pool = psycopg_pool.ConnectionPool(self.target.raw_url, min_size=1, max_size=3, open=True)
        try:
            def _ping(i):
                with pool.connection() as conn:
                    r = conn.execute("SELECT %s::int AS val", (i,)).fetchone()
                    return r[0] if isinstance(r, tuple) else r["val"]

            with ThreadPoolExecutor(max_workers=4) as ex:
                results = list(ex.map(_ping, range(1, 7)))
            self.assertEqual(results, [1, 2, 3, 4, 5, 6])
        finally:
            pool.close()

        # 2. Application db_adapter pool lifecycle (init_pool -> open_connection -> close_pool)
        app_pool = db_adapter.init_pool(
            env_engine="postgresql",
            database_url=self.target.raw_url,
            shopease_env="test",
        )
        self.assertIsNotNone(app_pool)
        try:
            with db_adapter.open_connection(
                env_engine="postgresql",
                database_url=self.target.raw_url,
                shopease_env="test",
            ) as conn:
                r = conn.execute("SELECT 42 AS val").fetchone()
                self.assertEqual(int(r["val"]), 42)
        finally:
            db_adapter.close_pool()

    def test_03_updated_48_table_schema_and_multilingual_columns(self):
        with db_adapter.open_connection(
            env_engine="postgresql",
            database_url=self.target.raw_url,
            shopease_env="test",
        ) as conn:
            tables = {
                r["table_name"]
                for r in conn.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
                ).fetchall()
            }
            self.assertGreaterEqual(len(tables), 48)
            self.assertIn("schema_migrations", tables)
            self.assertIn("notification_template_translations", tables)

            expected_cols = {
                "users": {"preferred_language"},
                "products": {"name_te", "description_te"},
                "categories": {"name_te", "description_te"},
                "delivery_areas": {"area_name_te"},
                "homepage_content": {
                    "heading_te",
                    "subheading_te",
                    "description_te",
                    "primary_btn_text_te",
                    "secondary_btn_text_te",
                },
                "content_pages": {"title_te", "content_te"},
                "faqs": {"question_te", "answer_te"},
            }
            for tbl, req_cols in expected_cols.items():
                cols = {
                    r["column_name"]
                    for r in conn.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema='public' AND table_name=%s",
                        (tbl,),
                    ).fetchall()
                }
                self.assertTrue(req_cols.issubset(cols), f"{tbl} missing {req_cols - cols}")

            te_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM notification_template_translations WHERE language=%s",
                ("te-IN",),
            ).fetchone()["cnt"]
            self.assertGreaterEqual(int(te_count), 22)

    def test_04_telugu_unicode_roundtrip_all_entities(self):
        with db_adapter.open_connection(
            env_engine="postgresql",
            database_url=self.target.raw_url,
            shopease_env="test",
        ) as conn:
            try:
                conn.execute(
                    "INSERT INTO users(name, email, password_hash, role, is_active, preferred_language) "
                    "VALUES(%s, %s, %s, %s, 1, %s)",
                    ("రాజేష్", "p9_pg_te@example.com", "hash", "customer", "te-IN"),
                )
                conn.execute(
                    "INSERT INTO products(name, name_te, description, description_te, price, category, stock, is_active) "
                    "VALUES(%s, %s, %s, %s, %s, %s, 10, 1)",
                    ("Rice", "సోనా మసూరి బియ్యం", "Aged", "పాత బియ్యం", 62.50, "Grains"),
                )
                conn.execute(
                    "INSERT INTO delivery_areas(area_name, area_name_te, city, postal_code, delivery_charge, is_active) "
                    "VALUES(%s, %s, %s, %s, 20.00, 1)",
                    ("Medak", "మెదక్ పట్టణం", "Medak", "502110"),
                )
                conn.execute(
                    "INSERT INTO faqs(question, question_te, answer, answer_te, is_active, display_order) "
                    "VALUES(%s, %s, %s, %s, 1, 99)",
                    ("Hours?", "సమయాలు ఏమిటి?", "7 AM - 9 PM", "ఉదయం 7 నుండి రాత్రి 9 వరకు"),
                )

                u = conn.execute("SELECT preferred_language FROM users WHERE email=%s", ("p9_pg_te@example.com",)).fetchone()
                p = conn.execute("SELECT name_te FROM products WHERE name_te=%s", ("సోనా మసూరి బియ్యం",)).fetchone()
                d = conn.execute("SELECT area_name_te FROM delivery_areas WHERE area_name_te=%s", ("మెదక్ పట్టణం",)).fetchone()
                f = conn.execute("SELECT question_te, answer_te FROM faqs WHERE display_order=99").fetchone()
                self.assertEqual(u["preferred_language"], "te-IN")
                self.assertEqual(p["name_te"], "సోనా మసూరి బియ్యం")
                self.assertEqual(d["area_name_te"], "మెదక్ పట్టణం")
                self.assertEqual(f["question_te"], "సమయాలు ఏమిటి?")
                self.assertEqual(f["answer_te"], "ఉదయం 7 నుండి రాత్రి 9 వరకు")
            finally:
                conn.rollback()

    def test_05_pre_phase9_sqlite_additive_migration_check(self):
        with tempfile.TemporaryDirectory(prefix="shopease_pre_p9_") as tmpdir:
            tmp_db = Path(tmpdir) / "pre_p9.db"
            raw = sqlite3.connect(tmp_db)
            raw.execute(
                "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                "email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'customer', "
                "is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            raw.execute(
                "INSERT INTO users(name, email, password_hash) VALUES('Legacy User', 'legacy@example.com', 'hash')"
            )
            raw.commit()
            raw.close()

            orig_db_path = database.DB_PATH
            orig_env_path = os.environ.get("SHOPEASE_DB_PATH")
            try:
                database.DB_PATH = tmp_db
                os.environ["SHOPEASE_DB_PATH"] = str(tmp_db)
                database.init_db()
                chk = sqlite3.connect(tmp_db)
                cols = {r[1] for r in chk.execute("PRAGMA table_info(users)").fetchall()}
                self.assertIn("preferred_language", cols)
                row = chk.execute("SELECT name, preferred_language FROM users WHERE email='legacy@example.com'").fetchone()
                self.assertEqual(row[0], "Legacy User")
                self.assertEqual(row[1], "te-IN")
                chk.close()
            finally:
                database.DB_PATH = orig_db_path
                if orig_env_path is None:
                    os.environ.pop("SHOPEASE_DB_PATH", None)
                else:
                    os.environ["SHOPEASE_DB_PATH"] = orig_env_path


if __name__ == "__main__":
    unittest.main(verbosity=2)
