"""Initialize a separate staging SQLite database with synthetic test fixtures only."""
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROD_DB = (BACKEND_DIR / "shopease.db").resolve()
DEFAULT_STAGING_DB = (BACKEND_DIR / "staging_shopease.db").resolve()

os.environ.setdefault("SHOPEASE_ENV", "staging")
os.environ.setdefault("SHOPEASE_DB_PATH", str(DEFAULT_STAGING_DB))

resolved = Path(os.environ["SHOPEASE_DB_PATH"]).resolve()
if resolved == PROD_DB:
    raise RuntimeError(f"Refusing to initialize staging fixtures against production DB: {PROD_DB}")

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import database  # noqa: E402
import main  # noqa: E402


def init_staging_db():
    database.init_db()

    # Synthetic admin + 2 synthetic customer accounts
    fixtures_users = [
        ("Staging Owner", "staging.owner@test.local", "StagingOwner!123", "9000090001", "admin"),
        ("Staging Customer One", "staging.cust1@test.local", "StagingCust!123", "9000090002", "customer"),
        ("Staging Customer Two", "staging.cust2@test.local", "StagingCust!123", "9000090003", "customer"),
    ]
    for name, email, pw, phone, role in fixtures_users:
        if not database.fetch_one("SELECT id FROM users WHERE email=? COLLATE NOCASE", (email,)):
            database.execute(
                "INSERT INTO users (name, email, password_hash, phone, role, is_active) VALUES (?, ?, ?, ?, ?, 1)",
                (name, email, main.hash_password(pw), phone, role),
            )
    database.init_db()

    # Ensure Groceries category exists
    if not database.fetch_one("SELECT id FROM categories WHERE name='Groceries'"):
        database.execute("INSERT INTO categories (name, description) VALUES ('Groceries', 'Staging grocery fixtures')")

    # Synthetic products + variants + stock
    if not database.fetch_one("SELECT id FROM products WHERE name='Staging Sona Masoori Rice'"):
        p1 = database.execute(
            "INSERT INTO products (name, description, category, brand, price, stock, is_active) VALUES (?, ?, ?, ?, ?, 0, 1)",
            ("Staging Sona Masoori Rice", "Synthetic staging grocery item", "Groceries", "Sri Sai Balaji", 65.0),
        )["lastrowid"]
        database.execute(
            "INSERT INTO product_variants (product_id, variant_name, sku, unit, mrp, price, stock, is_default, is_active) VALUES (?, '1 kg', 'STG-RICE-1KG', 'kg', 75.0, 65.0, 40, 1, 1)",
            (p1,),
        )
        database.execute(
            "INSERT INTO product_variants (product_id, variant_name, sku, unit, mrp, price, stock, is_default, is_active) VALUES (?, '5 kg', 'STG-RICE-5KG', 'kg', 360.0, 320.0, 15, 0, 1)",
            (p1,),
        )

    if not database.fetch_one("SELECT id FROM products WHERE name='Staging Sunflower Oil'"):
        p2 = database.execute(
            "INSERT INTO products (name, description, category, brand, price, stock, is_active) VALUES (?, ?, ?, ?, ?, 0, 1)",
            ("Staging Sunflower Oil", "Synthetic staging oil item", "Groceries", "Staging Brand", 145.0),
        )["lastrowid"]
        database.execute(
            "INSERT INTO product_variants (product_id, variant_name, sku, unit, mrp, price, stock, is_default, is_active) VALUES (?, '1 Litre', 'STG-OIL-1L', 'litre', 160.0, 145.0, 25, 1, 1)",
            (p2,),
        )

    # Synthetic active delivery area (test-only)
    if not database.fetch_one("SELECT id FROM delivery_areas WHERE postal_code='502110'"):
        database.execute(
            "INSERT INTO delivery_areas (area_name, city, postal_code, delivery_charge, free_delivery_above, is_active) VALUES ('Staging Medak Town', 'Medak', '502110', 49.0, 999.0, 1)"
        )

    fk = database.fetch_all("PRAGMA foreign_key_check")
    integ = database.fetch_all("PRAGMA integrity_check")
    print("STAGING_DB_PATH=", str(database.DB_PATH.resolve()))
    print("IS_PROD_DB=", database.DB_PATH.resolve() == PROD_DB)
    print("FK_CHECK=", fk)
    print("INTEGRITY_CHECK=", integ)


if __name__ == "__main__":
    init_staging_db()
