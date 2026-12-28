"""Generate 04_User_Manual.pdf (text-based manual; screenshots reserved for Step 12.4)."""
from pathlib import Path
from pdf_theme import ShopEaseDocPDF

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "documentation" / "pdf" / "04_User_Manual.pdf"
DIAG = ROOT / "documentation" / "diagrams"


def build():
    pdf = ShopEaseDocPDF(
        doc_title="User Manual",
        doc_code="SSB-DOC-04",
        version="1.0",
    )
    pdf.add_cover_page(
        subtitle="Customer, Administrator, POS Staff & Developer Operations Guide",
        summary=(
            "Step-by-step operational manual for the ShopEase bilingual (Telugu te-IN & English en-IN) academic "
            "demonstration website, covering customer shopping, order tracking, PDF invoices, admin operations, "
            "counter POS billing, local developer setup, and troubleshooting."
        ),
    )
    pdf.init_toc()

    pdf.h1("1. Introduction and Official Access")
    pdf.p(
        "Welcome to the ShopEase User Manual for Sri Sai Balaji Kirana and General Stores (Medak, Telangana - 502110). "
        "This guide explains how to navigate the live academic demonstration website, switch between Telugu and "
        "English, use customer/admin/POS workflows, and run the project locally."
    )
    pdf.callout(
        "Academic Demonstration Notice",
        "Official Website: https://sri-sai-balaji-ecommerce.vercel.app/\n"
        "All products, prices, accounts, and orders are synthetic. Do NOT attempt real payments or expect "
        "physical deliveries. Privileged Admin and POS credentials are not publicly published.",
    )

    pdf.h1("2. Supported User Roles and Navigation")
    pdf.styled_table(
        ["Role", "Access Scope", "Primary Entry Point"],
        [
            ["Guest / Customer", "Browse catalog, search EN/TE, cart, register/login, simulated COD checkout, order tracking, invoice PDF", "https://sri-sai-balaji-ecommerce.vercel.app/"],
            ["POS Staff (staff)", "Counter billing interface, product lookup, counter receipt PDFs", "/admin/pos (requires staff/admin login)"],
            ["Administrator (admin)", "Store dashboard, bilingual product/category editing, inventory adjustments, order tracking, support", "/admin (requires admin login)"],
        ],
        col_widths=[38, 84, 52],
    )

    pdf.h1("3. Customer User Guide")
    pdf.add_diagram(DIAG / "05_customer_order_workflow.png", "Figure 1: Customer Shopping & Order Workflow")
    pdf.h2("3.1 Language Switching (Telugu / English)")
    pdf.p(
        "The storefront defaults to Telugu (te-IN). Use the language toggle buttons ('తెలుగు' / 'English') in the "
        "top header at any time. Your selected language persists across page reloads without clearing your cart."
    )
    pdf.h2("3.2 Product Browsing, Search & Filtering")
    pdf.bullets([
        "Select a category pill (e.g., Cooking Oils, Rice & Grains, Spices) or 'All Categories' to filter items.",
        "Enter English (e.g., 'Rice') or Telugu (e.g., 'బియ్యం') keywords in the search bar.",
        "Inspect unit price, stock availability, and variant options before adding to cart.",
    ])
    pdf.h2("3.3 Shopping Cart, Registration & Demonstration Checkout")
    pdf.bullets([
        "Click 'Add to Cart' on any in-stock item and open the Cart Drawer from the header.",
        "Adjust item quantities (+/-) or remove items; totals update immediately.",
        "Click 'Sign In / Register' to log in with a synthetic customer account (<customer-email> / <password>) or register a new synthetic test account.",
        "In checkout, choose Medak Home Delivery or Free Store Pickup and select Cash on Delivery (COD) for simulated ordering. Online Razorpay charges are disabled in demo mode (HTTP 403).",
    ])
    pdf.h2("3.4 Order History, Tracking, Support & PDF Invoices")
    pdf.bullets([
        "Open your Orders view to inspect order numbers (e.g., ORD-DEMO-0001), item breakdowns, and tracking status.",
        "Click 'Download Invoice (PDF)' to generate a bilingual A4 PDF invoice in your active language.",
        "Use Customer Support (/support) to submit or view support tickets linked to an order.",
    ])

    pdf.h1("4. Administrator User Guide")
    pdf.add_diagram(DIAG / "06_admin_management_workflow.png", "Figure 2: Store Administrator Operations Workflow")
    pdf.bullets([
        "Sign in with an authorized administrator account (<admin-email> / <admin-password>) and navigate to /admin.",
        "Dashboard: Review order counts, inventory alerts, and store summary metrics.",
        "Products & Categories: Create or edit items with both English and Telugu (*_te) names and descriptions.",
        "Inventory: Inspect live stock levels, perform controlled stock adjustments, and audit immutable stock_movements.",
        "Orders & Users: View customer orders, update tracking milestones, and inspect registered user roles.",
    ])

    pdf.h1("5. POS Staff User Guide")
    pdf.add_diagram(DIAG / "07_pos_billing_workflow.png", "Figure 3: Physical Counter POS Billing Workflow")
    pdf.bullets([
        "Sign in with a POS staff or admin account (<staff-email> / <staff-password>) and open /admin/pos.",
        "Search products by English or Telugu name and add items to the counter bill.",
        "Verify quantities against live shared stock and review computed totals.",
        "Select a recorded payment mode (CASH, UPI, or CARD) in demo mode and download the bilingual A4 Counter Sale Receipt PDF.",
    ])

    pdf.h1("6. Developer Local Installation Guide")
    pdf.p(
        "Developers cloning the public GitHub repository can run ShopEase locally using an isolated SQLite "
        "demonstration database (never connect local tests to the hosted Neon database):"
    )
    pdf.code_block(
        "# 1. Clone repository\n"
        "git clone https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce.git\n"
        "cd sri-sai-balaji-ecommerce/backend\n\n"
        "# 2. Backend venv & synthetic SQLite seed (PowerShell)\n"
        "python -m venv .venv\n"
        ".\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt\n"
        "$env:SHOPEASE_ENV='staging'; $env:SHOPEASE_DB_ENGINE='sqlite'\n"
        "$env:SHOPEASE_DB_PATH=\"$env:TEMP\\shopease_local_demo.db\"\n"
        "$env:SHOPEASE_DEMO_MODE='true'; $env:RAZORPAY_MODE='test'\n"
        ".\\.venv\\Scripts\\python.exe seed_demo_data.py --confirm-demo --generate-local-passwords\n"
        ".\\.venv\\Scripts\\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000\n\n"
        "# 3. Frontend (in a second terminal)\n"
        "cd ../frontend && npm install\n"
        "$env:VITE_API_BASE_URL='http://127.0.0.1:8000'\n"
        "npm run dev -- --host localhost --port 5173"
    )

    pdf.h1("7. Common Troubleshooting, FAQ & Safety Restrictions")
    pdf.styled_table(
        ["Symptom", "Cause", "Resolution"],
        [
            ["First page load takes 15-40s", "Render Free / Neon Free cold start after inactivity", "Wait a few seconds and refresh the page."],
            ["Catalog shows temporary error on first hit", "Free-tier cold-start / Neon wake-up", "Refresh the page once backend/DB wake up."],
            ["Razorpay payment button returns error", "SHOPEASE_DEMO_MODE=true intentionally blocks live charges", "Use simulated COD in demo mode."],
            ["Admin / POS route redirects or shows 403", "Logged in as customer or unauthenticated", "Sign in with an authorized staff/admin account."],
        ],
        col_widths=[50, 62, 62],
    )
    pdf.h2("7.1 Official Links")
    pdf.bullets([
        "Public Website: https://sri-sai-balaji-ecommerce.vercel.app/",
        "Backend Health: https://sri-sai-balaji-ecommerce.onrender.com/api/health",
        "Public GitHub: https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce",
    ])

    OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT))
    print(f"WROTE {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
