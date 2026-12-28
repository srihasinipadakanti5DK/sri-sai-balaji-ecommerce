"""Generate 02_Technical_Architecture_and_Design.pdf."""
from pathlib import Path
from pdf_theme import ShopEaseDocPDF

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "documentation" / "pdf" / "02_Technical_Architecture_and_Design.pdf"
DIAG = ROOT / "documentation" / "diagrams"


def build():
    pdf = ShopEaseDocPDF(
        doc_title="Technical Architecture and Design",
        doc_code="SSB-DOC-02",
        version="1.0",
    )
    pdf.add_cover_page(
        subtitle="System Design, Algorithms, Schema, API Contracts & Security Architecture",
        summary=(
            "Detailed engineering specification covering React + Vite frontend architecture, FastAPI backend "
            "lifecycle, dual SQLite/PostgreSQL adapter, 48-table schema, core business algorithms, Unicode "
            "localization, HarfBuzz PDF generation, and academic demonstration security controls."
        ),
    )
    pdf.init_toc()

    pdf.h1("1. Technical Overview and Architecture Objectives")
    pdf.p(
        "ShopEase is architected as a modular, API-first web application separating presentation (React SPA), "
        "business/security enforcement (FastAPI), and relational persistence (PostgreSQL in cloud demo, SQLite in "
        "local development). Key architectural objectives include shared online/POS inventory consistency, strict "
        "role-based access control, bilingual te-IN/en-IN parity, deterministic local setup, and zero-cost cloud hosting."
    )

    pdf.h1("2. Complete System & Component Architecture")
    pdf.add_diagram(DIAG / "01_system_architecture.png", "Figure 1: Complete Three-Tier System Architecture")
    pdf.add_diagram(DIAG / "02_frontend_backend_interaction.png", "Figure 2: Frontend-Backend Request & Middleware Pipeline")

    pdf.h1("3. Frontend Architecture (React + Vite)")
    pdf.h2("3.1 Component Organization & Routing")
    pdf.p(
        "The frontend (frontend/src/) is built with React 19.3.1 and Vite 8.4.0. Client-side routing in App.jsx "
        "maps storefront (/), policy/support routes (/delivery-policy, /support), customer order routes, and "
        "role-protected administrative/POS routes (/admin, /admin/pos) wrapped in AdminRouteGuard.jsx. Vercel's "
        "frontend/vercel.json rewrites non-asset paths to /index.html to support direct URL refresh."
    )
    pdf.h2("3.2 State Management & API Client")
    pdf.bullets([
        "AuthContext.jsx: Manages JWT token persistence (localStorage key shopease_access_token) and current user profile.",
        "CartContext.jsx: Manages shopping cart items, quantities, and live subtotal calculation.",
        "LanguageContext.jsx: Manages active locale (te-IN default, en-IN fallback) across 332 keys and 8 namespaces.",
        "api/client.js: Central fetch wrapper attaching Authorization: Bearer <token> and X-Language headers; enforces non-localhost HTTPS VITE_API_BASE_URL in production builds (mirrored at build time by vite.config.js).",
    ])

    pdf.h1("4. Backend Architecture (FastAPI + Uvicorn)")
    pdf.h2("4.1 Application Structure & Lifecycle")
    pdf.p(
        "The backend (backend/main.py) initializes middleware in _configure_security_middleware(): CORSMiddleware "
        "(explicit SHOPEASE_CORS_ORIGINS) and TrustedHostMiddleware (explicit SHOPEASE_ALLOWED_HOSTS, no wildcards). "
        "Startup/shutdown handlers (@app.on_event('startup') / 'shutdown') call init_db_pool(), init_db(), and close_db_pool()."
    )
    pdf.h2("4.2 Request-Response Lifecycle & Validation")
    pdf.bullets([
        "Host & Origin Validation: Starlette TrustedHostMiddleware rejects unknown Host headers (HTTP 400); CORSMiddleware validates Origin.",
        "Rate Limiting: SlidingWindowRateLimiter (bounded process-local deque map, max 10,000 buckets) protects auth and payment routes (HTTP 429 + Retry-After).",
        "Schema Validation: Pydantic BaseModel inputs validate field lengths, numeric bounds, and types (HTTP 422).",
        "Error Handling: Explicit HTTPException codes (400, 401, 403, 404, 409, 503) prevent silent failures.",
    ])

    pdf.h1("5. Authentication and Role-Based Access Control (RBAC)")
    pdf.add_diagram(DIAG / "08_auth_rbac_flow.png", "Figure 3: Authentication, Rate Limiting & RBAC Enforcement")
    pdf.p(
        "Passwords are hashed with PBKDF2-HMAC-SHA256 using random salts. Successful login issues a JWT signed "
        "with SHOPEASE_SECRET_KEY (24-hour expiry). In SHOPEASE_ENV=production, startup aborts if SHOPEASE_SECRET_KEY "
        "is missing or shorter than 32 characters."
    )
    pdf.styled_table(
        ["Endpoint Group", "Public", "Customer", "Staff (POS)", "Admin"],
        [
            ["/api/health, /api/products, /api/categories", "Allow", "Allow", "Allow", "Allow"],
            ["/api/orders, /api/orders/checkout, /api/orders/{id}/invoice/pdf", "401", "Allow (Own)", "Allow (Own)", "Allow"],
            ["/api/admin/inventory/in-store-sales*, /api/admin/dashboard", "401", "403", "Allow", "Allow"],
            ["/api/admin/products*, /api/admin/orders*", "401", "403", "Allow (Staff)", "Allow"],
        ],
        col_widths=[74, 22, 26, 26, 26],
    )

    pdf.h1("6. Database Architecture & Modular ER Diagrams")
    pdf.p(
        "backend/db_adapter.py provides a unified connection and SQL compatibility layer supporting SQLite for "
        "local development and PostgreSQL (psycopg 3.3.11 + psycopg_pool 3.3.4) for cloud deployment. Pool sizing "
        "is configurable via SHOPEASE_PG_POOL_MIN (default 2) through SHOPEASE_PG_POOL_MAX_LIFETIME (default 1800s). "
        "In staging mode, database.py refuses to open the protected local shopease.db file."
    )
    pdf.add_diagram(DIAG / "03_er_core_catalog_orders.png", "Figure 4: Modular ER Diagram — Users, Catalog & Online Orders")
    pdf.add_diagram(DIAG / "04_er_pos_inventory_audit.png", "Figure 5: Modular ER Diagram — POS, Inventory, Payments & Support")

    pdf.h2("6.1 Migration & Seeding Architecture")
    pdf.p(
        "PostgreSQL initialization uses backend/postgresql/schema.sql (48 tables) and seed_reference_data.sql "
        "(including 22 te-IN notification template translations). backend/postgresql/migrate_sqlite_to_postgres.py "
        "supports deterministic SQLite-to-PostgreSQL rehearsal. Synthetic demo seeding (backend/seed_demo_data.py) "
        "requires --confirm-demo or SHOPEASE_DEMO_SEED_CONFIRMED=true."
    )

    pdf.h1("7. Core Workflows and Business Algorithms")
    pdf.add_diagram(DIAG / "05_customer_order_workflow.png", "Figure 6: Customer Order Workflow")
    pdf.add_diagram(DIAG / "06_admin_management_workflow.png", "Figure 7: Admin Management Workflow")
    pdf.add_diagram(DIAG / "07_pos_billing_workflow.png", "Figure 8: Physical Counter POS Billing Workflow")

    pdf.h2("7.1 Atomic Order & POS Inventory Deduction Algorithm")
    pdf.bullets([
        "Purpose: Prevent overselling across concurrent online orders and counter POS sales.",
        "Input: Authenticated user/staff ID, list of (product_id, variant_id, quantity).",
        "Steps: Begin DB transaction -> fetch current stock_qty -> validate quantity > 0 and stock_qty >= quantity -> deduct stock_qty -> insert order_items / in_store_sale_items -> append immutable stock_movements row -> commit.",
        "Complexity: O(k) database queries/updates for k line items in a basket.",
        "Error Conditions: HTTP 400/409 on insufficient stock or inactive product; transaction rolls back cleanly.",
    ])
    pdf.code_block(
        "BEGIN TRANSACTION\n"
        "FOR item IN cart_items:\n"
        "  row = SELECT stock_qty, price FROM products/variants WHERE id = item.id\n"
        "  IF row.stock_qty < item.qty: ROLLBACK; RAISE HTTP 400 ('Insufficient stock')\n"
        "  UPDATE products/variants SET stock_qty = stock_qty - item.qty\n"
        "  INSERT INTO stock_movements (qty_change = -item.qty, stock_before, stock_after)\n"
        "COMMIT"
    )

    pdf.h2("7.2 Bilingual Search & Localization Algorithm")
    pdf.p(
        "Product search normalizes query strings with Unicode NFC (unicodedata.normalize('NFC', q)) in backend/i18n.py "
        "and matches case-insensitively against both English (name, description) and Telugu (name_te, description_te) "
        "columns. API responses resolve localized labels using X-Language (te-IN default, en-IN fallback)."
    )

    pdf.h2("7.3 PDF Generation & HarfBuzz Shaping Flow")
    pdf.add_diagram(DIAG / "09_pdf_generation_flow.png", "Figure 9: On-Demand Unicode A4 PDF Generation Flow")
    pdf.p(
        "backend/pdf_generator.py registers NotoSans (Latin) and NotoSansTelugu (Telugu) TTF fonts in fpdf2 with "
        "uharfbuzz shaping and set_fallback_fonts(['NotoSansTelugu'], exact_match=True). PDFs are rendered in "
        "memory (no ephemeral disk writes required) and streamed with Content-Type: application/pdf."
    )

    pdf.h1("8. REST API Endpoint Inventory")
    pdf.styled_table(
        ["Method & Path", "Auth", "Purpose"],
        [
            ["GET /api/health", "Public", "Service health and demo_mode status"],
            ["POST /api/auth/register, /api/auth/login", "Public (Rate-limited)", "User registration and JWT issuance"],
            ["GET /api/products, /api/categories", "Public", "Catalog listing, EN/TE search, categories"],
            ["POST /api/orders/checkout, GET /api/orders", "Customer JWT", "Simulated COD checkout & order history"],
            ["POST /api/payments/razorpay/create/{order_id}", "Customer JWT", "Blocked with HTTP 403 in SHOPEASE_DEMO_MODE=true"],
            ["GET /api/admin/dashboard, /api/admin/orders", "Admin/Staff JWT", "Store metrics and order management"],
            ["GET /api/admin/inventory/in-store-sales", "Admin/Staff JWT", "Counter POS sales history"],
            ["GET /api/orders/{id}/invoice/pdf", "Owner/Admin JWT", "Downloadable A4 invoice PDF (X-Language)"],
            ["GET /api/admin/inventory/in-store-sales/{id}/receipt/pdf", "Admin/Staff JWT", "Downloadable A4 POS receipt PDF"],
        ],
        col_widths=[78, 34, 62],
    )

    pdf.h1("9. Cloud Deployment, Security & Technical Limitations")
    pdf.add_diagram(DIAG / "10_cloud_deployment_architecture.png", "Figure 10: Cloud Deployment Architecture (Vercel + Render + Neon)")
    pdf.p(
        "Security controls include TrustedHostMiddleware, explicit CORS origins, rate-limited auth endpoints, "
        "least-privilege Neon role shopease_demo_app, and SHOPEASE_DEMO_MODE=true blocking Razorpay and external "
        "email/WhatsApp delivery. Technical limitations include free-tier cold starts (Render Free / Neon Free "
        "scale-to-zero), process-local rate limiting (not shared across multi-worker instances), and absence of "
        "persistent object storage for product photos."
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT))
    print(f"WROTE {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
