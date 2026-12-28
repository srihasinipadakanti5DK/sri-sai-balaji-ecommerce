import os
import sqlite3
from pathlib import Path

try:
    from . import db_adapter
except ImportError:
    import db_adapter


def _load_backend_env():
    """Load backend/.env without overriding explicit process environment variables."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            if key:
                os.environ.setdefault(key, val)
    except OSError:
        pass


_load_backend_env()

# Keep the existing database file. Do not delete this file when updating the backend.
_PROD_DB_PATH = (Path(__file__).resolve().parent / "shopease.db").resolve()
DB_PATH = Path(os.getenv("SHOPEASE_DB_PATH") or _PROD_DB_PATH)
if os.getenv("SHOPEASE_ENV", "").strip().lower() == "staging" and DB_PATH.resolve() == _PROD_DB_PATH:
    raise RuntimeError("Refusing to start staging process against the real business database (shopease.db).")

SAMPLE_PRODUCTS = [
    ("Wireless Headphones", "Over-ear Bluetooth headphones with active noise cancellation and 30-hour battery life.", 79.99, "Electronics", 25),
    ("Smart Watch", "Fitness and health tracker with heart-rate monitor, step counter, and notifications.", 149.99, "Electronics", 18),
    ("Running Shoes", "Lightweight breathable mesh running shoes with cushioned soles for daily training.", 89.50, "Footwear", 40),
    ("Laptop Backpack", "Water-resistant backpack with a padded 15-inch laptop sleeve and USB charging port.", 54.99, "Accessories", 30),
    ("Bluetooth Speaker", "Portable waterproof wireless speaker with deep bass and 12-hour playtime.", 45.00, "Electronics", 22),
]


def get_db_config():
    return db_adapter.resolve_db_config(sqlite_path=DB_PATH)


def get_db_engine() -> str:
    return get_db_config().engine


def init_db_pool():
    cfg = get_db_config()
    if cfg.engine == "postgresql":
        return db_adapter.init_pool(sqlite_path=DB_PATH)
    return None


def close_db_pool():
    db_adapter.close_pool()


def ping_db() -> bool:
    with get_connection() as conn:
        return db_adapter.ping_connection(conn)


def get_connection():
    if os.getenv("SHOPEASE_ENV", "").strip().lower() == "staging" and Path(DB_PATH).resolve() == _PROD_DB_PATH:
        raise RuntimeError("Refusing to connect staging process to the real business database (shopease.db).")
    return db_adapter.open_connection(sqlite_path=DB_PATH)


def init_db():
    """Create new ShopEase tables while preserving existing products and users."""
    if get_db_engine() == "postgresql":
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return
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
                variant_id INTEGER,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

        # Safe non-destructive migrations for order-related tables created by earlier lessons.
        order_columns = {row["name"] for row in conn.execute("PRAGMA table_info(orders)")}
        if "status" in order_columns and "order_status" not in order_columns:
            conn.execute("ALTER TABLE orders RENAME COLUMN status TO order_status")
        if "order_number" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN order_number TEXT")
        if "updated_at" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN updated_at TEXT")
        if "fulfillment_type" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN fulfillment_type TEXT NOT NULL DEFAULT 'home_delivery'")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_order_number ON orders(order_number)")

        order_item_columns = {row["name"] for row in conn.execute("PRAGMA table_info(order_items)")}
        if "price" in order_item_columns and "unit_price" not in order_item_columns:
            conn.execute("ALTER TABLE order_items RENAME COLUMN price TO unit_price")
        if "line_total" not in order_item_columns:
            conn.execute("ALTER TABLE order_items ADD COLUMN line_total REAL NOT NULL DEFAULT 0")

        tracking_columns = {row["name"] for row in conn.execute("PRAGMA table_info(order_tracking)")}
        if "description" in tracking_columns and "note" not in tracking_columns:
            conn.execute("ALTER TABLE order_tracking RENAME COLUMN description TO note")
        if "location" not in tracking_columns:
            conn.execute("ALTER TABLE order_tracking ADD COLUMN location TEXT")

        payment_columns = {row["name"] for row in conn.execute("PRAGMA table_info(payments)")}
        if "currency" not in payment_columns:
            conn.execute("ALTER TABLE payments ADD COLUMN currency TEXT NOT NULL DEFAULT 'INR'")
        if "signature_verified" not in payment_columns:
            conn.execute("ALTER TABLE payments ADD COLUMN signature_verified INTEGER NOT NULL DEFAULT 0")
        if "updated_at" not in payment_columns:
            conn.execute("ALTER TABLE payments ADD COLUMN updated_at TEXT")
        if "failure_reason" not in payment_columns:
            conn.execute("ALTER TABLE payments ADD COLUMN failure_reason TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS refunds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                payment_id INTEGER NOT NULL,
                provider TEXT NOT NULL,
                provider_refund_id TEXT,
                amount REAL NOT NULL,
                reason TEXT,
                status TEXT NOT NULL DEFAULT 'refund_pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY(payment_id) REFERENCES payments(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS webhook_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                event_id TEXT NOT NULL UNIQUE,
                event_type TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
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

        # Phase 4 Step 1: Safe additive grocery product fields, product_variants, and cart/order compatibility.
        product_columns = {row["name"] for row in conn.execute("PRAGMA table_info(products)")}
        if "brand" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN brand TEXT")
        if "image_url" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN image_url TEXT")
        if "mrp" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN mrp REAL")
        if "unit" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN unit TEXT DEFAULT 'piece'")
        if "sku" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN sku TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS product_variants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                sku TEXT UNIQUE,
                variant_name TEXT NOT NULL,
                unit TEXT NOT NULL DEFAULT 'piece',
                mrp REAL,
                price REAL NOT NULL CHECK(price >= 0),
                stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                low_stock_threshold INTEGER NOT NULL DEFAULT 5 CHECK(low_stock_threshold >= 0),
                is_default INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_variants_product ON product_variants(product_id)")

        variant_columns = {row["name"] for row in conn.execute("PRAGMA table_info(product_variants)")}
        if "low_stock_threshold" not in variant_columns:
            conn.execute(
                "ALTER TABLE product_variants ADD COLUMN low_stock_threshold INTEGER NOT NULL DEFAULT 5 CHECK(low_stock_threshold >= 0)"
            )

        conn.execute("""
            CREATE TABLE IF NOT EXISTS stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL,
                movement_type TEXT NOT NULL CHECK(movement_type IN (
                    'online_sale', 'online_cancellation', 'in_store_sale', 'restock', 'adjustment', 'return'
                )),
                quantity_change INTEGER NOT NULL CHECK(quantity_change <> 0),
                stock_before INTEGER NOT NULL CHECK(stock_before >= 0),
                stock_after INTEGER NOT NULL CHECK(stock_after >= 0),
                reason TEXT NOT NULL,
                reference_id TEXT,
                source_type TEXT,
                source_reference TEXT,
                notes TEXT,
                created_by INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE RESTRICT,
                FOREIGN KEY(variant_id) REFERENCES product_variants(id) ON DELETE RESTRICT,
                FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
            )
        """)
        sm_columns = {row["name"] for row in conn.execute("PRAGMA table_info(stock_movements)")}
        if "source_type" not in sm_columns:
            conn.execute("ALTER TABLE stock_movements ADD COLUMN source_type TEXT")
        if "source_reference" not in sm_columns:
            conn.execute("ALTER TABLE stock_movements ADD COLUMN source_reference TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_variant ON stock_movements(variant_id, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_product ON stock_movements(product_id, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_type ON stock_movements(movement_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_ref ON stock_movements(reference_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_movements_source ON stock_movements(source_type, source_reference)")
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_stock_movements_return_ref
            ON stock_movements(reference_id)
            WHERE movement_type='return' AND reference_id IS NOT NULL
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS in_store_sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_reference TEXT NOT NULL UNIQUE,
                payment_method TEXT NOT NULL CHECK(payment_method IN ('CASH', 'UPI', 'CARD')),
                total_amount REAL NOT NULL CHECK(total_amount >= 0),
                customer_name TEXT,
                notes TEXT,
                created_by INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE RESTRICT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_in_store_sales_created_by ON in_store_sales(created_by)")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS in_store_sale_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                variant_label TEXT NOT NULL,
                sku TEXT,
                unit_price REAL NOT NULL CHECK(unit_price >= 0),
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                line_total REAL NOT NULL CHECK(line_total >= 0),
                FOREIGN KEY(sale_id) REFERENCES in_store_sales(id) ON DELETE RESTRICT,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE RESTRICT,
                FOREIGN KEY(variant_id) REFERENCES product_variants(id) ON DELETE RESTRICT
            )
        """)
        sale_items_sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='in_store_sale_items'"
        ).fetchone()
        sale_items_sql = (sale_items_sql_row["sql"] or "") if sale_items_sql_row else ""
        if "FOREIGN KEY(sale_id) REFERENCES in_store_sales(id) ON DELETE CASCADE" in sale_items_sql:
            conn.execute("""
                CREATE TABLE in_store_sale_items_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    variant_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    variant_label TEXT NOT NULL,
                    sku TEXT,
                    unit_price REAL NOT NULL CHECK(unit_price >= 0),
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    line_total REAL NOT NULL CHECK(line_total >= 0),
                    FOREIGN KEY(sale_id) REFERENCES in_store_sales(id) ON DELETE RESTRICT,
                    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE RESTRICT,
                    FOREIGN KEY(variant_id) REFERENCES product_variants(id) ON DELETE RESTRICT
                )
            """)
            conn.execute("""
                INSERT INTO in_store_sale_items_new
                (id, sale_id, product_id, variant_id, product_name, variant_label, sku, unit_price, quantity, line_total)
                SELECT id, sale_id, product_id, variant_id, product_name, variant_label, sku, unit_price, quantity, line_total
                FROM in_store_sale_items
            """)
            conn.execute("DROP TABLE in_store_sale_items")
            conn.execute("ALTER TABLE in_store_sale_items_new RENAME TO in_store_sale_items")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_in_store_sale_items_sale ON in_store_sale_items(sale_id)")

        # Create one default variant per existing product (idempotent: skips products that already have variants).
        conn.execute("""
            INSERT INTO product_variants (product_id, sku, variant_name, unit, mrp, price, stock, is_default, is_active)
            SELECT p.id,
                   NULL,
                   'Standard',
                   COALESCE(NULLIF(TRIM(p.unit), ''), 'piece'),
                   NULL,
                   p.price,
                   COALESCE(p.stock, 0),
                   1,
                   COALESCE(p.is_active, 1)
            FROM products p
            WHERE NOT EXISTS (
                SELECT 1 FROM product_variants pv WHERE pv.product_id = p.id
            )
        """)

        order_item_columns = {row["name"] for row in conn.execute("PRAGMA table_info(order_items)")}
        if "variant_id" not in order_item_columns:
            conn.execute("ALTER TABLE order_items ADD COLUMN variant_id INTEGER REFERENCES product_variants(id)")
        if "variant_label" not in order_item_columns:
            conn.execute("ALTER TABLE order_items ADD COLUMN variant_label TEXT")
        if "sku" not in order_item_columns:
            conn.execute("ALTER TABLE order_items ADD COLUMN sku TEXT")

        cart_columns = {row["name"] for row in conn.execute("PRAGMA table_info(cart_items)")}
        cart_sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='cart_items'"
        ).fetchone()
        cart_sql = (cart_sql_row["sql"] or "") if cart_sql_row else ""
        if "variant_id" not in cart_columns or "UNIQUE(user_id, product_id)" in cart_sql:
            conn.execute("""
                CREATE TABLE cart_items_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    variant_id INTEGER,
                    quantity INTEGER NOT NULL DEFAULT 1 CHECK(quantity > 0),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE,
                    FOREIGN KEY(variant_id) REFERENCES product_variants(id) ON DELETE CASCADE
                )
            """)
            if "variant_id" in cart_columns:
                conn.execute("""
                    INSERT INTO cart_items_new (id, user_id, product_id, variant_id, quantity)
                    SELECT c.id,
                           c.user_id,
                           c.product_id,
                           COALESCE(
                               c.variant_id,
                               (SELECT pv.id FROM product_variants pv
                                WHERE pv.product_id = c.product_id
                                ORDER BY pv.is_default DESC, pv.id ASC LIMIT 1)
                           ),
                           c.quantity
                    FROM cart_items c
                """)
            else:
                conn.execute("""
                    INSERT INTO cart_items_new (id, user_id, product_id, variant_id, quantity)
                    SELECT c.id,
                           c.user_id,
                           c.product_id,
                           (SELECT pv.id FROM product_variants pv
                            WHERE pv.product_id = c.product_id
                            ORDER BY pv.is_default DESC, pv.id ASC LIMIT 1),
                           c.quantity
                    FROM cart_items c
                """)
            conn.execute("DROP TABLE cart_items")
            conn.execute("ALTER TABLE cart_items_new RENAME TO cart_items")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cart_user ON cart_items(user_id)")

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_cart_user_product_variant
            ON cart_items(user_id, product_id, COALESCE(variant_id, 0))
        """)

        # Keep categories synchronized with existing and newly added products.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                description TEXT
            )
        """)
        cat_columns = {row["name"] for row in conn.execute("PRAGMA table_info(categories)")}
        if "description" not in cat_columns:
            conn.execute("ALTER TABLE categories ADD COLUMN description TEXT")
        conn.execute("""
            INSERT OR IGNORE INTO categories(name)
            SELECT DISTINCT category FROM products
            WHERE category IS NOT NULL AND TRIM(category) <> ''
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS delivery_areas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                area_name TEXT NOT NULL,
                city TEXT NOT NULL DEFAULT 'Medak',
                postal_code TEXT NOT NULL,
                delivery_charge REAL NOT NULL DEFAULT 0 CHECK(delivery_charge >= 0),
                free_delivery_above REAL CHECK(free_delivery_above IS NULL OR free_delivery_above >= 0),
                is_active INTEGER NOT NULL DEFAULT 1,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_delivery_areas_name_pin
            ON delivery_areas(LOWER(TRIM(area_name)), TRIM(postal_code))
        """)
        # Seed only the store's own town (Medak, 502110) if no delivery areas exist yet.
        existing_area_count = conn.execute("SELECT COUNT(*) FROM delivery_areas").fetchone()[0]
        if existing_area_count == 0:
            conn.execute("""
                INSERT INTO delivery_areas(area_name, city, postal_code, delivery_charge, free_delivery_above, is_active, notes)
                VALUES('Medak Town', 'Medak', '502110', 49.0, 999.0, 1, 'Medak town standard delivery')
            """)

        # Phase 6 Step 6.11: Customer Discounts, Special Offers & Loyalty Rewards
        conn.execute("""
            CREATE TABLE IF NOT EXISTS discounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                code TEXT UNIQUE COLLATE NOCASE,
                discount_category TEXT NOT NULL CHECK(discount_category IN ('customer_bill','customer_product','product_offer','bill_offer')),
                customer_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
                product_id INTEGER REFERENCES products(id) ON DELETE RESTRICT,
                variant_id INTEGER REFERENCES product_variants(id) ON DELETE RESTRICT,
                discount_type TEXT NOT NULL CHECK(discount_type IN ('percentage','fixed')),
                discount_value REAL NOT NULL CHECK(discount_value >= 0),
                min_purchase_amount REAL NOT NULL DEFAULT 0 CHECK(min_purchase_amount >= 0),
                min_quantity INTEGER NOT NULL DEFAULT 1 CHECK(min_quantity >= 1),
                max_discount_amount REAL CHECK(max_discount_amount IS NULL OR max_discount_amount >= 0),
                start_date TEXT,
                end_date TEXT,
                max_uses INTEGER CHECK(max_uses IS NULL OR max_uses >= 1),
                used_count INTEGER NOT NULL DEFAULT 0 CHECK(used_count >= 0),
                channel TEXT NOT NULL DEFAULT 'both' CHECK(channel IN ('online','pos','both')),
                is_active INTEGER NOT NULL DEFAULT 1,
                reason TEXT,
                created_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS discount_targets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                discount_id INTEGER NOT NULL REFERENCES discounts(id) ON DELETE CASCADE,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                variant_id INTEGER REFERENCES product_variants(id) ON DELETE RESTRICT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS discount_redemptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                discount_id INTEGER NOT NULL REFERENCES discounts(id) ON DELETE RESTRICT,
                user_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
                order_id INTEGER REFERENCES orders(id) ON DELETE RESTRICT,
                in_store_sale_id INTEGER REFERENCES in_store_sales(id) ON DELETE RESTRICT,
                channel TEXT NOT NULL CHECK(channel IN ('online','pos')),
                discount_amount REAL NOT NULL CHECK(discount_amount >= 0),
                discount_name_snapshot TEXT NOT NULL,
                redeemed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS loyalty_settings (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                earning_enabled INTEGER NOT NULL DEFAULT 0,
                redemption_enabled INTEGER NOT NULL DEFAULT 0,
                points_per_amount REAL NOT NULL DEFAULT 0 CHECK(points_per_amount >= 0),
                spend_unit_amount REAL NOT NULL DEFAULT 100 CHECK(spend_unit_amount > 0),
                min_eligible_purchase REAL NOT NULL DEFAULT 0 CHECK(min_eligible_purchase >= 0),
                earning_channel TEXT NOT NULL DEFAULT 'both' CHECK(earning_channel IN ('online','pos','both')),
                earn_on_cancelled INTEGER NOT NULL DEFAULT 0,
                earn_on_refunded INTEGER NOT NULL DEFAULT 0,
                min_points_to_redeem INTEGER NOT NULL DEFAULT 0 CHECK(min_points_to_redeem >= 0),
                point_value_rupees REAL NOT NULL DEFAULT 0 CHECK(point_value_rupees >= 0),
                max_redeem_percent REAL NOT NULL DEFAULT 50 CHECK(max_redeem_percent >= 0 AND max_redeem_percent <= 100),
                max_redeem_amount REAL CHECK(max_redeem_amount IS NULL OR max_redeem_amount >= 0),
                allow_combine_with_discount INTEGER NOT NULL DEFAULT 0,
                points_expiry_days INTEGER CHECK(points_expiry_days IS NULL OR points_expiry_days >= 1),
                updated_by INTEGER REFERENCES users(id),
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            INSERT OR IGNORE INTO loyalty_settings(id, earning_enabled, redemption_enabled)
            VALUES(1, 0, 0)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS loyalty_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                entry_type TEXT NOT NULL CHECK(entry_type IN ('earn','redeem','reverse','adjust')),
                points_change INTEGER NOT NULL CHECK(points_change <> 0),
                rupee_value REAL NOT NULL DEFAULT 0,
                order_id INTEGER REFERENCES orders(id) ON DELETE RESTRICT,
                in_store_sale_id INTEGER REFERENCES in_store_sales(id) ON DELETE RESTRICT,
                reference_key TEXT UNIQUE,
                reason TEXT NOT NULL,
                created_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_loyalty_ledger_user ON loyalty_ledger(user_id, id DESC)")

        # Additive snapshot columns on orders and in_store_sales
        ord_cols = {row["name"] for row in conn.execute("PRAGMA table_info(orders)")}
        if "discount_id" not in ord_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN discount_id INTEGER")
        if "discount_name" not in ord_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN discount_name TEXT")
        if "loyalty_points_redeemed" not in ord_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN loyalty_points_redeemed INTEGER NOT NULL DEFAULT 0")
        if "loyalty_discount_amount" not in ord_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN loyalty_discount_amount REAL NOT NULL DEFAULT 0")

        pos_cols = {row["name"] for row in conn.execute("PRAGMA table_info(in_store_sales)")}
        if "customer_id" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN customer_id INTEGER REFERENCES users(id) ON DELETE RESTRICT")
        if "subtotal" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN subtotal REAL")
        if "discount_amount" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN discount_amount REAL NOT NULL DEFAULT 0")
        if "discount_id" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN discount_id INTEGER")
        if "discount_name" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN discount_name TEXT")
        if "loyalty_points_redeemed" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN loyalty_points_redeemed INTEGER NOT NULL DEFAULT 0")
        if "loyalty_discount_amount" not in pos_cols:
            conn.execute("ALTER TABLE in_store_sales ADD COLUMN loyalty_discount_amount REAL NOT NULL DEFAULT 0")

        # Phase 6 Step 6.12: Customer Notifications, Outbox, Preferences, Templates & Delivery Logs
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                notification_type TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'transactional' CHECK(category IN ('transactional','promotional')),
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                related_entity_type TEXT,
                related_entity_id INTEGER,
                action_url TEXT,
                idempotency_key TEXT UNIQUE,
                is_read INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0,1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                read_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notification_preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE RESTRICT,
                in_app_enabled INTEGER NOT NULL DEFAULT 1 CHECK(in_app_enabled IN (0,1)),
                email_enabled INTEGER NOT NULL DEFAULT 0 CHECK(email_enabled IN (0,1)),
                sms_enabled INTEGER NOT NULL DEFAULT 0 CHECK(sms_enabled IN (0,1)),
                whatsapp_enabled INTEGER NOT NULL DEFAULT 0 CHECK(whatsapp_enabled IN (0,1)),
                order_updates_enabled INTEGER NOT NULL DEFAULT 1 CHECK(order_updates_enabled IN (0,1)),
                payment_updates_enabled INTEGER NOT NULL DEFAULT 1 CHECK(payment_updates_enabled IN (0,1)),
                promotional_updates_enabled INTEGER NOT NULL DEFAULT 0 CHECK(promotional_updates_enabled IN (0,1)),
                loyalty_updates_enabled INTEGER NOT NULL DEFAULT 1 CHECK(loyalty_updates_enabled IN (0,1)),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notification_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_key TEXT NOT NULL,
                channel TEXT NOT NULL CHECK(channel IN ('in_app','email','sms','whatsapp')),
                category TEXT NOT NULL CHECK(category IN ('transactional','promotional')),
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(template_key, channel)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notification_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notification_id INTEGER REFERENCES notifications(id) ON DELETE SET NULL,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                channel TEXT NOT NULL CHECK(channel IN ('in_app','email','sms','whatsapp')),
                category TEXT NOT NULL DEFAULT 'transactional' CHECK(category IN ('transactional','promotional')),
                event_type TEXT NOT NULL,
                recipient TEXT,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','processing','sent','failed','permanently_failed','cancelled')),
                attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count >= 0),
                max_attempts INTEGER NOT NULL DEFAULT 3 CHECK(max_attempts >= 1),
                next_attempt_at TEXT,
                last_attempt_at TEXT,
                sent_at TEXT,
                provider_message_id TEXT,
                last_error TEXT,
                idempotency_key TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notification_delivery_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                outbox_id INTEGER NOT NULL REFERENCES notification_outbox(id) ON DELETE CASCADE,
                notification_id INTEGER REFERENCES notifications(id) ON DELETE SET NULL,
                channel TEXT NOT NULL CHECK(channel IN ('in_app','email','sms','whatsapp')),
                provider TEXT NOT NULL,
                result TEXT NOT NULL CHECK(result IN ('sent','failed','skipped')),
                provider_reference TEXT,
                error_detail TEXT,
                attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notification_announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                category TEXT NOT NULL CHECK(category IN ('transactional','promotional')),
                audience TEXT NOT NULL,
                channels TEXT NOT NULL,
                recipient_count INTEGER NOT NULL DEFAULT 0 CHECK(recipient_count >= 0),
                created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_type ON notifications(notification_type, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status_next ON notification_outbox(status, next_attempt_at, id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_user ON notification_outbox(user_id, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_delivery_logs_outbox ON notification_delivery_logs(outbox_id, id DESC)")

        default_templates = [
            ("order_placed", "in_app", "transactional",
             "Order {{order_number}} Placed",
             "Thank you for ordering from Sri Sai Balaji! Your order {{order_number}} has been received. Our store will confirm the next steps shortly."),
            ("order_confirmed", "in_app", "transactional",
             "Order {{order_number}} Confirmed",
             "Your order {{order_number}} has been confirmed by Sri Sai Balaji. {{note}}"),
            ("order_processing", "in_app", "transactional",
             "Order {{order_number}} Processing",
             "Your order {{order_number}} is being prepared at Sri Sai Balaji Kirana and General Stores. {{note}}"),
            ("order_packed", "in_app", "transactional",
             "Order {{order_number}} Packed",
             "Your order {{order_number}} has been packed and is awaiting dispatch. {{note}}"),
            ("order_shipped", "in_app", "transactional",
             "Order {{order_number}} Dispatched",
             "Your order {{order_number}} has been dispatched from Sri Sai Balaji. {{note}}"),
            ("out_for_delivery", "in_app", "transactional",
             "Order {{order_number}} Out for Delivery",
             "Your order {{order_number}} is out for delivery. Please contact the store if you need assistance. {{note}}"),
            ("order_delivered", "in_app", "transactional",
             "Order {{order_number}} Delivered",
             "Your order {{order_number}} has been delivered. Thank you for shopping with Sri Sai Balaji!"),
            ("ready_for_pickup", "in_app", "transactional",
             "Order {{order_number}} Ready for Pickup",
             "Your order {{order_number}} is ready for pickup at Sri Sai Balaji Kirana and General Stores, Medak. {{note}}"),
            ("order_picked_up", "in_app", "transactional",
             "Order {{order_number}} Picked Up",
             "Your order {{order_number}} has been picked up. Thank you for shopping with Sri Sai Balaji!"),
            ("order_cancelled", "in_app", "transactional",
             "Order {{order_number}} Cancelled",
             "Your order {{order_number}} has been cancelled. {{note}}"),
            ("delivery_timing_updated", "in_app", "transactional",
             "Update for Order {{order_number}}",
             "Store update for order {{order_number}}: {{note}}"),
            ("payment_success", "in_app", "transactional",
             "Payment Verified for {{order_number}}",
             "Your online payment of Rs. {{amount}} for order {{order_number}} has been verified successfully. Thank you for shopping with Sri Sai Balaji."),
            ("payment_failed", "in_app", "transactional",
             "Payment Failed for {{order_number}}",
             "Payment for order {{order_number}} could not be completed ({{reason}}). You can retry payment from My Orders."),
            ("cod_collected", "in_app", "transactional",
             "COD Payment Received for {{order_number}}",
             "Cash on Delivery payment of Rs. {{amount}} has been received for order {{order_number}}. Thank you!"),
            ("refund_processing", "in_app", "transactional",
             "Refund Processing for {{order_number}}",
             "A refund of Rs. {{amount}} for order {{order_number}} has been initiated and is currently processing."),
            ("refund_succeeded", "in_app", "transactional",
             "Refund Completed for {{order_number}}",
             "Your refund of Rs. {{amount}} for order {{order_number}} has been successfully processed. Please check your original payment method for the credit."),
            ("refund_failed", "in_app", "transactional",
             "Refund Failed for {{order_number}}",
             "Your refund of Rs. {{amount}} for order {{order_number}} could not be processed. Please contact Sri Sai Balaji store for assistance."),
            ("discount_offer", "in_app", "promotional",
             "Special Offer: {{offer_name}}",
             "{{offer_summary}}"),
            ("loyalty_earned", "in_app", "transactional",
             "Earned {{points}} Loyalty Points",
             "You earned {{points}} Sri Sai Balaji loyalty points ({{reason}}). Current balance: {{balance}} points."),
            ("loyalty_redeemed", "in_app", "transactional",
             "Redeemed {{points}} Loyalty Points",
             "You redeemed {{points}} loyalty points worth Rs. {{rupee_value}}. Current balance: {{balance}} points."),
            ("loyalty_reversed", "in_app", "transactional",
             "Loyalty Points Updated",
             "Your loyalty points were updated by {{points_delta}} points ({{reason}}). Current balance: {{balance}} points."),
            ("announcement", "in_app", "promotional",
             "{{title}}",
             "{{message}}"),
        ]
        for tkey, chan, cat, subj, body in default_templates:
            conn.execute("""
                INSERT OR IGNORE INTO notification_templates(template_key, channel, category, subject, body, is_active)
                VALUES(?, ?, ?, ?, ?, 1)
            """, (tkey, chan, cat, subj, body))

        # Phase 6 Step 6.13: Customer Support Desk & Admin Customer Notes
        conn.execute("""
            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_number TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                order_id INTEGER REFERENCES orders(id) ON DELETE RESTRICT,
                category TEXT NOT NULL CHECK(category IN (
                    'order_issue','delivery_issue','store_pickup_issue',
                    'payment_issue','refund_issue','product_issue',
                    'missing_or_damaged_item','account_issue','discount_or_loyalty_issue','other'
                )),
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                contact_preference TEXT NOT NULL DEFAULT 'in_app',
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN (
                    'open','in_progress','waiting_for_customer','resolved','closed'
                )),
                assigned_to INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS support_ticket_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER NOT NULL REFERENCES support_tickets(id) ON DELETE RESTRICT,
                sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                message TEXT NOT NULL,
                is_internal_note INTEGER NOT NULL DEFAULT 0 CHECK(is_internal_note IN (0,1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_customer_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                note TEXT NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_tickets_user ON support_tickets(user_id, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_tickets_status ON support_tickets(status, updated_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_messages_ticket ON support_ticket_messages(ticket_id, id ASC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_customer_notes_cust ON admin_customer_notes(customer_id, id DESC)")

        # Phase 6 Step 6.14: Store Settings & Business Configuration
        conn.execute("""
            CREATE TABLE IF NOT EXISTS store_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                setting_key TEXT NOT NULL UNIQUE,
                setting_value TEXT NOT NULL DEFAULT '',
                setting_type TEXT NOT NULL CHECK(setting_type IN ('string','boolean','number','json')),
                is_public INTEGER NOT NULL DEFAULT 1 CHECK(is_public IN (0,1)),
                updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS store_settings_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                setting_key TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                changed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_store_settings_audit_key ON store_settings_audit(setting_key, id DESC)")

        default_hours = (
            '{"monday":{"is_open":false,"open":"","close":"","note":""},'
            '"tuesday":{"is_open":false,"open":"","close":"","note":""},'
            '"wednesday":{"is_open":false,"open":"","close":"","note":""},'
            '"thursday":{"is_open":false,"open":"","close":"","note":""},'
            '"friday":{"is_open":false,"open":"","close":"","note":""},'
            '"saturday":{"is_open":false,"open":"","close":"","note":""},'
            '"sunday":{"is_open":false,"open":"","close":"","note":""}}'
        )
        default_store_settings = [
            ("business_name", "Sri Sai Balaji Kirana and General Stores", "string", 1),
            ("brand_name", "Sri Sai Balaji", "string", 1),
            ("logo_url", "", "string", 1),
            ("store_description", "Fresh groceries, grains, cooking essentials, and household items in Medak, Telangana.", "string", 1),
            ("address", "Medak, Telangana", "string", 1),
            ("city", "Medak", "string", 1),
            ("state", "Telangana", "string", 1),
            ("postal_code", "502110", "string", 1),
            ("country", "India", "string", 1),
            ("contact_phone", "", "string", 1),
            ("support_email", "", "string", 1),
            ("website_url", "", "string", 1),
            ("timezone", "Asia/Kolkata", "string", 1),
            ("hours_configured", "false", "boolean", 1),
            ("operating_hours", default_hours, "json", 1),
            ("allow_new_orders", "true", "boolean", 1),
            ("home_delivery_enabled", "true", "boolean", 1),
            ("store_pickup_enabled", "true", "boolean", 1),
            ("min_order_amount", "0", "number", 1),
            ("max_order_amount", "0", "number", 1),
            ("delivery_info_notice", "Serving Medak town and configured nearby villages.", "string", 1),
            ("delivery_timing_notice", "Delivery timing will be confirmed by the store after receiving your order.", "string", 1),
            ("pickup_address", "Sri Sai Balaji Kirana and General Stores, Store Pickup Counter, Medak, Telangana - 502110", "string", 1),
            ("pickup_instructions", "Bring your order number when collecting your order from the store counter.", "string", 1),
            ("cod_enabled", "true", "boolean", 1),
            ("razorpay_enabled", "true", "boolean", 1),
            ("pos_cash_enabled", "true", "boolean", 0),
            ("pos_upi_enabled", "true", "boolean", 0),
            ("pos_card_enabled", "true", "boolean", 0),
            ("order_confirmation_notice", "Thank you for ordering from Sri Sai Balaji! Our store will confirm the next steps shortly.", "string", 1),
            ("store_processing_notice", "", "string", 1),
            ("support_contact_instructions", "Use the Support Desk in your account for any order assistance.", "string", 1),
            ("invoice_business_name", "Sri Sai Balaji Kirana and General Stores", "string", 0),
            ("invoice_legal_name", "", "string", 0),
            ("invoice_address", "Medak, Telangana - 502110, India", "string", 0),
            ("invoice_state", "Telangana", "string", 0),
            ("invoice_state_code", "36", "string", 0),
            ("invoice_contact", "", "string", 0),
            ("invoice_gstin", "", "string", 0),
            ("invoice_tax_enabled", "false", "boolean", 0),
            ("invoice_prefix", "INV-SHP-", "string", 0),
            ("invoice_fy_format", "YYYY-YY", "string", 0),
            ("invoice_footer", "Thank you for shopping with Sri Sai Balaji Kirana and General Stores.", "string", 0),
            ("invoice_terms", "", "string", 0),
            ("delivery_policy", "", "string", 1),
            ("pickup_policy", "", "string", 1),
            ("cancellation_policy", "", "string", 1),
            ("return_policy", "", "string", 1),
            ("refund_policy", "", "string", 1),
            ("privacy_policy_url", "", "string", 1),
            ("terms_url", "", "string", 1),
        ]
        for skey, sval, stype, is_pub in default_store_settings:
            conn.execute("""
                INSERT OR IGNORE INTO store_settings(setting_key, setting_value, setting_type, is_public)
                VALUES(?, ?, ?, ?)
            """, (skey, sval, stype, is_pub))

        # Phase 6 Step 6.15: Homepage Content Management & Public Website Pages
        conn.execute("""
            CREATE TABLE IF NOT EXISTS homepage_content (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section_key TEXT NOT NULL UNIQUE,
                heading TEXT NOT NULL DEFAULT '',
                subheading TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                image_url TEXT NOT NULL DEFAULT '',
                mobile_image_url TEXT NOT NULL DEFAULT '',
                primary_btn_text TEXT NOT NULL DEFAULT '',
                primary_btn_url TEXT NOT NULL DEFAULT '',
                secondary_btn_text TEXT NOT NULL DEFAULT '',
                secondary_btn_url TEXT NOT NULL DEFAULT '',
                selected_ids_json TEXT NOT NULL DEFAULT '[]',
                is_enabled INTEGER NOT NULL DEFAULT 1 CHECK(is_enabled IN (0,1)),
                display_order INTEGER NOT NULL DEFAULT 0 CHECK(display_order >= 0),
                updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS homepage_banners (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                image_url TEXT NOT NULL DEFAULT '',
                button_text TEXT NOT NULL DEFAULT '',
                button_url TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                start_date TEXT,
                end_date TEXT,
                display_order INTEGER NOT NULL DEFAULT 0 CHECK(display_order >= 0),
                updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS content_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                is_published INTEGER NOT NULL DEFAULT 1 CHECK(is_published IN (0,1)),
                updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS faqs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                display_order INTEGER NOT NULL DEFAULT 0 CHECK(display_order >= 0),
                updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_homepage_banners_active_order ON homepage_banners(is_active, display_order, id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_faqs_active_order ON faqs(is_active, display_order, id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_content_pages_slug ON content_pages(slug, is_published)")

        default_homepage_sections = [
            (
                "hero",
                "Sri Sai Balaji Kirana & General Stores",
                "Medak, Telangana – 502110",
                "Fresh groceries, grains, cooking essentials, and household items in Medak, Telangana – 502110. Shop online with live store stock.",
                "", "", "Browse Catalog", "#catalog", "Customer Support", "/support", "[]", 1, 1
            ),
            (
                "featured_categories",
                "Shop by Category",
                "",
                "Explore grocery and general-store categories available at Sri Sai Balaji.",
                "", "", "", "", "", "", "[]", 1, 2
            ),
            (
                "featured_products",
                "Featured Products",
                "",
                "Selected items currently available in our store.",
                "", "", "", "", "", "", "[]", 1, 3
            ),
            (
                "store_intro",
                "About Sri Sai Balaji",
                "",
                "Sri Sai Balaji Kirana and General Stores serves Medak and configured nearby areas with groceries and daily essentials using shared online and counter inventory.",
                "", "", "Learn More", "/about", "", "", "[]", 1, 4
            ),
            (
                "delivery_pickup_info",
                "Delivery & Store Pickup",
                "",
                "Home delivery is available in configured serviceable areas, and store pickup is available at our Medak counter. Delivery timing will be confirmed by the store after receiving your order.",
                "", "", "Delivery Policy", "/delivery-policy", "", "", "[]", 1, 5
            ),
            (
                "why_shop_with_us",
                "Store Highlights",
                "",
                "Shared live inventory between our physical counter and online store, transparent pricing, and dedicated store support.",
                "", "", "View FAQs", "/faq", "", "", "[]", 1, 6
            ),
            (
                "support_contact",
                "Need Help with an Order?",
                "",
                "Contact Sri Sai Balaji Customer Support for assistance with orders, delivery, store pickup, payments, or refunds.",
                "", "", "Contact Us", "/contact", "Open Support Desk", "/support", "[]", 1, 7
            ),
        ]
        for row in default_homepage_sections:
            conn.execute("""
                INSERT OR IGNORE INTO homepage_content(
                    section_key, heading, subheading, description, image_url, mobile_image_url,
                    primary_btn_text, primary_btn_url, secondary_btn_text, secondary_btn_url,
                    selected_ids_json, is_enabled, display_order
                )
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, row)

        default_pages = [
            (
                "about",
                "About Sri Sai Balaji Kirana and General Stores",
                "Sri Sai Balaji Kirana and General Stores (public brand: Sri Sai Balaji) is located in Medak, Telangana – 502110.\n\nWe offer groceries, grains, cooking essentials, snacks, and everyday household products with shared online and physical-store inventory.",
                1,
            ),
            (
                "contact",
                "Contact Sri Sai Balaji",
                "Reach out to Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110 using the configured store contact details below or through our online Support Desk.",
                1,
            ),
            (
                "delivery-policy",
                "Delivery & Store Pickup Policy",
                "1. Home delivery is available only in configured serviceable areas and PIN codes.\n2. Applicable delivery charges are calculated on the backend based on the selected serviceable delivery area.\n3. Delivery timing will be confirmed by the store after receiving your order.\n4. Store pickup at Sri Sai Balaji Kirana and General Stores, Medak is available when enabled in store settings.",
                1,
            ),
            (
                "return-policy",
                "Return & Refund Policy",
                "Please contact store support for assistance with returns, cancellations, and refund-related questions.",
                1,
            ),
            (
                "cancellation-policy",
                "Order Cancellation Policy",
                "Eligible orders can be cancelled online before they are packed or dispatched. Please contact store support for assistance with cancellations or refund-related questions.",
                1,
            ),
            (
                "privacy-policy",
                "Privacy Policy",
                "Sri Sai Balaji Kirana and General Stores collects only the account, address, and order details necessary to fulfill your orders and support requests.",
                1,
            ),
            (
                "terms",
                "Terms and Conditions",
                "Orders placed on Sri Sai Balaji are subject to product availability, serviceable delivery areas, and store confirmation.",
                1,
            ),
        ]
        for slug, title, content, is_pub in default_pages:
            conn.execute("""
                INSERT OR IGNORE INTO content_pages(slug, title, content, is_published)
                VALUES(?, ?, ?, ?)
            """, (slug, title, content, is_pub))

        faq_count = conn.execute("SELECT COUNT(*) FROM faqs").fetchone()[0]
        if faq_count == 0:
            default_faqs = [
                ("How do I place an order?", "Browse products, select your preferred package size, add items to your cart, and complete checkout using Home Delivery or Store Pickup.", 1, 1),
                ("How are delivery charges calculated?", "Delivery charges depend on the configured serviceable delivery area for your address and are calculated on the backend at checkout.", 1, 2),
                ("When will my order be delivered?", "Delivery timing will be confirmed by the store after receiving your order.", 1, 3),
                ("What payment methods are supported?", "Enabled payment methods (Cash on Delivery and/or Razorpay online payment) are shown at checkout.", 1, 4),
                ("How can I track my order or contact support?", "Visit My Orders to view live order tracking, or open the Support Desk from your account to send a message to our store team.", 1, 5),
            ]
            for q, a, active, order_idx in default_faqs:
                conn.execute("""
                    INSERT INTO faqs(question, answer, is_active, display_order)
                    VALUES(?, ?, ?, ?)
                """, (q, a, active, order_idx))

        # Phase 6 Step 6.16: Admin Staff Users, Roles & Permissions (RBAC)
        user_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        if "must_change_password" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role_key TEXT NOT NULL UNIQUE,
                role_name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                is_system_role INTEGER NOT NULL DEFAULT 1 CHECK(is_system_role IN (0,1)),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                permission_key TEXT NOT NULL UNIQUE,
                module TEXT NOT NULL,
                description TEXT NOT NULL,
                is_sensitive INTEGER NOT NULL DEFAULT 0 CHECK(is_sensitive IN (0,1))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS role_permissions (
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(role_id, permission_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_roles (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
                assigned_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, role_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rbac_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                target_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                action TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_roles_user ON user_roles(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rbac_audit_created ON rbac_audit_logs(id DESC)")

        rbac_permissions = [
            ("dashboard.view", "dashboard", "View admin dashboard overview", 0),
            ("products.view", "products", "View admin product catalog", 0),
            ("products.create", "products", "Create new products", 0),
            ("products.update", "products", "Edit product details and prices", 1),
            ("products.deactivate", "products", "Activate or deactivate products", 1),
            ("categories.manage", "categories", "Create and edit categories", 0),
            ("variants.view", "variants", "View product variants", 0),
            ("variants.manage", "variants", "Create, edit, and toggle variants", 1),
            ("inventory.view", "inventory", "View stock levels, low stock, and movements", 0),
            ("inventory.restock", "inventory", "Record supplier restocking", 0),
            ("inventory.adjust", "inventory", "Perform manual stock adjustments", 1),
            ("inventory.return", "inventory", "Record sellable stock returns", 1),
            ("pos.view", "pos", "Access Physical Store POS", 0),
            ("pos.create_sale", "pos", "Create physical counter POS sales", 0),
            ("pos.view_history", "pos", "View POS sales history", 0),
            ("orders.view", "orders", "List online orders", 0),
            ("orders.view_details", "orders", "View full online order details", 0),
            ("orders.update_status", "orders", "Update order fulfillment status", 0),
            ("orders.add_notes", "orders", "Add store-confirmed timing/tracking notes", 0),
            ("orders.cancel", "orders", "Cancel online orders and restore stock", 1),
            ("payments.view", "payments", "View payment and refund history", 0),
            ("payments.cod_collect", "payments", "Mark COD payments as collected/failed", 1),
            ("payments.refund", "payments", "Initiate Razorpay refunds", 1),
            ("invoices.view", "invoices", "View invoices and document history", 0),
            ("invoices.download", "invoices", "Download and print invoice PDFs", 0),
            ("invoices.manage_config", "invoices", "Configure invoice numbering and business details", 1),
            ("receipts.view", "receipts", "View payment, COD, POS, and refund receipts", 0),
            ("receipts.download", "receipts", "Download and print receipt PDFs", 0),
            ("customers.view", "customers", "View customer list, profiles, and orders", 0),
            ("customers.update", "customers", "Activate or deactivate customer accounts", 1),
            ("customers.add_notes", "customers", "View and add internal customer notes", 0),
            ("support.view", "support", "View customer support tickets", 0),
            ("support.reply", "support", "Reply to customer support tickets", 0),
            ("support.assign", "support", "Assign support tickets to staff", 0),
            ("support.manage_status", "support", "Update support ticket lifecycle status", 0),
            ("support.internal_notes", "support", "Create and read internal support notes", 0),
            ("discounts.view", "discounts", "View discounts and redemptions", 0),
            ("discounts.manage", "discounts", "Create, edit, and toggle discounts", 1),
            ("loyalty.view", "loyalty", "View loyalty settings and customer balances", 0),
            ("loyalty.manage", "loyalty", "Configure loyalty earning/redemption rules", 1),
            ("reports.view", "reports", "View business sales and revenue reports", 0),
            ("reports.export", "reports", "Export reports as CSV", 1),
            ("notifications.view", "notifications", "View notification history, outbox, and templates", 0),
            ("notifications.manage", "notifications", "Send announcements, edit templates, retry outbox", 1),
            ("content.view", "content", "View homepage content, banners, pages, and FAQs", 0),
            ("content.manage", "content", "Edit and publish homepage content, banners, pages, FAQs", 1),
            ("delivery.view", "delivery", "View delivery areas and charges", 0),
            ("delivery.manage", "delivery", "Create, edit, and toggle delivery areas", 1),
            ("settings.view", "settings", "View store settings and audit log", 0),
            ("settings.manage", "settings", "Modify store settings and business configuration", 1),
            ("staff.view", "staff", "View staff users and their roles", 0),
            ("staff.create", "staff", "Create new staff accounts", 1),
            ("staff.update", "staff", "Update staff profile details", 1),
            ("staff.deactivate", "staff", "Deactivate or reactivate staff accounts", 1),
            ("staff.assign_roles", "staff", "Assign or change staff roles", 1),
            ("roles.view", "roles", "View roles and permission matrix", 0),
            ("roles.manage_permissions", "roles", "Modify role permissions", 1),
        ]
        for pkey, mod, desc, sens in rbac_permissions:
            conn.execute("""
                INSERT OR IGNORE INTO permissions(permission_key, module, description, is_sensitive)
                VALUES(?, ?, ?, ?)
            """, (pkey, mod, desc, sens))

        system_roles = [
            ("owner", "Owner", "Full business, settings, financial, and staff administration access.", 1, 1),
            ("manager", "Manager", "Operational management across catalog, inventory, orders, POS, support, and reports.", 1, 1),
            ("inventory_staff", "Inventory Staff", "View products/variants and manage restocks, adjustments, and returns.", 1, 1),
            ("order_staff", "Order Staff", "View online orders, update order status, and add delivery/pickup notes.", 1, 1),
            ("pos_cashier", "POS Cashier", "Create physical-store POS bills and view catalog items for billing.", 1, 1),
            ("support_staff", "Support Staff", "Handle customer support tickets and view customer support context.", 1, 1),
        ]
        for rkey, rname, rdesc, sys_r, act in system_roles:
            conn.execute("""
                INSERT OR IGNORE INTO roles(role_key, role_name, description, is_system_role, is_active)
                VALUES(?, ?, ?, ?, ?)
            """, (rkey, rname, rdesc, sys_r, act))

        # Seed default role_permissions only if a role has zero permissions yet (preserving admin customizations).
        all_perm_ids = {r["permission_key"]: r["id"] for r in conn.execute("SELECT id, permission_key FROM permissions").fetchall()}
        role_ids = {r["role_key"]: r["id"] for r in conn.execute("SELECT id, role_key FROM roles").fetchall()}

        default_matrix = {
            "owner": list(all_perm_ids.keys()),
            "manager": [
                k for k in all_perm_ids.keys()
                if not k.startswith("staff.") and not k.startswith("roles.") and k not in ("settings.manage", "payments.refund")
            ],
            "inventory_staff": [
                "dashboard.view", "products.view", "variants.view",
                "inventory.view", "inventory.restock", "inventory.adjust", "inventory.return",
            ],
            "order_staff": [
                "dashboard.view", "orders.view", "orders.view_details",
                "orders.update_status", "orders.add_notes", "delivery.view",
            ],
            "pos_cashier": [
                "dashboard.view", "products.view", "variants.view",
                "pos.view", "pos.create_sale", "pos.view_history", "discounts.view",
            ],
            "support_staff": [
                "dashboard.view", "support.view", "support.reply", "support.assign",
                "support.manage_status", "support.internal_notes",
                "customers.view", "orders.view", "orders.view_details",
            ],
        }
        for rkey, pkeys in default_matrix.items():
            rid = role_ids.get(rkey)
            if rid is None:
                continue
            existing_cnt = conn.execute("SELECT COUNT(*) FROM role_permissions WHERE role_id=?", (rid,)).fetchone()[0]
            if existing_cnt == 0:
                for pk in pkeys:
                    pid = all_perm_ids.get(pk)
                    if pid is not None:
                        conn.execute(
                            "INSERT OR IGNORE INTO role_permissions(role_id, permission_id) VALUES(?, ?)",
                            (rid, pid),
                        )

        # Safely migrate existing legacy admin users to the 'owner' role without changing customers.
        owner_role_id = role_ids.get("owner")
        if owner_role_id is not None:
            legacy_admins = conn.execute("SELECT id FROM users WHERE role='admin'").fetchall()
            for adm in legacy_admins:
                has_role = conn.execute("SELECT 1 FROM user_roles WHERE user_id=?", (adm["id"],)).fetchone()
                if has_role is None:
                    conn.execute(
                        "INSERT OR IGNORE INTO user_roles(user_id, role_id) VALUES(?, ?)",
                        (adm["id"], owner_role_id),
                    )

        # Phase 6 Step 6.17: Invoices & POS Receipts Snapshots
        inv_cols = {row["name"] for row in conn.execute("PRAGMA table_info(invoices)")}
        for col in (
            "business_name_snapshot",
            "business_address_snapshot",
            "business_contact_snapshot",
            "gstin_snapshot",
            "footer_snapshot",
            "terms_snapshot",
            "document_type",
            "customer_name_snapshot",
            "customer_address_snapshot",
            "customer_phone_snapshot",
            "state_snapshot",
            "state_code_snapshot",
            "payment_status_snapshot",
            "fulfillment_type_snapshot",
        ):
            if col not in inv_cols:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        for num_col in (
            "subtotal_snapshot",
            "discount_snapshot",
            "delivery_charge_snapshot",
            "tax_amount_snapshot",
            "grand_total_snapshot",
        ):
            if num_col not in inv_cols:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {num_col} REAL NOT NULL DEFAULT 0")
        if "is_gst_invoice" not in inv_cols:
            conn.execute("ALTER TABLE invoices ADD COLUMN is_gst_invoice INTEGER NOT NULL DEFAULT 0")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS document_sequences (
                doc_key TEXT NOT NULL,
                financial_year TEXT NOT NULL,
                last_seq INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (doc_key, financial_year)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payment_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_number TEXT NOT NULL UNIQUE,
                receipt_type TEXT NOT NULL CHECK(receipt_type IN ('online_payment','cod_collection','pos_payment','refund_confirmation')),
                order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
                in_store_sale_id INTEGER REFERENCES in_store_sales(id) ON DELETE RESTRICT,
                payment_id INTEGER REFERENCES payments(id) ON DELETE SET NULL,
                refund_id INTEGER REFERENCES refunds(id) ON DELETE SET NULL,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'INR',
                payment_method TEXT NOT NULL,
                provider_reference TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'issued',
                issued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pay_rcpt_payment ON payment_receipts(receipt_type, payment_id) WHERE payment_id IS NOT NULL")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pay_rcpt_refund ON payment_receipts(receipt_type, refund_id) WHERE refund_id IS NOT NULL")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pay_rcpt_pos ON payment_receipts(receipt_type, in_store_sale_id) WHERE in_store_sale_id IS NOT NULL")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pay_rcpt_cod_order ON payment_receipts(receipt_type, order_id) WHERE order_id IS NOT NULL AND payment_id IS NULL AND refund_id IS NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pay_rcpt_user ON payment_receipts(user_id, id DESC)")

        # Ensure owner/manager/pos_cashier receive new Phase 6.17 permissions on existing DBs
        for rkey, extra_perms in (
            ("owner", ("invoices.view", "invoices.download", "invoices.manage_config", "receipts.view", "receipts.download")),
            ("manager", ("invoices.view", "invoices.download", "receipts.view", "receipts.download")),
            ("pos_cashier", ("receipts.view", "receipts.download")),
        ):
            rid = role_ids.get(rkey)
            if rid is not None:
                for pk in extra_perms:
                    pid = all_perm_ids.get(pk)
                    if pid is not None:
                        conn.execute(
                            "INSERT OR IGNORE INTO role_permissions(role_id, permission_id) VALUES(?, ?)",
                            (rid, pid),
                        )

        conn.execute("""
            CREATE TABLE IF NOT EXISTS pos_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                in_store_sale_id INTEGER NOT NULL UNIQUE REFERENCES in_store_sales(id) ON DELETE RESTRICT,
                receipt_number TEXT NOT NULL UNIQUE,
                business_name_snapshot TEXT NOT NULL DEFAULT '',
                business_address_snapshot TEXT NOT NULL DEFAULT '',
                business_contact_snapshot TEXT NOT NULL DEFAULT '',
                gstin_snapshot TEXT NOT NULL DEFAULT '',
                footer_snapshot TEXT NOT NULL DEFAULT '',
                terms_snapshot TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pos_receipts_sale ON pos_receipts(in_store_sale_id)")

        # Phase 9 Gate 9B: Additive multilingual schema (backward-compatible)
        def _ensure_column(table: str, col: str, ddl_type: str) -> None:
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl_type}")

        _ensure_column("users", "preferred_language", "TEXT NOT NULL DEFAULT 'te-IN'")
        _ensure_column("products", "name_te", "TEXT")
        _ensure_column("products", "description_te", "TEXT")
        _ensure_column("categories", "name_te", "TEXT")
        _ensure_column("categories", "description_te", "TEXT")
        _ensure_column("delivery_areas", "area_name_te", "TEXT")
        _ensure_column("homepage_content", "heading_te", "TEXT")
        _ensure_column("homepage_content", "subheading_te", "TEXT")
        _ensure_column("homepage_content", "description_te", "TEXT")
        _ensure_column("homepage_content", "primary_btn_text_te", "TEXT")
        _ensure_column("homepage_content", "secondary_btn_text_te", "TEXT")
        _ensure_column("content_pages", "title_te", "TEXT")
        _ensure_column("content_pages", "content_te", "TEXT")
        _ensure_column("faqs", "question_te", "TEXT")
        _ensure_column("faqs", "answer_te", "TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS notification_template_translations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_key TEXT NOT NULL,
                channel TEXT NOT NULL CHECK(channel IN ('in_app','email','sms','whatsapp')),
                language TEXT NOT NULL CHECK(language IN ('te-IN','en-IN')),
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(template_key, channel, language)
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_notif_tpl_trans_lookup "
            "ON notification_template_translations(template_key, channel, language)"
        )

        te_notification_seeds = [
            ("order_placed", "in_app", "ఆర్డర్ నిర్ధారించబడింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} (₹{{total}}) శ్రీ సాయి బాలాజీ కిరాణా మరియు జనరల్ స్టోర్స్ వద్ద నమోదైంది."),
            ("order_confirmed", "in_app", "ఆర్డర్ నిర్ధారించబడింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} స్టోర్ ద్వారా నిర్ధారించబడింది. {{note}}"),
            ("order_processing", "in_app", "ఆర్డర్ సిద్ధమవుతోంది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} ప్యాకింగ్ కోసం సిద్ధమవుతోంది. {{note}}"),
            ("order_packed", "in_app", "ఆర్డర్ ప్యాక్ చేయబడింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} ప్యాక్ చేయబడింది. {{note}}"),
            ("order_shipped", "in_app", "ఆర్డర్ పంపబడింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} పంపబడింది. {{note}}"),
            ("out_for_delivery", "in_app", "డెలివరీకి బయలుదేరింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} డెలివరీ కోసం బయలుదేరింది. {{note}}"),
            ("order_delivered", "in_app", "ఆర్డర్ డెలివరీ అయింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} డెలివరీ చేయబడింది. శ్రీ సాయి బాలాజీ స్టోర్స్‌లో కొనుగోలు చేసినందుకు ధన్యవాదాలు!"),
            ("ready_for_pickup", "in_app", "పికప్ కోసం సిద్ధం: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} స్టోర్ కౌంటర్ వద్ద పికప్ కోసం సిద్ధంగా ఉంది. {{note}}"),
            ("order_picked_up", "in_app", "ఆర్డర్ పికప్ పూర్తయింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} స్టోర్ నుండి తీసుకోబడింది. ధన్యవాదాలు!"),
            ("order_cancelled", "in_app", "ఆర్డర్ రద్దు చేయబడింది: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} రద్దు చేయబడింది. {{note}}"),
            ("delivery_timing_updated", "in_app", "డెలివరీ సమయం సమాచారం: {{order_number}}",
             "మీ ఆర్డర్ {{order_number}} డెలివరీ సమయం స్టోర్ ద్వారా నిర్ధారించబడింది: {{note}}"),
            ("payment_success", "in_app", "చెల్లింపు విజయవంతమైంది: {{order_number}}",
             "ఆర్డర్ {{order_number}} కోసం ₹{{amount}} చెల్లింపు విజయవంతంగా అందింది."),
            ("payment_failed", "in_app", "చెల్లింపు విఫలమైంది: {{order_number}}",
             "ఆర్డర్ {{order_number}} కోసం ₹{{amount}} చెల్లింపు పూర్తికాలేదు. దయచేసి మళ్లీ ప్రయత్నించండి."),
            ("cod_collected", "in_app", "నగదు చెల్లింపు అందింది: {{order_number}}",
             "ఆర్డర్ {{order_number}} కోసం ₹{{amount}} నగదు చెల్లింపు అందింది."),
            ("refund_processing", "in_app", "రీఫండ్ ప్రాసెస్ అవుతోంది: {{order_number}}",
             "ఆర్డర్ {{order_number}} కోసం ₹{{amount}} రీఫండ్ ప్రారంభించబడింది."),
            ("refund_succeeded", "in_app", "రీఫండ్ విజయవంతమైంది: {{order_number}}",
             "ఆర్డర్ {{order_number}} కోసం ₹{{amount}} రీఫండ్ ప్రాసెస్ చేయబడింది."),
            ("refund_failed", "in_app", "రీఫండ్ విఫలమైంది: {{order_number}}",
             "ఆర్డర్ {{order_number}} కోసం ₹{{amount}} రీఫండ్ పూర్తికాలేదు. దయచేసి స్టోర్‌ను సంప్రదించండి."),
            ("discount_offer", "in_app", "ప్రత్యేక తగ్గింపు ఆఫర్: {{title}}",
             "{{message}}"),
            ("loyalty_earned", "in_app", "{{points}} లాయల్టీ పాయింట్లు వచ్చాయి",
             "మీరు {{points}} శ్రీ సాయి బాలాజీ లాయల్టీ పాయింట్లు పొందారు. ప్రస్తుత బ్యాలెన్స్: {{balance}}."),
            ("loyalty_redeemed", "in_app", "{{points}} లాయల్టీ పాయింట్లు వినియోగించబడ్డాయి",
             "మీరు ₹{{rupee_value}} విలువైన {{points}} లాయల్టీ పాయింట్లను వినియోగించారు. ప్రస్తుత బ్యాలెన్స్: {{balance}}."),
            ("loyalty_reversed", "in_app", "లాయల్టీ పాయింట్లు సర్దుబాటు: {{points}}",
             "ఆర్డర్ మార్పు కారణంగా {{points}} పాయింట్లు సర్దుబాటు చేయబడ్డాయి. ప్రస్తుత బ్యాలెన్స్: {{balance}}."),
            ("announcement", "in_app", "{{title}}", "{{message}}"),
        ]
        for tpl_key, ch, subj, body_txt in te_notification_seeds:
            conn.execute(
                """
                INSERT OR IGNORE INTO notification_template_translations(
                    template_key, channel, language, subject, body, is_active
                ) VALUES(?, ?, 'te-IN', ?, ?, 1)
                """,
                (tpl_key, ch, subj, body_txt),
            )

        conn.commit()


def current_financial_year(fy_format: str = "YYYY-YY") -> str:
    """Return Indian financial year string (April-March), e.g. '2026-27'."""
    from datetime import datetime, timezone, timedelta
    now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    start_year = now_ist.year if now_ist.month >= 4 else now_ist.year - 1
    end_short = str((start_year + 1) % 100).zfill(2)
    if str(fy_format or "").upper() == "YYYY":
        return str(start_year)
    return f"{start_year}-{end_short}"


def next_document_number(conn, doc_key: str, prefix: str = "INV-SHP-", fy_format: str = "YYYY-YY") -> str:
    """Generate a sequential, concurrency-safe document number inside an open transaction."""
    fy = current_financial_year(fy_format)
    engine = getattr(conn, "engine", "sqlite")
    if engine == "postgresql":
        row = conn.execute(
            """
            INSERT INTO document_sequences(doc_key, financial_year, last_seq, updated_at)
            VALUES(?, ?, 1, CURRENT_TIMESTAMP)
            ON CONFLICT (doc_key, financial_year)
            DO UPDATE SET last_seq = document_sequences.last_seq + 1, updated_at = CURRENT_TIMESTAMP
            RETURNING last_seq
            """,
            (doc_key, fy),
        ).fetchone()
        seq = row["last_seq"]
    else:
        conn.execute(
            "INSERT OR IGNORE INTO document_sequences(doc_key, financial_year, last_seq) VALUES(?, ?, 0)",
            (doc_key, fy),
        )
        conn.execute(
            "UPDATE document_sequences SET last_seq = last_seq + 1, updated_at = CURRENT_TIMESTAMP WHERE doc_key=? AND financial_year=?",
            (doc_key, fy),
        )
        seq = conn.execute(
            "SELECT last_seq FROM document_sequences WHERE doc_key=? AND financial_year=?",
            (doc_key, fy),
        ).fetchone()[0]
    clean_prefix = (prefix or "SSB-").strip()
    if not clean_prefix.endswith(("-", "/")):
        clean_prefix += "-"
    return f"{clean_prefix}{fy}-{seq:06d}"


def fetch_all(sql, params=()):
    with get_connection() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def fetch_one(sql, params=()):
    with get_connection() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None


def execute(sql, params=()):
    with get_connection() as conn:
        if getattr(conn, "engine", "sqlite") == "postgresql" and sql.lstrip().upper().startswith("INSERT "):
            new_id = db_adapter.insert_returning_id(conn, sql, params)
            conn.commit()
            return {"lastrowid": new_id, "rowcount": 1}
        cursor = conn.execute(sql, params)
        conn.commit()
        return {"lastrowid": cursor.lastrowid, "rowcount": cursor.rowcount}


# Product CRUD functions retained and expanded for ShopEase.
def get_all_products():
    return fetch_all("SELECT * FROM products WHERE is_active = 1 ORDER BY id")


def get_product_by_id(product_id):
    return fetch_one("SELECT * FROM products WHERE id = ? AND is_active = 1", (product_id,))


def add_product(name, description, price, category, stock=0):
    result = execute(
        "INSERT INTO products(name, description, price, category, stock) VALUES(?,?,?,?,0)",
        (name, description, price, category)
    )
    return get_product_by_id(result["lastrowid"])


def update_product(product_id, name, description, price, category, stock=None):
    existing = get_product_by_id(product_id)
    if existing is None:
        return None
    execute("""
        UPDATE products SET name=?, description=?, price=?, category=?
        WHERE id=?
    """, (name, description, price, category, product_id))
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
