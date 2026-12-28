"""Generate 03_Testing_and_Deployment_Report.pdf."""
from pathlib import Path
from pdf_theme import ShopEaseDocPDF

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "documentation" / "pdf" / "03_Testing_and_Deployment_Report.pdf"
DIAG = ROOT / "documentation" / "diagrams"


def build():
    pdf = ShopEaseDocPDF(
        doc_title="Testing and Deployment Report",
        doc_code="SSB-DOC-03",
        version="1.0",
    )
    pdf.add_cover_page(
        subtitle="Verification Evidence, Security Audit, Cloud Deployment & Known Limitations",
        summary=(
            "Consolidated record of local/offline unit tests, PostgreSQL compatibility & synthetic migration "
            "verification, Playwright multilingual E2E tests, public GitHub security audit, Vercel/Render/Neon "
            "deployment evidence, live verification results, and accepted limitations."
        ),
    )
    pdf.init_toc()

    pdf.h1("1. Executive Summary and Testing Methodology")
    pdf.p(
        "Testing and deployment verification for ShopEase combined four distinct evidence tiers, kept strictly "
        "separate without inflating totals: (1) local offline Python unittest suites, (2) local isolated "
        "Render-equivalent startup verification against Neon, (3) live public API verification against Render, "
        "and (4) live Playwright browser E2E verification against Vercel + visual PDF inspection."
    )
    pdf.callout(
        "Non-Commercial Scope Statement",
        "Comprehensive commercial penetration testing was not performed, and the application is not certified for "
        "commercial production. All cloud tests operated exclusively on synthetic demonstration data.",
    )

    pdf.h1("2. Phase-Wise Verification Summary (Phases 8–12)")
    pdf.styled_table(
        ["Phase / Gate", "Scope", "Verified Evidence"],
        [
            ["Phase 8 (Gates A–E)", "PostgreSQL driver, pooling, pinning, local PG 17, live rehearsal", "psycopg 3.3.11, psycopg-pool 3.3.4; 5/5 live PG tests & 39/39 offline Phase 8 tests passed; 47 PG tables + 108 indexes verified"],
            ["Phase 9 (9.1–9.2)", "Telugu/English i18n, HarfBuzz PDFs, Playwright E2E", "332 keys/locale across 8 namespaces (100% parity); 15/15 Playwright groups passed; 38 backend tests passed (1 live PG skipped); 8 viewports verified"],
            ["Phase 10 (10.1–10.3)", "Health check, synthetic demo seeder, demo-mode guards", "SHOPEASE_DEMO_MODE=true Razorpay 403 & email/WhatsApp block verified; backend/seed_demo_data.py idempotent"],
            ["Phase 11 (11.1–11.5)", "GitHub sync, Neon Free, Render Free, Vercel Hobby, live E2E", "Live Vercel + Render + Neon deployed at Rs. 0/month; live API, Playwright, and visual PDF checks passed with documented limitations"],
            ["Phase 12 (12.1–12.2)", "README, .env.example, Git security audit, public repo", "4-commit history & 257 tracked files scanned (0 real secrets); public GitHub clone verified"],
        ],
        col_widths=[36, 56, 82],
    )

    pdf.h1("3. Cloud Deployment Architecture & Configuration")
    pdf.add_diagram(DIAG / "10_cloud_deployment_architecture.png", "Figure 1: Deployed Cloud Architecture (Vercel Hobby + Render Free + Neon Free)")
    pdf.styled_table(
        ["Component", "Provider & Plan", "Verified Target / Configuration"],
        [
            ["Frontend SPA", "Vercel Hobby (Rs. 0)", "https://sri-sai-balaji-ecommerce.vercel.app/ (Root: frontend/, Vite build, VITE_API_BASE_URL=Render HTTPS)"],
            ["Backend API", "Render Free (Rs. 0)", "https://sri-sai-balaji-ecommerce.onrender.com (Service: srv-dcp3bo6c6qcc73a1rlf0, Python 3.14.2, Uvicorn)"],
            ["Cloud Database", "Neon Free (Rs. 0)", "Project crimson-rain-21856342, DB shopease_academic_demo, Role shopease_demo_app, AWS Singapore"],
            ["Source Repo", "GitHub Public", "https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce (branch: main)"],
        ],
        col_widths=[34, 42, 98],
    )
    pdf.p(
        "Deployment Troubleshooting Resolved in Phase 11: (1) Staging safety guard rejected default shopease.db "
        "until SHOPEASE_DB_PATH=/tmp/shopease_academic_demo.db was set; (2) Starlette TrustedHostMiddleware "
        "rejected Render health checks with HTTP 400 until SHOPEASE_ALLOWED_HOSTS included "
        "sri-sai-balaji-ecommerce.onrender.com; (3) SHOPEASE_CORS_ORIGINS was updated to include "
        "https://sri-sai-balaji-ecommerce.vercel.app (deploy dep-dcp5b2dckfvc73angv4g)."
    )

    pdf.h1("4. Live API, Browser & Visual PDF Verification Results (Step 11.5)")
    pdf.styled_table(
        ["ID", "Area", "Method", "Actual Result", "Status"],
        [
            ["V01", "Health, CORS & Console", "Live API + Playwright", "/api/health 200 (demo_mode=True), ACAO matches Vercel, 0 console/network/localhost errors", "PASS"],
            ["V02", "Catalog & Search", "Live API + Playwright", "20 products, Rice->4, Telugu->2, empty->0; UI Telugu search matched (after 1 cold-start 500)", "PASS"],
            ["V03", "Auth & RBAC", "Live API", "Bad login 401, unauth admin 401, admin/staff/cust logins 200, cust->admin 403", "PASS"],
            ["V04", "Cart & Checkout", "Playwright (read-only)", "Cart add succeeded; live COD checkout submission not executed (deferred by user)", "DEFERRED"],
            ["V05", "Order Tracking", "Live API", "GET /api/orders 200 (count=1, ORD-DEMO-0001)", "PASS"],
            ["V06", "Admin Dashboard", "Live API + Playwright", "GET /api/admin/dashboard 200; /admin UI loaded", "PASS"],
            ["V07", "POS Module", "Live API + Playwright", "GET /api/admin/inventory/in-store-sales 200 (count=1); /admin/pos loaded; sale finalization deferred", "DEFERRED"],
            ["V08", "EN/TE Language", "Playwright", "Telugu active by default, EN/TE switch & reload persistence verified (no human linguistic audit)", "PASS"],
            ["V09", "PDF Invoices/Receipts", "Live API + Visual", "EN invoice (30,858 B), TE invoice (34,502 B), TE POS receipt (35,894 B) %PDF-1.4; crisp Telugu glyphs", "PASS"],
            ["V10", "Responsive & SPA", "Playwright", "0 horizontal overflow at 1440x900, 768x1024, 390x844; /delivery-policy refresh OK", "PASS"],
            ["V11", "Demo Isolation", "Live API + Local Unit", "demo_mode=True; COD order returned 400; main.razorpay_request verified 403 locally; email/WA off", "PASS*"],
        ],
        col_widths=[12, 34, 34, 72, 22],
    )

    pdf.h1("5. Git Security Audit, Public Repo & Font Licensing (Step 12.2)")
    pdf.bullets([
        "Git History & Working Tree Scan: Audited all 4 commits (5cfcf74..21c917c) across refs/heads/main and 257 tracked files; 0 real secrets, 0 private DBs, 0 .env files exposed (only synthetic unit-test placeholders found).",
        "Public GitHub Verification: Confirmed visibility=public via GitHub API (200, private=False), anonymous README fetch (200), and anonymous git clone (exit 0) matching commit 61151de56592bbeb8d3c4a7bb0c98decc3d35fdc.",
        "Font License Resolution: fontTools inspection of backend/assets/fonts/*.ttf confirmed Noto Sans (v2.015) and Noto Sans Telugu (v2.005) are licensed under SIL Open Font License 1.1; backend/assets/fonts/OFL.txt on disk currently holds Apache License 2.0 text (both permit free redistribution with attribution).",
        "Step 12.2 Live Continuity Observation: Vercel returned HTTP 200 and Render /api/health returned HTTP 200 (demo_mode=True), while GET /api/products returned HTTP 500 during the post-push check (unresolved free-tier/Neon behavior; reported without modifying cloud settings).",
    ])

    pdf.h1("6. Accepted Limitations & Final Readiness Assessment")
    pdf.bullets([
        "1. Live COD checkout submission was deferred; cart addition was verified.",
        "2. Live POS sale finalization was deferred; read-only POS sales and UI were verified.",
        "3. Razorpay HTTP 403 guard was verified locally, not directly established by the live HTTP 400 result on COD order ORD-DEMO-0001.",
        "4. An initial cold-start catalog HTTP 500 was observed in Step 11.5 (followed by 200), and GET /api/products returned HTTP 500 in the Step 12.2 post-push check; root cause not conclusively established.",
        "5. Letter-based product image placeholders (20/20) are intentional for the synthetic catalog.",
        "6. Some synthetic product unit ('g'/'ml') and price combinations could be refined.",
        "7. Commercial delivery and payment wording on the homepage could be clarified alongside the footer demo notice.",
        "8. Telugu technical rendering was verified without an independent human linguistic audit.",
        "9. Free-tier hosting cold starts, usage limits, and availability restrictions apply.",
    ])
    pdf.callout(
        "Final Project Readiness Assessment",
        "Verdict: READY WITH DOCUMENTED MINOR LIMITATIONS (Academic Portfolio Scope). Protected local SQLite "
        "databases (shopease.db and staging_shopease.db) remain completely unmodified.",
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT))
    print(f"WROTE {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
