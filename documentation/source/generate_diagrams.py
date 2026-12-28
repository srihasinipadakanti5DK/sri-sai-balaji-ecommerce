"""Generate verified architecture, ER, and workflow diagrams for ShopEase."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONTS_DIR = ROOT / "backend" / "assets" / "fonts"
OUT_DIR = ROOT / "documentation" / "diagrams"
OUT_DIR.mkdir(parents=True, exist_ok=True)

NAVY = (23, 54, 93)       # #17365D
TEAL = (15, 118, 110)     # #0F766E
DARK = (31, 41, 55)       # #1F2937
MUTED = (100, 116, 139)   # #64748B
LIGHT = (248, 250, 252)   # #F8FAFC
WHITE = (255, 255, 255)
BORDER = (203, 213, 225)
SOFT_NAVY = (232, 239, 248)
SOFT_TEAL = (230, 247, 245)


def _font(bold: bool = False, size: int = 24):
    path = FONTS_DIR / ("NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf")
    return ImageFont.truetype(str(path), size)


def _canvas(title: str, subtitle: str, w: int = 1800, h: int = 960):
    img = Image.new("RGB", (w, h), WHITE)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, 105], fill=NAVY)
    draw.text((48, 22), title, font=_font(True, 34), fill=WHITE)
    draw.text((48, 66), subtitle, font=_font(False, 20), fill=(210, 225, 245))
    draw.rectangle([0, h - 42, w, h], fill=LIGHT)
    draw.line([(0, h - 42), (w, h - 42)], fill=BORDER, width=2)
    draw.text((48, h - 32), "Sri Sai Balaji Kirana and General Stores (ShopEase) — Academic Portfolio Architecture", font=_font(False, 17), fill=MUTED)
    return img, draw


def _box(draw, xy, title, lines, header_color=NAVY, fill_color=LIGHT):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle([x1, y1, x2, y2], radius=12, fill=fill_color, outline=header_color, width=3)
    draw.rounded_rectangle([x1, y1, x2, y1 + 44], radius=12, fill=header_color)
    draw.rectangle([x1, y1 + 28, x2, y1 + 44], fill=header_color)
    draw.text((x1 + 16, y1 + 10), title, font=_font(True, 21), fill=WHITE)
    y = y1 + 56
    for ln in lines:
        draw.text((x1 + 16, y), ln, font=_font(False, 18), fill=DARK)
        y += 27


def _arrow(draw, p1, p2, label="", color=TEAL):
    x1, y1 = p1
    x2, y2 = p2
    draw.line([(x1, y1), (x2, y2)], fill=color, width=4)
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    ah = 14
    a1 = (x2 - ah * math.cos(ang - 0.45), y2 - ah * math.sin(ang - 0.45))
    a2 = (x2 - ah * math.cos(ang + 0.45), y2 - ah * math.sin(ang + 0.45))
    draw.polygon([(x2, y2), a1, a2], fill=color)
    if label:
        mx, my = (x1 + x2) // 2, (y1 + y2) // 2
        draw.rectangle([mx - 95, my - 18, mx + 95, my + 12], fill=WHITE)
        draw.text((mx - 88, my - 14), label, font=_font(True, 16), fill=color)


def gen_01_system_architecture():
    img, d = _canvas("1. System Architecture Overview", "Three-tier web architecture with shared online & POS inventory")
    _box(d, (60, 180, 430, 440), "Client Browsers", [
        "• Customer Storefront (te-IN / en-IN)",
        "• Admin Operations Dashboard",
        "• Physical Counter POS Terminal",
        "• Desktop, Tablet & Mobile Viewports",
    ], NAVY, SOFT_NAVY)
    _box(d, (540, 180, 960, 440), "Frontend SPA (Vercel Hobby)", [
        "• React 19 + Vite 8",
        "• Client-side Router & Route Guards",
        "• LanguageContext (332 keys/locale)",
        "• AuthContext + CartContext",
        "• Production HTTPS API Guard",
    ], TEAL, SOFT_TEAL)
    _box(d, (1070, 180, 1730, 480), "Backend REST API (Render Free)", [
        "• FastAPI + Uvicorn (Python 3.14.2)",
        "• TrustedHostMiddleware + CORSMiddleware",
        "• JWT Auth, RBAC & Sliding-Window Rate Limiter",
        "• Demo Mode Guards (Razorpay 403 / No Email/WA)",
        "• On-demand PDF Generator (fpdf2 + uharfbuzz)",
    ], NAVY, LIGHT)
    _box(d, (1070, 580, 1730, 850), "Cloud Database (Neon Free PostgreSQL)", [
        "• Database: shopease_academic_demo (48 Tables)",
        "• Least-Privilege Role: shopease_demo_app",
        "• Pooled Connections via psycopg_pool (SSL)",
        "• Shared Online & POS Stock Ledger",
    ], TEAL, SOFT_TEAL)
    _box(d, (60, 580, 960, 850), "Local Development & Fallback Compatibility", [
        "• Dual DB Adapter (backend/db_adapter.py): SQLite (local) / PostgreSQL (cloud)",
        "• Isolated Synthetic Seeder (backend/seed_demo_data.py)",
        "• Bundled Noto Sans & Noto Sans Telugu Fonts (backend/assets/fonts/)",
        "• Academic Demo Mode: No real payments, SMS, email, or physical deliveries",
    ], MUTED, LIGHT)
    _arrow(d, (430, 310), (540, 310), "HTTPS")
    _arrow(d, (960, 310), (1070, 310), "REST / JSON")
    _arrow(d, (1400, 480), (1400, 580), "psycopg_pool SSL")
    img.save(OUT_DIR / "01_system_architecture.png")


def gen_02_frontend_backend_interaction():
    img, d = _canvas("2. Frontend-Backend Interaction Flow", "API client headers, middleware validation, and response pipeline")
    _box(d, (60, 180, 510, 520), "React Frontend (src/api/client.js)", [
        "1. Reads VITE_API_BASE_URL (HTTPS)",
        "2. Attaches Authorization: Bearer <JWT>",
        "3. Attaches X-Language: te-IN | en-IN",
        "4. Sends JSON / Query Params to /api/*",
        "5. Handles 401 -> clears stored token",
    ], TEAL, SOFT_TEAL)
    _box(d, (620, 180, 1140, 520), "FastAPI Middleware Stack (main.py)", [
        "1. TrustedHostMiddleware (SHOPEASE_ALLOWED_HOSTS)",
        "2. CORSMiddleware (SHOPEASE_CORS_ORIGINS)",
        "3. SlidingWindowRateLimiter (Auth/Pay routes)",
        "4. Depends(get_current_user) / RBAC Guards",
        "5. Pydantic Request Schema Validation",
    ], NAVY, SOFT_NAVY)
    _box(d, (1240, 180, 1740, 520), "Service & Data Layer", [
        "1. i18n Locale Resolution (backend/i18n.py)",
        "2. Business Logic (Orders, POS, Stock)",
        "3. db_adapter.py -> Neon PostgreSQL",
        "4. pdf_generator.py -> A4 PDF Bytes",
        "5. Demo Guard -> Blocks External Gateways",
    ], NAVY, LIGHT)
    _box(d, (60, 610, 1740, 840), "Key Integration Contracts", [
        "• Health Probe: GET /api/health -> {status, message, demo_mode: true}   • Catalog: GET /api/products?search=<UTF-8>",
        "• Checkout: POST /api/orders/checkout -> Atomic stock check & deduction • PDF: GET /api/orders/{id}/invoice/pdf -> application/pdf",
    ], MUTED, LIGHT)
    _arrow(d, (510, 350), (620, 350), "HTTPS Request")
    _arrow(d, (1140, 350), (1240, 350), "Validated Call")
    img.save(OUT_DIR / "02_frontend_backend_interaction.png")


def gen_03_er_core_catalog_orders():
    img, d = _canvas("3. Modular ER Diagram — Users, Catalog & Online Orders", "Core e-commerce entities in backend/postgresql/schema.sql")
    _box(d, (60, 160, 440, 430), "users", [
        "PK id | UK email",
        "name, phone, password_hash",
        "role (customer|staff|admin)",
        "preferred_language (te-IN|en-IN)",
        "is_active, created_at",
    ], NAVY, SOFT_NAVY)
    _box(d, (60, 520, 440, 770), "user_addresses", [
        "PK id | FK user_id -> users.id",
        "label, recipient_name, phone",
        "address_line1, area, pincode",
        "is_default",
    ], TEAL, SOFT_TEAL)
    _box(d, (550, 160, 960, 430), "categories & products", [
        "categories: PK id, name, name_te",
        "products: PK id, FK category_id",
        "name, name_te, description_te",
        "price, stock_qty, unit, is_active",
    ], NAVY, LIGHT)
    _box(d, (550, 520, 960, 770), "product_variants", [
        "PK id | FK product_id -> products.id",
        "variant_name, variant_name_te",
        "sku, price, stock_qty, is_default",
    ], TEAL, SOFT_TEAL)
    _box(d, (1080, 160, 1730, 450), "orders", [
        "PK id | UK order_number | FK user_id",
        "fulfillment_type (delivery|pickup)",
        "payment_method (COD|RAZORPAY)",
        "subtotal, discount_amount, delivery_fee, total",
        "status, payment_status, created_at",
    ], NAVY, SOFT_NAVY)
    _box(d, (1080, 520, 1730, 770), "order_items & order_tracking_events", [
        "order_items: PK id | FK order_id, product_id, variant_id",
        "quantity, unit_price, line_total",
        "order_tracking_events: PK id | FK order_id",
        "status, note, created_by, created_at",
    ], TEAL, LIGHT)
    _arrow(d, (250, 430), (250, 520), "1 : N")
    _arrow(d, (440, 290), (1080, 290), "places (1 : N)")
    _arrow(d, (755, 430), (755, 520), "1 : N")
    _arrow(d, (1400, 450), (1400, 520), "1 : N")
    _arrow(d, (960, 640), (1080, 640), "referenced in")
    img.save(OUT_DIR / "03_er_core_catalog_orders.png")


def gen_04_er_pos_inventory_audit():
    img, d = _canvas("4. Modular ER Diagram — POS, Inventory, Payments & Support", "Shared stock ledger and operational tables")
    _box(d, (60, 170, 540, 450), "in_store_sales & items", [
        "in_store_sales: PK id, UK sale_number",
        "staff_id -> users.id, payment_mode",
        "total_amount, created_at",
        "in_store_sale_items: FK sale_id, product_id",
    ], NAVY, SOFT_NAVY)
    _box(d, (640, 170, 1160, 450), "stock_movements", [
        "PK id | FK product_id, variant_id",
        "movement_type (order|pos|adjustment)",
        "qty_change, stock_before, stock_after",
        "reference_type, reference_id, actor_id",
    ], TEAL, SOFT_TEAL)
    _box(d, (1240, 170, 1740, 450), "payments, receipts & refunds", [
        "payments: FK order_id, gateway, status",
        "payment_receipts: receipt_number, amount",
        "refunds: FK order_id, amount, status",
        "(Blocked in SHOPEASE_DEMO_MODE=true)",
    ], NAVY, LIGHT)
    _box(d, (60, 540, 840, 820), "notifications & template_translations", [
        "notifications: FK user_id, channel, template_key, status",
        "notification_template_translations: template_key, language (te-IN|en-IN)",
        "External SMTP & WhatsApp delivery disabled in academic demo mode",
    ], TEAL, LIGHT)
    _box(d, (940, 540, 1740, 820), "support_tickets & audit_logs", [
        "support_tickets: PK id, FK user_id, order_id, subject, status",
        "admin_audit_logs: actor_id, action, entity_type, entity_id, created_at",
        "schema_migrations: version, description, applied_at",
    ], NAVY, SOFT_NAVY)
    _arrow(d, (540, 310), (640, 310), "deducts")
    _arrow(d, (1160, 310), (1240, 310), "order link")
    img.save(OUT_DIR / "04_er_pos_inventory_audit.png")


def gen_05_customer_order_workflow():
    img, d = _canvas("5. Customer Order Workflow", "From catalog discovery to simulated COD order and PDF invoice")
    steps = [
        ("1. Browse & Search", ["EN / TE Catalog", "Category & Sort"]),
        ("2. Add to Cart", ["CartContext State", "Variant & Qty"]),
        ("3. Authenticate", ["JWT Login /", "Register Account"]),
        ("4. Checkout Form", ["Medak Delivery", "or Store Pickup"]),
        ("5. Order Created", ["Atomic Stock", "Deduction + COD"]),
        ("6. Track & PDF", ["Order History", "TE/EN Invoice PDF"]),
    ]
    x = 55
    for i, (t, lns) in enumerate(steps):
        _box(d, (x, 270, x + 250, 520), t, lns, NAVY if i % 2 == 0 else TEAL, SOFT_NAVY if i % 2 == 0 else SOFT_TEAL)
        if i < len(steps) - 1:
            _arrow(d, (x + 250, 395), (x + 290, 395))
        x += 290
    _box(d, (55, 620, 1745, 810), "Academic Demo Safeguard", [
        "• Razorpay online payments are disabled on the backend (HTTP 403 via SHOPEASE_DEMO_MODE=true).",
        "• Simulated COD checkout and existing synthetic order tracking/PDF downloads operate without external charges or deliveries.",
    ], MUTED, LIGHT)
    img.save(OUT_DIR / "05_customer_order_workflow.png")


def gen_06_admin_management_workflow():
    img, d = _canvas("6. Admin Management Workflow", "Role-guarded store operations across catalog, inventory, and orders")
    _box(d, (70, 220, 440, 500), "Admin Auth Gate", [
        "1. Login -> JWT Token",
        "2. AdminRouteGuard (UI)",
        "3. require_admin_or_staff",
        "4. Customer -> HTTP 403",
    ], NAVY, SOFT_NAVY)
    _box(d, (520, 220, 920, 500), "Catalog & Bilingual CMS", [
        "• Products & Variants (*_te)",
        "• Categories & Delivery Areas",
        "• Homepage & FAQs",
        "• Store Settings",
    ], TEAL, SOFT_TEAL)
    _box(d, (980, 220, 1360, 500), "Inventory & Ledger", [
        "• Live Stock Overview",
        "• Manual Adjustments",
        "• stock_movements Audit",
        "• Low-Stock Visibility",
    ], NAVY, LIGHT)
    _box(d, (1420, 220, 1740, 500), "Orders & Support", [
        "• Order Status Updates",
        "• Tracking Events",
        "• Support Tickets",
        "• Invoice PDFs",
    ], TEAL, SOFT_TEAL)
    _arrow(d, (440, 360), (520, 360))
    _arrow(d, (920, 360), (980, 360))
    _arrow(d, (1360, 360), (1420, 360))
    img.save(OUT_DIR / "06_admin_management_workflow.png")


def gen_07_pos_billing_workflow():
    img, d = _canvas("7. Physical Counter POS Billing Workflow", "In-store counter sales sharing real-time inventory with online store")
    steps = [
        ("1. Staff Login", ["staff / admin JWT", "/admin/pos route"]),
        ("2. Item Lookup", ["Search EN / TE", "Select Variant"]),
        ("3. Cart & Totals", ["Qty & Stock Check", "Subtotal & Tax"]),
        ("4. Payment Mode", ["CASH / UPI / CARD", "(Demo Recorded)"]),
        ("5. Atomic Commit", ["in_store_sales +", "stock_movements"]),
        ("6. PDF Receipt", ["Counter Receipt", "TE / EN A4 PDF"]),
    ]
    x = 55
    for i, (t, lns) in enumerate(steps):
        _box(d, (x, 280, x + 250, 530), t, lns, TEAL if i % 2 == 0 else NAVY, SOFT_TEAL if i % 2 == 0 else SOFT_NAVY)
        if i < len(steps) - 1:
            _arrow(d, (x + 250, 405), (x + 290, 405))
        x += 290
    img.save(OUT_DIR / "07_pos_billing_workflow.png")


def gen_08_auth_rbac_flow():
    img, d = _canvas("8. Authentication, Rate Limiting & RBAC Flow", "JWT issuance, validation, and role-based endpoint enforcement")
    _box(d, (70, 210, 520, 540), "Login / Registration", [
        "1. SlidingWindowRateLimiter",
        "2. PBKDF2-HMAC-SHA256 Password Verify",
        "3. JWT Signed with SHOPEASE_SECRET_KEY",
        "4. Invalid Credentials -> HTTP 401",
    ], NAVY, SOFT_NAVY)
    _box(d, (640, 210, 1140, 540), "Request Authorization", [
        "1. Extract Bearer Token",
        "2. Verify Signature & Expiry",
        "3. Load Active User & Role",
        "4. Missing/Invalid Token -> HTTP 401",
    ], TEAL, SOFT_TEAL)
    _box(d, (1240, 210, 1740, 540), "Role Enforcement Matrix", [
        "• Public: /api/health, /api/products",
        "• Customer: /api/orders, /api/cart",
        "• Staff/Admin: /api/admin/dashboard, POS",
        "• Unauthorized Role -> HTTP 403",
    ], NAVY, LIGHT)
    _arrow(d, (520, 375), (640, 375), "JWT Token")
    _arrow(d, (1140, 375), (1240, 375), "Role Check")
    img.save(OUT_DIR / "08_auth_rbac_flow.png")


def gen_09_pdf_generation_flow():
    img, d = _canvas("9. Multilingual PDF Invoice & Receipt Generation Flow", "On-demand Unicode A4 PDF rendering with fpdf2 and HarfBuzz")
    steps = [
        ("1. API Request", ["GET .../invoice/pdf", "or .../receipt/pdf", "Header: X-Language"]),
        ("2. Auth & Fetch", ["Verify Ownership", "or Admin/Staff Role", "Load Order/Sale Rows"]),
        ("3. Font Binding", ["NotoSans (Latin)", "NotoSansTelugu (TE)", "uharfbuzz Shaping"]),
        ("4. A4 Layout", ["Store Header & Meta", "Items & Totals Table", "Currency & Footer"]),
        ("5. Stream Bytes", ["PDF 1.4 in Memory", "application/pdf", "Zero Disk Persistence"]),
    ]
    x = 70
    for i, (t, lns) in enumerate(steps):
        _box(d, (x, 270, x + 295, 550), t, lns, NAVY if i % 2 == 0 else TEAL, SOFT_NAVY if i % 2 == 0 else SOFT_TEAL)
        if i < len(steps) - 1:
            _arrow(d, (x + 295, 410), (x + 345, 410))
        x += 345
    img.save(OUT_DIR / "09_pdf_generation_flow.png")


def gen_10_cloud_deployment_architecture():
    img, d = _canvas("10. Cloud Deployment Architecture (Rs. 0/Month Free Tier)", "GitHub public repository integrated with Vercel Hobby, Render Free, and Neon Free")
    _box(d, (70, 200, 460, 480), "GitHub (Public Repo)", [
        "srihasinipadakanti5DK/",
        "sri-sai-balaji-ecommerce",
        "Branch: main",
        "Auto-Deploy Triggers",
    ], DARK, LIGHT)
    _box(d, (580, 170, 1100, 420), "Vercel Hobby (Frontend)", [
        "https://sri-sai-balaji-ecommerce.vercel.app/",
        "Root: frontend/ | Vite -> dist/",
        "Env: VITE_API_BASE_URL (Render HTTPS)",
        "SPA Rewrites: frontend/vercel.json",
    ], TEAL, SOFT_TEAL)
    _box(d, (580, 490, 1100, 770), "Render Free (Backend)", [
        "https://sri-sai-balaji-ecommerce.onrender.com",
        "Root: backend/ | Python 3.14.2 + Uvicorn",
        "TrustedHost + Explicit Vercel CORS",
        "SHOPEASE_DEMO_MODE=true, RAZORPAY_MODE=test",
    ], NAVY, SOFT_NAVY)
    _box(d, (1240, 490, 1730, 770), "Neon Free (PostgreSQL)", [
        "Project: crimson-rain-21856342",
        "Region: AWS Singapore",
        "DB: shopease_academic_demo",
        "Role: shopease_demo_app (SSL)",
    ], TEAL, SOFT_TEAL)
    _arrow(d, (460, 300), (580, 300), "Deploy frontend/")
    _arrow(d, (460, 380), (580, 620), "Deploy backend/")
    _arrow(d, (1100, 630), (1240, 630), "psycopg_pool")
    img.save(OUT_DIR / "10_cloud_deployment_architecture.png")


if __name__ == "__main__":
    gen_01_system_architecture()
    gen_02_frontend_backend_interaction()
    gen_03_er_core_catalog_orders()
    gen_04_er_pos_inventory_audit()
    gen_05_customer_order_workflow()
    gen_06_admin_management_workflow()
    gen_07_pos_billing_workflow()
    gen_08_auth_rbac_flow()
    gen_09_pdf_generation_flow()
    gen_10_cloud_deployment_architecture()
    print("GENERATED_DIAGRAMS=10")
