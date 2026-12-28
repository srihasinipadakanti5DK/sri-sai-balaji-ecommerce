"""Reusable, idempotent synthetic demonstration data seeder for ShopEase (Academic Demo Only).

Safety guarantees:
- Refuses protected databases (`shopease.db`, `staging_shopease.db`) and production-like names.
- Never hardcodes passwords: reads DEMO_ADMIN_PASSWORD, DEMO_STAFF_PASSWORD, DEMO_CUSTOMER_PASSWORD
  from environment variables (or generates ephemeral local passwords when --generate-local-passwords is set).
- Idempotent: safe to run repeatedly; skips if demo users already exist.
- Supports SQLite (via SHOPEASE_DB_PATH) and PostgreSQL (via db_adapter / DATABASE_URL when approved).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import secrets
import sys

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_PROTECTED_FILENAMES = {"shopease.db", "staging_shopease.db"}
_FORBIDDEN_PG_TOKENS = ("prod", "production", "live", "primary", "shopease_real")
_POSITIVE_DEMO_TOKENS = ("demo", "test", "disposable", "sandbox", "scratch")

DEMO_NOTICE = (
    "Academic demonstration project. Orders and payments are simulated. "
    "No actual purchases or deliveries are processed."
)

CATEGORIES = [
    ("Rice & Grains", "బియ్యం & ధాన్యాలు", "Daily staple rice and grains", "రోజువారీ బియ్యం మరియు ధాన్యాలు"),
    ("Dal & Pulses", "పప్పులు", "Protein-rich lentils and pulses", "నాణ్యమైన పప్పులు"),
    ("Cooking Oils", "వంట నూనెలు", "Refined and cold-pressed cooking oils", "స్వచ్ఛమైన వంట నూనెలు"),
    ("Spices & Masala", "మసాలా దినుసులు", "Whole spices and powders", "నాణ్యమైన మసాలా దినుసులు"),
    ("Sugar, Salt & Staples", "చక్కెర & ఉప్పు", "Everyday pantry staples", "నిత్యావసర సరుకులు"),
    ("Snacks & Beverages", "స్నాక్స్ & పానీయాలు", "Tea, coffee, and biscuits", "టీ, కాఫీ మరియు బిస్కెట్లు"),
]

# (name, name_te, desc, desc_te, category, brand, unit, sku, mrp, price, stock)
PRODUCTS = [
    ("Sona Masoori Rice (Aged)", "సోనా మసూరి బియ్యం", "Premium aged Kurnool Sona Masoori rice", "నాణ్యమైన పాత సోనా మసూరి బియ్యం", "Rice & Grains", "Sri Sai Balaji", "kg", "DEMO-RICE-01", 72.0, 64.0, 80),
    ("Basmati Rice", "బాస్మతి బియ్యం", "Long grain aromatic basmati rice", "సువాసనగల బాస్మతి బియ్యం", "Rice & Grains", "Royal Harvest", "kg", "DEMO-RICE-02", 130.0, 115.0, 40),
    ("Idli Rava", "ఇడ్లీ రవ్వ", "Fine white idli rava", "మెత్తని ఇడ్లీ రవ్వ", "Rice & Grains", "Sri Sai Balaji", "kg", "DEMO-RICE-03", 55.0, 48.0, 50),
    ("Whole Wheat Atta", "గోధుమ పిండి", "Chakki fresh whole wheat flour", "తాజా చక్కీ గోధుమ పిండి", "Rice & Grains", "Annapurna", "kg", "DEMO-ATTA-01", 58.0, 52.0, 60),
    ("Toor Dal (Unpolished)", "కందిపప్పు", "Farm-fresh unpolished toor dal", "నాణ్యమైన కందిపప్పు", "Dal & Pulses", "Sri Sai Balaji", "kg", "DEMO-DAL-01", 165.0, 148.0, 45),
    ("Moong Dal", "పెసరపప్పు", "Yellow split moong dal", "పచ్చ పెసరపప్పు", "Dal & Pulses", "Sri Sai Balaji", "kg", "DEMO-DAL-02", 140.0, 126.0, 35),
    ("Chana Dal", "శనగపప్పు", "Bengal gram split dal", "నాణ్యమైన శనగపప్పు", "Dal & Pulses", "Sri Sai Balaji", "kg", "DEMO-DAL-03", 110.0, 98.0, 40),
    ("Urad Dal (Whole)", "మినప గుండ్లు", "Whole white urad gota for idli/dosa", "ఇడ్లీ/దోసె కోసం మినప గుండ్లు", "Dal & Pulses", "Sri Sai Balaji", "kg", "DEMO-DAL-04", 155.0, 142.0, 30),
    ("Sunflower Cooking Oil", "సన్‌ఫ్లవర్ వంట నూనె", "Refined sunflower oil pouch", "రిఫైన్డ్ సన్‌ఫ్లవర్ వంట నూనె", "Cooking Oils", "SunPure", "litre", "DEMO-OIL-01", 155.0, 139.0, 55),
    ("Groundnut Oil", "వేరుశెనగ నూనె", "Traditional filtered groundnut oil", "స్వచ్ఛమైన వేరుశెనగ నూనె", "Cooking Oils", "Telangana Gold", "litre", "DEMO-OIL-02", 210.0, 189.0, 25),
    ("Cow Ghee", "ఆవు నెయ్యి", "Pure aromatic cow ghee", "స్వచ్ఛమైన ఆవు నెయ్యి", "Cooking Oils", "Balaji Dairy", "ml", "DEMO-GHEE-01", 340.0, 315.0, 20),
    ("Turmeric Powder", "పసుపు పొడి", "Pure Nizamabad turmeric powder", "నిజామాబాద్ పసుపు పొడి", "Spices & Masala", "Sri Sai Balaji", "g", "DEMO-SPC-01", 65.0, 56.0, 60),
    ("Guntur Red Chilli Powder", "కారం పొడి", "Spicy Guntur red chilli powder", "గుంటూరు కారం పొడి", "Spices & Masala", "Sri Sai Balaji", "g", "DEMO-SPC-02", 95.0, 84.0, 50),
    ("Coriander Powder", "ధనియాల పొడి", "Freshly ground coriander powder", "తాజా ధనియాల పొడి", "Spices & Masala", "Sri Sai Balaji", "g", "DEMO-SPC-03", 55.0, 48.0, 45),
    ("Cumin Seeds (Jeera)", "జీలకర్ర", "Whole aromatic cumin seeds", "నాణ్యమైన జీలకర్ర", "Spices & Masala", "Sri Sai Balaji", "g", "DEMO-SPC-04", 120.0, 105.0, 30),
    ("Refined White Sugar", "చక్కెర", "Fine crystal white sugar", "స్వచ్ఛమైన చక్కెర", "Sugar, Salt & Staples", "Sri Sai Balaji", "kg", "DEMO-STP-01", 50.0, 44.0, 75),
    ("Iodized Table Salt", "ఉప్పు", "Free-flow iodized crystal salt", "అయోడైజ్డ్ ఉప్పు", "Sugar, Salt & Staples", "PureSalt", "kg", "DEMO-STP-02", 28.0, 24.0, 90),
    ("Tamarind (Seedless)", "చింతపండు", "Cleaned seedless tamarind", "గింజలు లేని చింతపండు", "Sugar, Salt & Staples", "Sri Sai Balaji", "g", "DEMO-STP-03", 85.0, 75.0, 35),
    ("Assam CTC Tea Powder", "టీ పొడి", "Strong Assam CTC tea leaves", "అస్సాం టీ పొడి", "Snacks & Beverages", "Balaji Tea", "g", "DEMO-BEV-01", 130.0, 118.0, 40),
    ("Marie Gold Biscuits", "మేరీ గోల్డ్ బిస్కెట్లు", "Crispy tea-time biscuits", "టీ-టైమ్ బిస్కెట్లు", "Snacks & Beverages", "ClassicBake", "packet", "DEMO-SNK-01", 30.0, 28.0, 65),
]


def _validate_safe_target(engine: str, db_path_str: str, db_url: str, confirm_demo: bool = False) -> None:
    if not (confirm_demo or os.getenv("SHOPEASE_DEMO_SEED_CONFIRMED", "").strip().lower() in ("1", "true", "yes")):
        raise RuntimeError("REFUSED: Explicit confirmation required (--confirm-demo or SHOPEASE_DEMO_SEED_CONFIRMED=true).")
    if engine == "sqlite":
        resolved = Path(db_path_str).resolve()
        low_name = resolved.name.lower()
        if low_name in _PROTECTED_FILENAMES:
            raise RuntimeError(f"REFUSED: '{resolved}' is a protected database.")
        if not any(tok in low_name for tok in _POSITIVE_DEMO_TOKENS):
            raise RuntimeError(f"REFUSED: SQLite database name '{resolved.name}' must positively identify a demo/test target.")
    elif engine == "postgresql":
        from urllib.parse import urlparse
        parsed = urlparse(db_url or "")
        db_name = (parsed.path or "").lstrip("/").strip().lower()
        if not db_name or any(tok in db_name for tok in _FORBIDDEN_PG_TOKENS):
            raise RuntimeError("REFUSED: PostgreSQL database name is missing or contains a forbidden production token.")
        if not any(tok in db_name for tok in _POSITIVE_DEMO_TOKENS):
            raise RuntimeError(f"REFUSED: PostgreSQL database '{db_name}' must positively identify a demo/test target.")
    else:
        raise RuntimeError(f"Unsupported engine: {engine}")


def seed_demo(generate_local_passwords: bool = False, confirm_demo: bool = False) -> dict:
    engine = os.getenv("SHOPEASE_DB_ENGINE", "sqlite").strip().lower()
    db_path_str = os.getenv("SHOPEASE_DB_PATH", "")
    db_url = os.getenv("DATABASE_URL", "")
    if engine == "sqlite" and not db_path_str:
        raise RuntimeError("SHOPEASE_DB_PATH must be set explicitly to an isolated demo SQLite path.")
    _validate_safe_target(engine, db_path_str, db_url, confirm_demo=confirm_demo)

    admin_pw = os.getenv("DEMO_ADMIN_PASSWORD")
    staff_pw = os.getenv("DEMO_STAFF_PASSWORD")
    cust_pw = os.getenv("DEMO_CUSTOMER_PASSWORD")
    if not (admin_pw and staff_pw and cust_pw):
        if not generate_local_passwords:
            raise RuntimeError(
                "Set DEMO_ADMIN_PASSWORD, DEMO_STAFF_PASSWORD, DEMO_CUSTOMER_PASSWORD "
                "or pass --generate-local-passwords for local ephemeral generation."
            )
        admin_pw = admin_pw or secrets.token_urlsafe(12)
        staff_pw = staff_pw or secrets.token_urlsafe(12)
        cust_pw = cust_pw or secrets.token_urlsafe(12)

    import database  # noqa: E402
    import db_adapter  # noqa: E402
    import main  # noqa: E402
    import notifications  # noqa: E402

    if engine == "postgresql":
        from urllib.parse import urlparse

        pg_dir = BACKEND_DIR / "postgresql"
        if str(pg_dir) not in sys.path:
            sys.path.insert(0, str(pg_dir))
        import init_postgres_schema  # noqa: E402

        schema_sql = init_postgres_schema.DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8")
        schema_stmts, schema_errs = init_postgres_schema.validate_sql_script(
            schema_sql, label=init_postgres_schema.DEFAULT_SCHEMA_PATH.name
        )
        if schema_errs:
            raise RuntimeError(f"Invalid PostgreSQL schema script: {'; '.join(schema_errs)}")

        seed_sql = init_postgres_schema.DEFAULT_SEED_PATH.read_text(encoding="utf-8")
        seed_stmts, seed_errs = init_postgres_schema.validate_sql_script(
            seed_sql, label=init_postgres_schema.DEFAULT_SEED_PATH.name
        )
        if seed_errs:
            raise RuntimeError(f"Invalid PostgreSQL seed script: {'; '.join(seed_errs)}")

        expected_db = (urlparse(db_url).path or "").lstrip("/").strip()
        with db_adapter.open_connection(
            env_engine="postgresql",
            database_url=db_url,
            shopease_env=os.getenv("SHOPEASE_ENV", "staging"),
        ) as pg_conn:
            actual_db = (pg_conn.execute("SELECT current_database() AS db").fetchone()["db"] or "").strip()
            if not actual_db or actual_db.lower() != expected_db.lower():
                raise RuntimeError(f"Connected PG database '{actual_db}' does not match '{expected_db}'.")
            for stmt in schema_stmts:
                pg_conn.execute(stmt)
            for stmt in seed_stmts:
                pg_conn.execute(stmt)
            init_postgres_schema.check_schema_version(pg_conn, init_postgres_schema.REQUIRED_SCHEMA_VERSION)
            pg_conn.commit()
    else:
        database.init_db()

    with database.get_connection() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email=?", ("demo_admin@shopease-demo.local",)).fetchone()
        if existing:
            return {"status": "already_seeded", "target": db_path_str or "postgresql"}

        # 1. Academic Demo Notice in store_settings (key-value table)
        conn.execute(
            "INSERT INTO store_settings(setting_key, setting_value, setting_type, is_public) VALUES('delivery_info_notice', ?, 'string', 1) "
            "ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value",
            (DEMO_NOTICE,),
        )

        # 2. Demo Accounts (Admin, POS Staff, 3 Customers)
        admin_hash = main.hash_password(admin_pw)
        staff_hash = main.hash_password(staff_pw)
        cust_hash = main.hash_password(cust_pw)

        admin_id = db_adapter.insert_returning_id(
            conn,
            "INSERT INTO users(name, email, phone, password_hash, role, is_active, preferred_language) VALUES(?,?,?,?,?,1,?)",
            ("Demo Store Admin", "demo_admin@shopease-demo.local", "9000000101", admin_hash, "admin", "te-IN"),
        )
        staff_id = db_adapter.insert_returning_id(
            conn,
            "INSERT INTO users(name, email, phone, password_hash, role, is_active, preferred_language) VALUES(?,?,?,?,?,1,?)",
            ("Demo Counter Staff", "demo_staff@shopease-demo.local", "9000000102", staff_hash, "admin", "te-IN"),
        )
        pos_role = conn.execute("SELECT id FROM roles WHERE role_key='pos_cashier'").fetchone()
        if pos_role:
            conn.execute(
                "INSERT INTO user_roles(user_id, role_id) VALUES(?,?) ON CONFLICT DO NOTHING",
                (staff_id, pos_role["id"]),
            )

        c1_id = db_adapter.insert_returning_id(
            conn,
            "INSERT INTO users(name, email, phone, password_hash, role, is_active, preferred_language) VALUES(?,?,?,?,?,1,?)",
            ("రమేష్ కుమార్ (Demo)", "demo_cust1@shopease-demo.local", "9000000201", cust_hash, "customer", "te-IN"),
        )
        c2_id = db_adapter.insert_returning_id(
            conn,
            "INSERT INTO users(name, email, phone, password_hash, role, is_active, preferred_language) VALUES(?,?,?,?,?,1,?)",
            ("Lakshmi Devi (Demo)", "demo_cust2@shopease-demo.local", "9000000202", cust_hash, "customer", "en-IN"),
        )
        db_adapter.insert_returning_id(
            conn,
            "INSERT INTO users(name, email, phone, password_hash, role, is_active, preferred_language) VALUES(?,?,?,?,?,1,?)",
            ("శ్రీనివాస్ రావు (Demo)", "demo_cust3@shopease-demo.local", "9000000203", cust_hash, "customer", "te-IN"),
        )

        # 3. Categories & Products + Variants + Stock Movements
        for cname, cname_te, cdesc, cdesc_te in CATEGORIES:
            existing_cat = conn.execute(
                "SELECT id FROM categories WHERE LOWER(name)=LOWER(?)", (cname,)
            ).fetchone()
            if existing_cat:
                conn.execute(
                    "UPDATE categories SET name_te=?, description_te=? WHERE id=?",
                    (cname_te, cdesc_te, existing_cat["id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO categories(name, name_te, description, description_te) VALUES(?,?,?,?)",
                    (cname, cname_te, cdesc, cdesc_te),
                )

        seeded_variants = []
        for pname, pname_te, pdesc, pdesc_te, pcat, pbrand, punit, psku, pmrp, pprice, pstock in PRODUCTS:
            pid = db_adapter.insert_returning_id(
                conn,
                "INSERT INTO products(name, name_te, description, description_te, price, mrp, category, stock, brand, unit, sku, is_active) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
                (pname, pname_te, pdesc, pdesc_te, pprice, pmrp, pcat, pstock, pbrand, punit, psku),
            )
            vid = db_adapter.insert_returning_id(
                conn,
                "INSERT INTO product_variants(product_id, sku, variant_name, unit, mrp, price, stock, low_stock_threshold, is_default, is_active) "
                "VALUES(?,?,?,?,?,?,?,5,1,1)",
                (pid, psku, f"1 {punit}", punit, pmrp, pprice, pstock),
            )
            conn.execute(
                "INSERT INTO stock_movements(product_id, variant_id, movement_type, quantity_change, stock_before, stock_after, source_type, reference_id, reason, created_by) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (pid, vid, "restock", pstock, 0, pstock, "demo_seed", str(pid), "Initial academic demo stock", admin_id),
            )
            seeded_variants.append((pid, vid, pname, psku, f"1 {punit}", pprice, pstock))

        # 4. Delivery Areas & Addresses
        conn.execute("UPDATE delivery_areas SET area_name_te=? WHERE area_name='Medak Town'", ("మెదక్ పట్టణం",))
        for area, area_te, pin, chg, free_abv in [
            ("Ramayampet", "రామాయంపేట", "502101", 35.0, 999.0),
            ("Toopran", "తూప్రాన్", "502334", 40.0, 999.0),
        ]:
            conn.execute(
                "INSERT INTO delivery_areas(area_name, area_name_te, city, postal_code, delivery_charge, free_delivery_above, is_active) "
                "VALUES(?,?,?,?,?,?,1) ON CONFLICT DO NOTHING",
                (area, area_te, "Medak", pin, chg, free_abv),
            )

        conn.execute(
            "INSERT INTO addresses(user_id, full_name, phone, line1, line2, city, state, postal_code, country, is_default) VALUES(?,?,?,?,?,?,?,?,?,1)",
            (c1_id, "రమేష్ కుమార్", "9000000201", "H.No 4-2-11, Subhash Nagar", "Medak Town", "Medak", "Telangana", "502110", "India"),
        )
        conn.execute(
            "INSERT INTO addresses(user_id, full_name, phone, line1, line2, city, state, postal_code, country, is_default) VALUES(?,?,?,?,?,?,?,?,?,1)",
            (c2_id, "Lakshmi Devi", "9000000202", "Plot 12, Station Road", "Medak Town", "Medak", "Telangana", "502110", "India"),
        )

        # 5. Discounts & Loyalty
        conn.execute(
            "INSERT INTO discounts(name, code, discount_category, discount_type, discount_value, min_purchase_amount, channel, is_active) VALUES(?,?,?,?,?,?,?,1)",
            ("Demo 10% Off", "DEMO10", "bill_offer", "percentage", 10.0, 100.0, "both"),
        )
        conn.execute(
            "INSERT INTO loyalty_ledger(user_id, entry_type, points_change, rupee_value, reason) VALUES(?,?,?,?,?)",
            (c1_id, "adjust", 50, 25.0, "Academic demo welcome points"),
        )

        # 6. Synthetic COD Order + Invoice + Stock Deduction + Notification
        p0_id, v0_id, p0_name, p0_sku, p0_vlabel, p0_price, p0_stock = seeded_variants[0]
        ord_sub = round(p0_price * 2, 2)
        ord_deliv = 49.0
        ord_tot = round(ord_sub + ord_deliv, 2)
        oid = db_adapter.insert_returning_id(
            conn,
            "INSERT INTO orders(order_number, user_id, address_snapshot, subtotal, delivery_charge, tax, discount, total, payment_method, payment_status, order_status, fulfillment_type) "
            "VALUES(?,?,?,?,?,0,0,?,?,?,?,?)",
            ("ORD-DEMO-0001", c1_id, '{"full_name":"రమేష్ కుమార్","city":"Medak","postal_code":"502110"}', ord_sub, ord_deliv, ord_tot, "COD", "pending", "confirmed", "home_delivery"),
        )
        conn.execute(
            "INSERT INTO order_items(order_id, product_id, variant_id, product_name, variant_label, sku, unit_price, quantity, line_total) VALUES(?,?,?,?,?,?,?,?,?)",
            (oid, p0_id, v0_id, p0_name, p0_vlabel, p0_sku, p0_price, 2, ord_sub),
        )
        conn.execute("UPDATE product_variants SET stock=stock-2 WHERE id=?", (v0_id,))
        conn.execute("UPDATE products SET stock=stock-2 WHERE id=?", (p0_id,))
        conn.execute(
            "INSERT INTO stock_movements(product_id, variant_id, movement_type, quantity_change, stock_before, stock_after, source_type, reference_id, reason, created_by) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (p0_id, v0_id, "online_sale", -2, p0_stock, p0_stock - 2, "order", str(oid), "Simulated demo order ORD-DEMO-0001", c1_id),
        )
        conn.execute(
            "INSERT INTO invoices(order_id, invoice_number) VALUES(?,?)",
            (oid, "INV-DEMO-0001"),
        )

        # 7. Synthetic POS Sale + Stock Deduction
        p1_id, v1_id, p1_name, p1_sku, p1_vlabel, p1_price, p1_stock = seeded_variants[4]
        sale_id = db_adapter.insert_returning_id(
            conn,
            "INSERT INTO in_store_sales(sale_reference, payment_method, subtotal, total_amount, customer_name, notes, created_by) VALUES(?,?,?,?,?,?,?)",
            ("POS-DEMO-0001", "CASH", p1_price, p1_price, "Walk-in Demo Customer", "Simulated academic POS sale", staff_id),
        )
        conn.execute(
            "INSERT INTO in_store_sale_items(sale_id, product_id, variant_id, product_name, variant_label, sku, unit_price, quantity, line_total) VALUES(?,?,?,?,?,?,?,?,?)",
            (sale_id, p1_id, v1_id, p1_name, p1_vlabel, p1_sku, p1_price, 1, p1_price),
        )
        conn.execute("UPDATE product_variants SET stock=stock-1 WHERE id=?", (v1_id,))
        conn.execute("UPDATE products SET stock=stock-1 WHERE id=?", (p1_id,))
        conn.execute(
            "INSERT INTO stock_movements(product_id, variant_id, movement_type, quantity_change, stock_before, stock_after, source_type, reference_id, reason, created_by) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (p1_id, v1_id, "in_store_sale", -1, p1_stock, p1_stock - 1, "in_store_sale", str(sale_id), "Simulated demo POS sale POS-DEMO-0001", staff_id),
        )

        # 8. Support Ticket & Notification
        conn.execute(
            "INSERT INTO support_tickets(ticket_number, user_id, order_id, category, subject, description, status) VALUES(?,?,?,?,?,?,?)",
            ("TKT-DEMO-0001", c1_id, oid, "order_issue", "డెలివరీ సమయం వివరాలు", "నా డెమో ఆర్డర్ ఎప్పుడు డెలివరీ అవుతుంది?", "open"),
        )
        notifications.enqueue_notification(
            conn,
            user_id=c1_id,
            notification_type="order_placed",
            title="Order Placed",
            message="Order placed",
            template_key="order_placed",
            template_vars={"order_number": "ORD-DEMO-0001", "total": f"{ord_tot:.2f}"},
            essential=True,
        )

        conn.commit()
    return {"status": "seeded", "target": db_path_str or "postgresql", "products": len(PRODUCTS), "categories": len(CATEGORIES)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed isolated ShopEase academic demo database.")
    parser.add_argument("--generate-local-passwords", action="store_true", help="Generate ephemeral local passwords if env vars are unset.")
    parser.add_argument("--confirm-demo", action="store_true", help="Explicitly confirm seeding a synthetic demo database.")
    args = parser.parse_args()
    res = seed_demo(generate_local_passwords=args.generate_local_passwords, confirm_demo=args.confirm_demo)
    print(res)
