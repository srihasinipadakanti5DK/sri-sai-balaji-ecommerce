import os
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PG_DIR = BACKEND_DIR / "postgresql"
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(PG_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

TEMP_DB = os.path.join(tempfile.gettempdir(), f"shopease_step8_5_schema_{os.getpid()}.db")
os.environ["SHOPEASE_ENV"] = "test"
os.environ["SHOPEASE_DB_PATH"] = TEMP_DB

import database  # noqa: E402
import db_adapter  # noqa: E402
import init_postgres_schema  # noqa: E402
import postgres_test_config as pg_cfg  # noqa: E402

database.DB_PATH = Path(TEMP_DB)

_MONETARY_COLUMNS = {
    "products": ("price", "mrp"),
    "product_variants": ("price", "mrp"),
    "delivery_areas": ("delivery_charge", "free_delivery_above"),
    "discounts": ("discount_value", "min_purchase_amount", "max_discount_amount"),
    "orders": ("subtotal", "delivery_charge", "tax", "discount", "total", "loyalty_discount_amount"),
    "order_items": ("unit_price", "line_total"),
    "payments": ("amount",),
    "refunds": ("amount",),
    "payment_receipts": ("amount",),
    "invoices": (
        "subtotal_snapshot",
        "discount_snapshot",
        "delivery_charge_snapshot",
        "tax_amount_snapshot",
        "grand_total_snapshot",
    ),
    "in_store_sales": ("total_amount", "subtotal", "discount_amount", "loyalty_discount_amount"),
    "in_store_sale_items": ("unit_price", "line_total"),
    "discount_redemptions": ("discount_amount",),
    "loyalty_ledger": ("rupee_value",),
}


def _extract_pg_tables_and_columns(schema_sql: str) -> dict[str, str]:
    pattern = re.compile(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\)\s*;",
        re.DOTALL | re.IGNORECASE,
    )
    return {m.group(1).lower(): m.group(2) for m in pattern.finditer(schema_sql)}


class Step85PostgresSchemaStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(TEMP_DB):
            os.remove(TEMP_DB)
        database.DB_PATH = Path(TEMP_DB)
        database.init_db()
        cls.schema_path = PG_DIR / "schema.sql"
        cls.seed_path = PG_DIR / "seed_reference_data.sql"
        cls.schema_sql = cls.schema_path.read_text(encoding="utf-8")
        cls.seed_sql = cls.seed_path.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        for sfx in ("", "-wal", "-shm"):
            p = TEMP_DB + sfx
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def test_01_scripts_pass_static_safety_and_syntax_checks(self):
        stmts, errs = init_postgres_schema.validate_sql_script(self.schema_sql, label="schema.sql")
        self.assertEqual(errs, [], msg=f"schema.sql validation errors: {errs}")
        self.assertGreaterEqual(len(stmts), 80)

        seed_stmts, seed_errs = init_postgres_schema.validate_sql_script(self.seed_sql, label="seed_reference_data.sql")
        self.assertEqual(seed_errs, [], msg=f"seed_reference_data.sql validation errors: {seed_errs}")
        self.assertGreaterEqual(len(seed_stmts), 9)

    def test_02_every_sqlite_table_and_column_present_in_pg_schema(self):
        pg_tables = _extract_pg_tables_and_columns(self.schema_sql)
        self.assertIn("schema_migrations", pg_tables)

        conn = sqlite3.connect(TEMP_DB)
        sqlite_tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        self.assertEqual(len(sqlite_tables), 46)

        for tbl in sqlite_tables:
            self.assertIn(tbl.lower(), pg_tables, msg=f"Missing PostgreSQL table '{tbl}'")
            body = pg_tables[tbl.lower()]
            sqlite_cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
            for col in sqlite_cols:
                self.assertRegex(
                    body,
                    rf"(?m)^\s*{re.escape(col)}\s+",
                    msg=f"Column '{tbl}.{col}' missing in schema.sql",
                )
        conn.close()

    def test_03_monetary_columns_use_exact_numeric_not_float(self):
        pg_tables = _extract_pg_tables_and_columns(self.schema_sql)
        self.assertNotRegex(self.schema_sql, r"\b(?:REAL|FLOAT|DOUBLE\s+PRECISION)\b", re.IGNORECASE)
        for tbl, cols in _MONETARY_COLUMNS.items():
            body = pg_tables[tbl]
            for col in cols:
                self.assertRegex(
                    body,
                    rf"(?im)^\s*{re.escape(col)}\s+NUMERIC\(12,\s*2\)",
                    msg=f"Monetary column '{tbl}.{col}' must use NUMERIC(12, 2)",
                )

    def test_04_required_unique_partial_and_expression_indexes_present(self):
        required_indexes = (
            "idx_users_email_lower",
            "idx_categories_name_lower",
            "idx_discounts_code_lower",
            "idx_cart_user_product_variant",
            "idx_delivery_areas_name_pin",
            "idx_pay_rcpt_cod_order",
            "idx_pay_rcpt_payment",
            "idx_pay_rcpt_pos",
            "idx_pay_rcpt_refund",
            "idx_stock_movements_return_ref",
        )
        for idx_name in required_indexes:
            self.assertIn(idx_name, self.schema_sql, msg=f"Missing required index '{idx_name}'")
        self.assertIn("COALESCE(variant_id, 0)", self.schema_sql)

    def test_05_seed_excludes_customer_product_delivery_and_transaction_data(self):
        for forbidden_tbl in (
            "INSERT INTO users",
            "INSERT INTO products",
            "INSERT INTO product_variants",
            "INSERT INTO categories",
            "INSERT INTO delivery_areas",
            "INSERT INTO orders",
            "INSERT INTO payments",
            "INSERT INTO stock_movements",
        ):
            self.assertNotIn(forbidden_tbl, self.seed_sql)

    def test_06_initializer_requires_explicit_disposable_confirmation(self):
        with self.assertRaises(RuntimeError):
            init_postgres_schema.initialize_disposable_postgres_schema(
                disposable_url="postgresql://u:p@localhost:5432/shopease_test",
                confirm_disposable=False,
            )


@unittest.skipUnless(
    pg_cfg.is_live_postgres_authorized(),
    "Live PostgreSQL schema & smoke tests skipped until psycopg/psycopg_pool and a disposable PG server are approved.",
)
class Step85LivePostgresSchemaAndSmokeTests(unittest.TestCase):
    """Phase G & H tests — executed ONLY after separate user approval."""

    def test_01_initialize_verify_schema_and_synthetic_smoke_flow(self):
        target = pg_cfg.get_disposable_pg_target_from_env()
        summary = init_postgres_schema.initialize_disposable_postgres_schema(
            disposable_url=target.raw_url,
            confirm_disposable=True,
        )
        self.assertEqual(summary["status"], "initialized")
        with db_adapter.open_connection(env_engine="postgresql", database_url=target.raw_url, shopease_env="test") as conn:
            tables = {
                r["table_name"]
                for r in conn.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
                ).fetchall()
            }
            self.assertGreaterEqual(len(tables), 47)


if __name__ == "__main__":
    unittest.main(verbosity=2)
