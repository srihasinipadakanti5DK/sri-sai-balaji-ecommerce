import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import db_adapter  # noqa: E402
import postgres_test_config as pg_cfg  # noqa: E402


class _MockIdentityConn:
    def __init__(self, db_name: str):
        self._db_name = db_name

    def execute(self, sql, params=()):
        class _R:
            def __init__(self, name):
                self._name = name

            def fetchone(self):
                return {"db_name": self._name}

        return _R(self._db_name)


class Step85PostgresHarnessTests(unittest.TestCase):
    """Safety-guard tests that always run offline without needing psycopg or a PG server."""

    def test_01_refuses_empty_or_implicit_env_url(self):
        with patch.dict(os.environ, {"SHOPEASE_PG_DISPOSABLE_TEST_URL": "", "DATABASE_URL": "postgresql://u:p@prod.db:5432/shopease"}, clear=False):
            with self.assertRaises(RuntimeError):
                pg_cfg.get_disposable_pg_target_from_env()

    def test_02_rejects_production_and_unapproved_cloud_targets(self):
        for bad_url in (
            "postgresql://admin:secret123@localhost:5432/shopease_prod",
            "postgresql://admin:secret123@localhost:5432/shopease",
            "postgresql://admin:secret123@ep-cool.neon.tech:5432/shopease_test?sslmode=require",
            "http://localhost:5432/shopease_test",
        ):
            with self.assertRaises(RuntimeError, msg=f"Should reject URL: {bad_url}"):
                pg_cfg.validate_disposable_postgres_url(bad_url, cloud_disposable_approved=False)

    def test_03_classifies_local_vs_cloud_disposable_and_masks_passwords(self):
        local = pg_cfg.validate_disposable_postgres_url(
            "postgresql://tester:MyTopSecret99@127.0.0.1:5432/shopease_disposable_test",
            razorpay_mode="test",
        )
        self.assertEqual(local.target_kind, "local_disposable")
        self.assertEqual(local.database_name, "shopease_disposable_test")
        self.assertNotIn("MyTopSecret99", local.masked_url)
        self.assertIn("***", local.masked_url)

        cloud = pg_cfg.validate_disposable_postgres_url(
            "postgresql://neonuser:CloudSecret!@ep-test.neon.tech:5432/shopease_scratch_test?sslmode=require",
            cloud_disposable_approved=True,
            razorpay_mode="test",
        )
        self.assertEqual(cloud.target_kind, "cloud_disposable")
        self.assertNotIn("CloudSecret!", cloud.masked_url)

    def test_04_blocks_live_razorpay_mode_and_mismatched_identity(self):
        with self.assertRaises(RuntimeError):
            pg_cfg.validate_disposable_postgres_url(
                "postgresql://u:p@localhost:5432/shopease_test",
                razorpay_mode="live",
            )
        target = pg_cfg.validate_disposable_postgres_url("postgresql://u:p@localhost:5432/shopease_test", razorpay_mode="test")
        ok = pg_cfg.verify_disposable_postgres_identity(_MockIdentityConn("shopease_test"), target)
        self.assertEqual(ok["current_database"], "shopease_test")
        with self.assertRaises(RuntimeError):
            pg_cfg.verify_disposable_postgres_identity(_MockIdentityConn("shopease_prod"), target)

    def test_05_live_postgres_gate_is_closed_without_explicit_approval(self):
        if not db_adapter.PSYCOPG_AVAILABLE:
            self.assertFalse(pg_cfg.is_live_postgres_authorized())


@unittest.skipUnless(
    pg_cfg.is_live_postgres_authorized(),
    "Live PostgreSQL connection tests skipped until psycopg/psycopg_pool and a disposable PG server are approved.",
)
class Step85LivePostgresConnectionTests(unittest.TestCase):
    """Phase F live adapter tests — executed ONLY after separate user approval."""

    @classmethod
    def setUpClass(cls):
        cls.target = pg_cfg.get_disposable_pg_target_from_env()
        db_adapter.init_pool(
            env_engine="postgresql",
            database_url=cls.target.raw_url,
            shopease_env="test",
        )

    @classmethod
    def tearDownClass(cls):
        db_adapter.close_pool()

    def test_01_live_connection_pool_and_health(self):
        with db_adapter.open_connection(env_engine="postgresql", database_url=self.target.raw_url, shopease_env="test") as conn:
            identity = pg_cfg.verify_disposable_postgres_identity(conn, self.target)
            self.assertEqual(identity["current_database"], self.target.database_name)
            self.assertTrue(db_adapter.ping_connection(conn))

    def test_02_transactions_savepoints_placeholders_and_locks(self):
        with db_adapter.open_connection(env_engine="postgresql", database_url=self.target.raw_url, shopease_env="test") as conn:
            row = conn.execute("SELECT ?::int + ?::int AS sum_val", (2, 3)).fetchone()
            self.assertEqual(row["sum_val"], 5)
            with db_adapter.savepoint(conn, "sp_check"):
                conn.execute("SELECT 1").fetchone()


if __name__ == "__main__":
    unittest.main(verbosity=2)
