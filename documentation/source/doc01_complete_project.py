"""Generate 01_Complete_Project_Documentation.pdf."""
from pathlib import Path
from pdf_theme import ShopEaseDocPDF

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "documentation" / "pdf" / "01_Complete_Project_Documentation.pdf"
DIAG = ROOT / "documentation" / "diagrams"


def build():
    pdf = ShopEaseDocPDF(
        doc_title="Complete Project Documentation",
        doc_code="SSB-DOC-01",
        version="1.0",
    )
    pdf.add_cover_page(
        subtitle="Comprehensive Academic Project Report & Functional Specification",
        summary=(
            "Full-stack bilingual (Telugu te-IN & English en-IN) e-commerce storefront, administrative store "
            "operations dashboard, and physical counter Point-of-Sale (POS) application built for Sri Sai Balaji "
            "Kirana and General Stores (Medak, Telangana - 502110) as an academic portfolio demonstration."
        ),
    )
    pdf.init_toc()

    pdf.h1("1. Document Version and Project Identification")
    pdf.styled_table(
        ["Attribute", "Details"],
        [
            ["Project Title", "Sri Sai Balaji Kirana and General Stores — ShopEase E-Commerce Platform"],
            ["Document Title", "Complete Project Documentation (SSB-DOC-01, Version 1.0)"],
            ["Developer", "P. Sri Hasini (Sri Hasini Padakanti)"],
            ["Institution", "B.V. Raju Institute of Technology (Autonomous)"],
            ["Department & Degree", "Computer Science and Engineering — Bachelor of Technology (2025–2029)"],
            ["Public Website URL", "https://sri-sai-balaji-ecommerce.vercel.app/"],
            ["Backend Health Endpoint", "https://sri-sai-balaji-ecommerce.onrender.com/api/health"],
            ["Public GitHub Repository", "https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce (branch: main)"],
            ["Academic Designation", "Academic Portfolio Demonstration (Non-Commercial, Rs. 0/month Free Tier)"],
        ],
        col_widths=[55, 119],
    )

    pdf.h1("2. Abstract and Keywords")
    pdf.p(
        "ShopEase is a full-stack web application designed for Sri Sai Balaji Kirana and General Stores, a "
        "neighborhood grocery and general store scenario in Medak, Telangana (502110). The platform unifies online "
        "customer ordering, administrative catalog/inventory management, and walk-in counter Point-of-Sale (POS) "
        "billing into a single shared PostgreSQL database. To serve regional users effectively, the interface "
        "supports Telugu (te-IN) as the primary language and English (en-IN) as the secondary language, including "
        "Telugu Unicode search and on-demand A4 PDF invoice and receipt generation using fpdf2 and uharfbuzz."
    )
    pdf.p(
        "The deployed demonstration runs on zero-cost cloud tiers (Vercel Hobby, Render Free, Neon Free PostgreSQL) "
        "with explicit academic demonstration isolation (SHOPEASE_DEMO_MODE=true) that disables real payment "
        "gateway charges, external notifications, and commercial deliveries."
    )
    pdf.callout(
        "Keywords",
        "E-Commerce, Point-of-Sale (POS), Shared Inventory, FastAPI, React, PostgreSQL, Bilingual Localization "
        "(Telugu/English), Unicode PDF Generation, Role-Based Access Control (RBAC), Academic Portfolio.",
    )

    pdf.h1("3. Introduction and Project Background")
    pdf.p(
        "Neighborhood kirana and general stores in semi-urban India increasingly receive customer requests both at "
        "the physical counter and via phone/digital channels. Managing these two channels with disconnected paper "
        "registers or separate tools creates stock discrepancies, pricing inconsistencies, and manual accounting effort. "
        "ShopEase was engineered across twelve structured phases to model a realistic, unified grocery operations "
        "system while demonstrating modern full-stack software engineering, database migration readiness, security "
        "hardening, multilingual localization, and free-tier cloud deployment."
    )

    pdf.h1("4. Problem Statement and Existing System Limitations")
    pdf.p(
        "Traditional small-retail workflows rely on manual counter billing and informal order tracking, resulting "
        "in the following limitations:"
    )
    pdf.bullets([
        "Fragmented inventory: Walk-in counter sales and online/phone orders do not deduct from a single stock ledger.",
        "Language barrier: Many commercial templates support only English, limiting usability for Telugu-speaking shoppers.",
        "Manual invoicing: Handwritten bills lack standardized GST/itemized summaries and digital order history.",
        "Weak access separation: Shared spreadsheets or single-login tools lack role boundaries between customers, POS staff, and store administrators.",
    ])

    pdf.h1("5. Proposed System, Objectives, and Scope")
    pdf.p(
        "The proposed ShopEase system provides a centralized web platform with three role-scoped interfaces backed "
        "by a relational database:"
    )
    pdf.bullets([
        "Deliver a responsive customer storefront with Telugu (te-IN) and English (en-IN) support, search, filtering, cart, and simulated COD checkout.",
        "Provide an administrative dashboard for bilingual product/category management, stock adjustments, order tracking, and support tickets.",
        "Provide a counter POS module that shares the exact same product variants and stock_movements ledger as online orders.",
        "Generate downloadable Unicode A4 PDF invoices and POS counter receipts in both English and Telugu.",
        "Enforce strict academic demonstration safeguards so no real financial transactions or external messages occur.",
    ])
    pdf.p(
        "Project Scope: This application is strictly an academic demonstration and portfolio project. All live "
        "records are synthetic, and no real commercial operations, revenue, or deliveries are conducted."
    )

    pdf.h1("6. Stakeholder Identification")
    pdf.styled_table(
        ["Stakeholder", "Role in System", "Primary Interactions"],
        [
            ["Customer", "End shopper (synthetic demo accounts)", "Browse catalog, search EN/TE, manage cart, place simulated COD orders, track orders, download invoices"],
            ["POS Staff", "In-store counter operator", "Authenticate with staff role, look up products, calculate bills, record counter sales, download receipts"],
            ["Store Administrator", "Operations manager", "Manage products/categories (*_te), adjust inventory, inspect stock movements, manage orders & support"],
            ["Academic Evaluators", "Professors, recruiters, interviewers", "Evaluate live deployed website, public GitHub code, architecture, testing, and documentation"],
        ],
        col_widths=[38, 48, 88],
    )

    pdf.h1("7. Functional and Non-Functional Requirements")
    pdf.h2("7.1 Functional Requirements")
    pdf.bullets([
        "FR-01 Catalog & Discovery: Category filtering, sorting, pagination, English/Telugu search, and stock visibility.",
        "FR-02 Authentication & RBAC: JWT-based login/registration and role enforcement (customer, staff, admin).",
        "FR-03 Cart & Checkout: Persistent cart state, delivery-area/pickup selection, and simulated COD checkout.",
        "FR-04 Shared Inventory & POS: Counter sales and online orders both record immutable stock_movements.",
        "FR-05 Bilingual UI & PDFs: Instant te-IN/en-IN switching and HarfBuzz-shaped A4 PDF invoices and receipts.",
        "FR-06 Academic Demo Isolation: Backend guards blocking live Razorpay (HTTP 403) and external notifications.",
    ])
    pdf.h2("7.2 Non-Functional Requirements")
    pdf.bullets([
        "NFR-01 Security: PBKDF2 password hashing, JWT signing secrets, rate limiting, CORS, and TrustedHostMiddleware.",
        "NFR-02 Compatibility: Dual SQLite (local development) and PostgreSQL (cloud deployment) adapter.",
        "NFR-03 Responsiveness: Clean layout across desktop (1440x900), tablet (768x1024), and mobile (390x844).",
        "NFR-04 Zero-Cost Hosting: Deployable on free tiers (Vercel Hobby, Render Free, Neon Free) at Rs. 0/month.",
    ])

    pdf.h1("8. Development Methodology and Technology Stack")
    pdf.p(
        "The project followed an iterative, gate-verified 12-phase engineering lifecycle: core backend/frontend "
        "foundation, storefront/POS/inventory integration, PostgreSQL readiness & migration rehearsal (Phase 8), "
        "Telugu/English multilingual implementation & Playwright E2E testing (Phase 9), final optimization & synthetic "
        "demo seeding (Phase 10), free cloud deployment (Phase 11), and documentation/publication (Phase 12)."
    )
    pdf.styled_table(
        ["Layer", "Technology / Library", "Verified Version / Detail"],
        [
            ["Frontend", "React + Vite + oxlint", "React ^19.3.1, Vite ^8.4.0, oxlint ^1.94.0"],
            ["Backend", "Python + FastAPI + Uvicorn", "Python 3.14.2, FastAPI 0.165.2, Uvicorn 0.55.0"],
            ["PostgreSQL Driver", "psycopg[binary] + psycopg-pool", "3.3.11 and 3.3.4"],
            ["PDF & Shaping", "fpdf2 + uharfbuzz + Noto Fonts", "fpdf2 2.9.0, uharfbuzz 0.57.0, Noto Sans & Telugu"],
            ["Cloud Hosting", "Vercel Hobby, Render Free, Neon Free", "Rs. 0/month target mandatory expenditure"],
        ],
        col_widths=[36, 62, 76],
    )

    pdf.h1("9. System Architecture Overview")
    pdf.p(
        "ShopEase uses a decoupled three-tier architecture: a static React SPA served by Vercel Hobby communicates "
        "over HTTPS REST APIs with a FastAPI/Uvicorn backend on Render Free, which connects via SSL connection "
        "pooling (psycopg_pool) to Neon Free PostgreSQL using least-privilege role shopease_demo_app."
    )
    pdf.add_diagram(DIAG / "01_system_architecture.png", "Figure 1: ShopEase Three-Tier System Architecture")

    pdf.h1("10. Functional Modules")
    pdf.h2("10.1 Customer Module")
    pdf.p(
        "Provides bilingual product browsing, category filtering, sorting, Telugu/English search, shopping cart "
        "drawer, customer registration/login, simulated COD checkout (Medak delivery areas or store pickup), order "
        "history, tracking timeline, support tickets, and downloadable PDF invoices."
    )
    pdf.h2("10.2 Administrator Module")
    pdf.p(
        "Provides role-protected store operations (/admin): dashboard metrics, bilingual (*_te) product/category/FAQ "
        "editing, variant management, inventory adjustments, stock_movements audit history, order status/tracking "
        "updates, and user/role visibility."
    )
    pdf.h2("10.3 Point-of-Sale (POS) Module")
    pdf.p(
        "Enables authenticated staff/admin operators (/admin/pos) to look up products, compute counter billing "
        "totals, record CASH/UPI/CARD counter sales, deduct from shared stock, and download bilingual A4 receipts."
    )
    pdf.h2("10.4 Localization, PDF & Notification Subsystems")
    pdf.bullets([
        "Localization: 332 translation keys per locale across 8 namespaces (te-IN default, en-IN fallback) plus X-Language API header.",
        "PDF Generation: On-demand A4 PDFs via backend/pdf_generator.py with NotoSans and NotoSansTelugu fonts.",
        "Notifications & Payments: Template-driven email/SMS/WhatsApp adapters and Razorpay endpoints guarded by SHOPEASE_DEMO_MODE=true.",
    ])

    pdf.h1("11. Database, Implementation, Testing, and Deployment Overview")
    pdf.p(
        "The PostgreSQL schema (backend/postgresql/schema.sql) defines 48 tables (47 application tables plus "
        "schema_migrations). Synthetic demonstration seeding (backend/seed_demo_data.py) populates 20 bilingual "
        "products, 6 categories, 5 demo accounts, 22 Telugu notification translations, sample order ORD-DEMO-0001, "
        "and sample POS sale POS-DEMO-0001."
    )
    pdf.p(
        "Verification combined offline unit suites, local isolated Render-equivalent startup checks, live API "
        "testing, Playwright live browser verification across desktop/tablet/mobile viewports, and visual inspection "
        "of live-downloaded English and Telugu PDFs."
    )

    pdf.h1("12. Outcomes, Safeguards, Limitations, and Future Work")
    pdf.h2("12.1 Key Outcomes & Academic Safeguards")
    pdf.bullets([
        "Publicly accessible full-stack demo deployed at https://sri-sai-balaji-ecommerce.vercel.app/ at Rs. 0/month.",
        "Publicly auditable source repository on GitHub with verified clean history and environment templates.",
        "Backend-enforced SHOPEASE_DEMO_MODE=true preventing live Razorpay charges and external email/WhatsApp delivery.",
    ])
    pdf.h2("12.2 Documented Limitations")
    pdf.bullets([
        "Live COD checkout submission and live POS sale finalization were deferred by user decision during Step 11.5.",
        "Razorpay HTTP 403 guard was verified locally; live existing COD order returned HTTP 400 (not direct live 403 proof).",
        "Initial cold-start GET /api/products requests returned HTTP 500 on free-tier hosting (observed in Step 11.5 and Step 12.2).",
        "Product image placeholders (20/20), bare 'g'/'ml' synthetic units, and homepage payment/delivery copy are minor presentation items.",
        "Telugu rendering was technically verified without an independent human linguistic audit.",
        "Free-tier cold starts and usage limits apply; application is not commercially production-ready.",
    ])
    pdf.h2("12.3 Future Enhancement Opportunities")
    pdf.bullets([
        "Add real product photography via persistent object storage (e.g., S3-compatible bucket) and refine variant unit strings.",
        "Add automated DB connection retry/backoff for Neon Free scale-to-zero wake-up.",
        "Add interactive analytics charts and barcode scanner input for counter POS.",
    ])

    pdf.h1("13. Conclusion, References, and Glossary")
    pdf.p(
        "ShopEase successfully demonstrates end-to-end full-stack engineering—from relational schema design and "
        "bilingual React UX to FastAPI security guards, HarfBuzz Telugu PDFs, and zero-cost cloud deployment—within "
        "a safe, reproducible academic portfolio scope."
    )
    pdf.h2("13.1 Official Project Links")
    pdf.bullets([
        "Public Frontend: https://sri-sai-balaji-ecommerce.vercel.app/",
        "Backend Health API: https://sri-sai-balaji-ecommerce.onrender.com/api/health",
        "Public GitHub Repository: https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce",
    ])
    pdf.h2("13.2 Glossary of Technical Terms")
    pdf.styled_table(
        ["Term", "Definition"],
        [
            ["POS", "Point-of-Sale: In-store counter billing interface sharing inventory with online orders."],
            ["RBAC", "Role-Based Access Control: Restricting endpoints by user role (customer, staff, admin)."],
            ["JWT", "JSON Web Token: Signed bearer token used for stateless API authentication."],
            ["SPA", "Single-Page Application: Client-rendered React app routed via index.html rewrites."],
            ["HarfBuzz", "Text shaping engine (uharfbuzz) used by fpdf2 for accurate Telugu conjunct glyph rendering."],
        ],
        col_widths=[36, 138],
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT))
    print(f"WROTE {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
