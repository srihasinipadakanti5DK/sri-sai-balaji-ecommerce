import sqlite3
from pathlib import Path

# Keep the existing database file. Do not delete this file when updating the backend.
DB_PATH = Path(__file__).resolve().parent / "shopease.db"

SAMPLE_PRODUCTS = [
    ("Wireless Headphones", "Over-ear Bluetooth headphones with active noise cancellation and 30-hour battery life.", 79.99, "Electronics", 25),
    ("Smart Watch", "Fitness and health tracker with heart-rate monitor, step counter, and notifications.", 149.99, "Electronics", 18),
    ("Running Shoes", "Lightweight breathable mesh running shoes with cushioned soles for daily training.", 89.50, "Footwear", 40),
    ("Laptop Backpack", "Water-resistant backpack with a padded 15-inch laptop sleeve and USB charging port.", 54.99, "Accessories", 30),
    ("Bluetooth Speaker", "Portable waterproof wireless speaker with deep bass and 12-hour playtime.", 45.00, "Electronics", 22),
]


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create new ShopEase tables while preserving existing products and users."""
    with get_connection() as conn:
        conn.execute("PRAGMA journal_mode = WAL")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                price REAL NOT NULL CHECK(price >= 0),
                category TEXT,
                stock INTEGER DEFAULT 0 CHECK(stock >= 0),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Safe migration for databases created by the earlier ShopEase lessons.
        product_columns = {row["name"] for row in conn.execute("PRAGMA table_info(products)")}
        if "created_at" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN created_at TEXT")
        if "is_active" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

        
        # Create the users table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                phone TEXT,
                role TEXT NOT NULL DEFAULT 'customer'
                    CHECK(role IN ('customer','admin')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Check whether the phone column exists
        user_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        }

        # Add phone column if it is missing
        if "phone" not in user_columns:
            conn.execute(
                "ALTER TABLE users ADD COLUMN phone TEXT"
            )


        conn.execute("""
            CREATE TABLE IF NOT EXISTS addresses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                line1 TEXT NOT NULL,
                line2 TEXT,
                city TEXT NOT NULL,
                state TEXT NOT NULL,
                postal_code TEXT NOT NULL,
                country TEXT NOT NULL DEFAULT 'India',
                is_default INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, product_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS wishlist_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, product_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL,
                address_snapshot TEXT NOT NULL,
                subtotal REAL NOT NULL,
                delivery_charge REAL NOT NULL DEFAULT 0,
                tax REAL NOT NULL DEFAULT 0,
                discount REAL NOT NULL DEFAULT 0,
                total REAL NOT NULL,
                payment_method TEXT NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'pending',
                order_status TEXT NOT NULL DEFAULT 'placed',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                line_total REAL NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE SET NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                provider TEXT NOT NULL,
                provider_order_id TEXT,
                provider_payment_id TEXT,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'INR',
                status TEXT NOT NULL DEFAULT 'created',
                signature_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL UNIQUE,
                invoice_number TEXT NOT NULL UNIQUE,
                issued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS order_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                note TEXT,
                location TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
            )
        """)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_cart_user ON cart_items(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tracking_order ON order_tracking(order_id)")

        product_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if product_count == 0:
            conn.executemany("""
                INSERT INTO products (name, description, price, category, stock)
                VALUES (?, ?, ?, ?, ?)
            """, SAMPLE_PRODUCTS)

        # Keep categories synchronized with existing and newly added products.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE
            )
        """)
        conn.execute("""
            INSERT OR IGNORE INTO categories(name)
            SELECT DISTINCT category FROM products
            WHERE category IS NOT NULL AND TRIM(category) <> ''
        """)

        conn.commit()


def fetch_all(sql, params=()):
    with get_connection() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def fetch_one(sql, params=()):
    with get_connection() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None


def execute(sql, params=()):
    with get_connection() as conn:
        cursor = conn.execute(sql, params)
        conn.commit()
        return {"lastrowid": cursor.lastrowid, "rowcount": cursor.rowcount}


# Product CRUD functions retained and expanded for ShopEase.
def get_all_products():
    return fetch_all("SELECT * FROM products WHERE is_active = 1 ORDER BY id")


def get_product_by_id(product_id):
    return fetch_one("SELECT * FROM products WHERE id = ? AND is_active = 1", (product_id,))


def add_product(name, description, price, category, stock):
    result = execute(
        "INSERT INTO products(name, description, price, category, stock) VALUES(?,?,?,?,?)",
        (name, description, price, category, stock)
    )
    return get_product_by_id(result["lastrowid"])


def update_product(product_id, name, description, price, category, stock):
    existing = get_product_by_id(product_id)
    if existing is None:
        return None
    execute("""
        UPDATE products SET name=?, description=?, price=?, category=?, stock=?
        WHERE id=?
    """, (name, description, price, category, stock, product_id))
    return get_product_by_id(product_id)


def delete_product(product_id):
    existing = get_product_by_id(product_id)
    if existing is None:
        return False
    # Soft delete protects historical order records and their product references.
    execute("UPDATE products SET is_active=0 WHERE id=?", (product_id,))
    return True


if __name__ == "__main__":
    init_db()
    print(f"ShopEase database ready: {DB_PATH}")
    print(f"Active products: {len(get_all_products())}")
