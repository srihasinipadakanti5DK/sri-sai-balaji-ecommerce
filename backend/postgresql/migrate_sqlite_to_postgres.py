"""Guarded SQLite-to-PostgreSQL migration & reconciliation rehearsal utility.

CRITICAL SAFETY:
- Explicitly refuses backend/shopease.db and backend/staging_shopease.db.
- Never reads backend/.env or DATABASE_URL implicitly.
- Requires explicit disposable target confirmation and exact approved DB name match.
- Opens SQLite sources strictly read-only (?mode=ro) and performs full FK, count,
  Decimal financial, inventory stock, loyalty point, and status reconciliation.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Sequence, Tuple

BACKEND_DIR = Path(__file__).resolve().parents[1]
_PROTECTED_DB_PATHS = frozenset({
    (BACKEND_DIR / "shopease.db").resolve(),
    (BACKEND_DIR / "staging_shopease.db").resolve(),
})
_PROTECTED_DB_NAMES = frozenset({"shopease.db", "staging_shopease.db"})

# Strict 4-Tier Foreign-Key Dependency Order for all 46 application tables.
TABLE_MIGRATION_ORDER: Tuple[str, ...] = (
    # Tier 1: Independent root tables
    "users",
    "categories",
    "products",
    "delivery_areas",
    "document_sequences",
    "notification_templates",
    "permissions",
    "roles",
    "webhook_events",
    # Tier 2: Entities referencing Tier 1
    "addresses",
    "admin_customer_notes",
    "content_pages",
    "faqs",
    "homepage_banners",
    "homepage_content",
    "loyalty_settings",
    "product_variants",
    "discounts",
    "orders",
    "in_store_sales",
    "notification_announcements",
    "notifications",
    "notification_preferences",
    "notification_template_translations",
    "rbac_audit_logs",
    "role_permissions",
    "store_settings",
    "store_settings_audit",
    "user_roles",
    "wishlist_items",
    # Tier 3: Order, POS, inventory, offers, notifications & support
    "cart_items",
    "discount_targets",
    "order_items",
    "order_tracking",
    "payments",
    "invoices",
    "in_store_sale_items",
    "pos_receipts",
    "stock_movements",
    "loyalty_ledger",
    "discount_redemptions",
    "notification_outbox",
    "support_tickets",
    # Tier 4: Dependent leaves
    "refunds",
    "payment_receipts",
    "notification_delivery_logs",
    "support_ticket_messages",
)

# Tables without auto-increment identity PK:
# document_sequences (doc_key, financial_year), loyalty_settings (fixed id=1),
# role_permissions (role_id, permission_id), user_roles (user_id, role_id).
NON_IDENTITY_TABLES = frozenset({
    "document_sequences",
    "loyalty_settings",
    "role_permissions",
    "user_roles",
})
IDENTITY_TABLES: Tuple[str, ...] = tuple(
    t for t in TABLE_MIGRATION_ORDER if t not in NON_IDENTITY_TABLES
)

MONETARY_2DP_COLUMNS: Dict[str, Tuple[str, ...]] = {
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

RATE_4DP_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "loyalty_settings": ("points_per_amount", "spend_unit_amount", "min_eligible_purchase", "point_value_rupees", "max_redeem_percent", "max_redeem_amount"),
}


def _to_decimal(val: Any, places: str = "0.01") -> Optional[Decimal]:
    if val is None:
        return None
    return Decimal(str(val)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def validate_disposable_source_sqlite(source_path: Path) -> Path:
    """Validate that source SQLite database exists, is NOT production/staging, and passes integrity checks."""
    if not isinstance(source_path, Path):
        source_path = Path(source_path)
    resolved = source_path.resolve()
    if resolved in _PROTECTED_DB_PATHS or resolved.name.lower() in _PROTECTED_DB_NAMES:
        raise RuntimeError(
            f"Refusing protected SQLite database '{resolved.name}'. Migration rehearsal requires a disposable copy or synthetic DB."
        )
    if not resolved.is_file():
        raise RuntimeError(f"Disposable SQLite source database does not exist: {resolved}")

    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    try:
        ic = conn.execute("PRAGMA integrity_check").fetchall()
        if ic != [("ok",)]:
            raise RuntimeError(f"Source SQLite failed integrity_check: {ic}")
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise RuntimeError(f"Source SQLite has foreign-key violations: {fk[:5]}")
    finally:
        conn.close()
    return resolved


def collect_sqlite_reconciliation_metrics(source_path: Path) -> dict:
    """Collect read-only table counts, exact Decimal financial totals, stock sums, loyalty sum, and order/payment distributions."""
    resolved = validate_disposable_source_sqlite(source_path)
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        existing_tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        table_counts: Dict[str, int] = {}
        for tbl in TABLE_MIGRATION_ORDER:
            table_counts[tbl] = int(conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]) if tbl in existing_tables else 0

        def _sum_dec(table: str, col: str) -> str:
            if table not in existing_tables:
                return "0.00"
            cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}
            if col not in cols:
                return "0.00"
            total = Decimal("0.00")
            for r in conn.execute(f'SELECT "{col}" AS v FROM "{table}" WHERE "{col}" IS NOT NULL'):
                total += _to_decimal(r["v"], "0.01") or Decimal("0.00")
            return f"{total.quantize(Decimal('0.01'))}"

        stock_sum = 0
        if "product_variants" in existing_tables:
            stock_sum = int(conn.execute("SELECT COALESCE(SUM(stock), 0) FROM product_variants").fetchone()[0])

        loyalty_sum = 0
        if "loyalty_ledger" in existing_tables:
            loyalty_sum = int(conn.execute("SELECT COALESCE(SUM(points_change), 0) FROM loyalty_ledger").fetchone()[0])

        order_status_dist: Dict[str, int] = {}
        if "orders" in existing_tables:
            for r in conn.execute("SELECT order_status, COUNT(*) AS cnt FROM orders GROUP BY order_status").fetchall():
                order_status_dist[str(r["order_status"])] = int(r["cnt"])

        payment_status_dist: Dict[str, int] = {}
        if "payments" in existing_tables:
            for r in conn.execute("SELECT status, COUNT(*) AS cnt FROM payments GROUP BY status").fetchall():
                payment_status_dist[str(r["status"])] = int(r["cnt"])

        return {
            "missing_tables": sorted(set(TABLE_MIGRATION_ORDER) - existing_tables),
            "table_counts": table_counts,
            "monetary_sums": {
                "orders.total": _sum_dec("orders", "total"),
                "payments.amount": _sum_dec("payments", "amount"),
                "refunds.amount": _sum_dec("refunds", "amount"),
                "in_store_sales.total_amount": _sum_dec("in_store_sales", "total_amount"),
                "invoices.grand_total_snapshot": _sum_dec("invoices", "grand_total_snapshot"),
            },
            "stock_sum": stock_sum,
            "loyalty_points_sum": loyalty_sum,
            "order_status_dist": order_status_dist,
            "payment_status_dist": payment_status_dist,
        }
    finally:
        conn.close()


def collect_postgres_reconciliation_metrics(pg_conn) -> dict:
    """Collect matching reconciliation metrics from an initialized PostgreSQL connection."""
    table_counts: Dict[str, int] = {}
    for tbl in TABLE_MIGRATION_ORDER:
        table_counts[tbl] = int(pg_conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()["cnt"])

    def _pg_sum(table: str, col: str) -> str:
        val = pg_conn.execute(f"SELECT COALESCE(SUM({col}), 0) AS s FROM {table}").fetchone()["s"]
        return f"{(_to_decimal(val, '0.01') or Decimal('0.00')).quantize(Decimal('0.01'))}"

    stock_sum = int(pg_conn.execute("SELECT COALESCE(SUM(stock), 0) AS s FROM product_variants").fetchone()["s"])
    loyalty_sum = int(pg_conn.execute("SELECT COALESCE(SUM(points_change), 0) AS s FROM loyalty_ledger").fetchone()["s"])
    order_status_dist = {
        str(r["order_status"]): int(r["cnt"])
        for r in pg_conn.execute("SELECT order_status, COUNT(*) AS cnt FROM orders GROUP BY order_status").fetchall()
    }
    payment_status_dist = {
        str(r["status"]): int(r["cnt"])
        for r in pg_conn.execute("SELECT status, COUNT(*) AS cnt FROM payments GROUP BY status").fetchall()
    }
    return {
        "missing_tables": [],
        "table_counts": table_counts,
        "monetary_sums": {
            "orders.total": _pg_sum("orders", "total"),
            "payments.amount": _pg_sum("payments", "amount"),
            "refunds.amount": _pg_sum("refunds", "amount"),
            "in_store_sales.total_amount": _pg_sum("in_store_sales", "total_amount"),
            "invoices.grand_total_snapshot": _pg_sum("invoices", "grand_total_snapshot"),
        },
        "stock_sum": stock_sum,
        "loyalty_points_sum": loyalty_sum,
        "order_status_dist": order_status_dist,
        "payment_status_dist": payment_status_dist,
    }


def reconcile_snapshots(source_metrics: dict, target_metrics: dict) -> dict:
    """Compare source and target reconciliation snapshots strictly without hiding mismatches."""
    count_mismatches = {}
    for tbl in TABLE_MIGRATION_ORDER:
        sc = int(source_metrics["table_counts"].get(tbl, 0))
        tc = int(target_metrics["table_counts"].get(tbl, 0))
        if sc != tc:
            count_mismatches[tbl] = {"source": sc, "target": tc}

    monetary_mismatches = {}
    for key, s_val in source_metrics["monetary_sums"].items():
        t_val = target_metrics["monetary_sums"].get(key)
        if str(s_val) != str(t_val):
            monetary_mismatches[key] = {"source": s_val, "target": t_val}

    stock_match = int(source_metrics["stock_sum"]) == int(target_metrics["stock_sum"])
    loyalty_match = int(source_metrics["loyalty_points_sum"]) == int(target_metrics["loyalty_points_sum"])
    order_dist_match = source_metrics["order_status_dist"] == target_metrics["order_status_dist"]
    payment_dist_match = source_metrics["payment_status_dist"] == target_metrics["payment_status_dist"]

    matched = (
        not count_mismatches
        and not monetary_mismatches
        and stock_match
        and loyalty_match
        and order_dist_match
        and payment_dist_match
    )
    return {
        "matched": matched,
        "count_mismatches": count_mismatches,
        "monetary_mismatches": monetary_mismatches,
        "stock_match": stock_match,
        "loyalty_match": loyalty_match,
        "order_status_match": order_dist_match,
        "payment_status_match": payment_dist_match,
    }


def convert_row_for_postgres(table: str, row_dict: dict) -> dict:
    """Convert SQLite row values accurately for PostgreSQL NUMERIC precision and NULL preservation."""
    out = dict(row_dict)
    for col in MONETARY_2DP_COLUMNS.get(table, ()):
        if col in out:
            out[col] = _to_decimal(out[col], "0.01")
    for col in RATE_4DP_COLUMNS.get(table, ()):
        if col in out:
            out[col] = _to_decimal(out[col], "0.0001")
    return out


def compute_variant_inventory_reconciliation(
    source_path: Path,
    *,
    opening_stocks: Optional[Dict[int, int]] = None,
) -> dict:
    """Verify opening + additions - deductions == closing stock and order/POS ledger parity."""
    resolved = validate_disposable_source_sqlite(source_path)
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        variants = {
            int(r["id"]): {"variant_id": int(r["id"]), "sku": r["sku"], "actual_closing": int(r["stock"])}
            for r in conn.execute("SELECT id, sku, stock FROM product_variants ORDER BY id").fetchall()
        }
        movements = conn.execute(
            "SELECT id, variant_id, movement_type, quantity_change, stock_before, stock_after FROM stock_movements ORDER BY variant_id, id"
        ).fetchall()

        per_variant: Dict[int, dict] = {}
        mismatches: List[str] = []

        by_vid: Dict[int, list] = {}
        for m in movements:
            by_vid.setdefault(int(m["variant_id"]), []).append(m)

        for vid, vmeta in variants.items():
            mvs = by_vid.get(vid, [])
            if opening_stocks and vid in opening_stocks:
                opening = int(opening_stocks[vid])
            elif mvs:
                opening = int(mvs[0]["stock_before"])
            else:
                opening = vmeta["actual_closing"]

            restocks = 0
            online_sales = 0
            pos_sales = 0
            adjustments = 0
            returns = 0
            cancellations = 0
            additions = 0
            deductions = 0
            chain_valid = True
            prev_after = opening

            for m in mvs:
                qty = int(m["quantity_change"])
                sb = int(m["stock_before"])
                sa = int(m["stock_after"])
                mtype = str(m["movement_type"])
                if sb != prev_after or (sb + qty) != sa or sa < 0:
                    chain_valid = False
                    mismatches.append(f"variant {vid} movement {m['id']} continuity mismatch")
                prev_after = sa
                if qty > 0:
                    additions += qty
                else:
                    deductions += abs(qty)
                if mtype == "restock":
                    restocks += qty
                elif mtype == "online_sale":
                    online_sales += abs(qty)
                elif mtype == "in_store_sale":
                    pos_sales += abs(qty)
                elif mtype == "adjustment":
                    adjustments += qty
                elif mtype == "return":
                    returns += qty
                elif mtype == "online_cancellation":
                    cancellations += qty

            expected_closing = opening + additions - deductions
            actual_closing = vmeta["actual_closing"]
            balanced = chain_valid and (expected_closing == actual_closing)
            if not balanced:
                mismatches.append(
                    f"variant {vid}: expected_closing={expected_closing} != actual_closing={actual_closing}"
                )
            per_variant[vid] = {
                "variant_id": vid,
                "sku": vmeta["sku"],
                "opening_stock": opening,
                "restocks": restocks,
                "online_sales": online_sales,
                "pos_sales": pos_sales,
                "adjustments": adjustments,
                "returns": returns,
                "cancellations": cancellations,
                "additions": additions,
                "deductions": deductions,
                "expected_closing": expected_closing,
                "actual_closing": actual_closing,
                "chain_valid": chain_valid,
                "balanced": balanced,
            }

        order_item_qty = int(
            conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM order_items WHERE variant_id IS NOT NULL").fetchone()[0]
        )
        movement_online_qty = sum(v["online_sales"] for v in per_variant.values())
        pos_item_qty = int(
            conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM in_store_sale_items").fetchone()[0]
        )
        movement_pos_qty = sum(v["pos_sales"] for v in per_variant.values())

        online_qty_match = order_item_qty == movement_online_qty
        pos_qty_match = pos_item_qty == movement_pos_qty
        if not online_qty_match:
            mismatches.append(f"order_items qty ({order_item_qty}) != online_sale movements ({movement_online_qty})")
        if not pos_qty_match:
            mismatches.append(f"in_store_sale_items qty ({pos_item_qty}) != in_store_sale movements ({movement_pos_qty})")

        return {
            "balanced": len(mismatches) == 0,
            "mismatches": mismatches,
            "variant_count": len(per_variant),
            "online_qty_match": online_qty_match,
            "pos_qty_match": pos_qty_match,
            "variants": per_variant,
        }
    finally:
        conn.close()


def compute_payment_and_revenue_reconciliation(source_path: Path) -> dict:
    """Compute exact Decimal payment, refund, receipt, and revenue reconciliation metrics."""
    resolved = validate_disposable_source_sqlite(source_path)
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        def _dec_sum(query: str, params: Tuple[Any, ...] = ()) -> Decimal:
            total = Decimal("0.00")
            for r in conn.execute(query, params).fetchall():
                total += _to_decimal(r[0], "0.01") or Decimal("0.00")
            return total.quantize(Decimal("0.01"))

        collected_statuses = ("paid", "refund_pending", "refund_processing", "refunded", "refund_failed")
        online_sales = _dec_sum("SELECT total FROM orders WHERE order_status <> 'cancelled'")
        online_discounts = _dec_sum("SELECT discount FROM orders WHERE order_status <> 'cancelled'")
        online_collected = _dec_sum(
            "SELECT total FROM orders WHERE payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed')"
        )
        pending_cod = _dec_sum(
            "SELECT total FROM orders WHERE order_status <> 'cancelled' AND payment_method='COD' AND payment_status='pending'"
        )
        pending_razorpay = _dec_sum(
            "SELECT total FROM orders WHERE order_status <> 'cancelled' AND payment_method='RAZORPAY' AND payment_status='pending'"
        )
        failed_payments_amt = _dec_sum(
            "SELECT amount FROM payments WHERE status IN ('failed','verification_failed')"
        )
        successful_refunds = _dec_sum("SELECT amount FROM refunds WHERE status='succeeded'")
        processing_refunds = _dec_sum("SELECT amount FROM refunds WHERE status IN ('refund_pending','processing')")
        pos_sales = _dec_sum("SELECT total_amount FROM in_store_sales")
        pos_discounts = _dec_sum("SELECT discount_amount FROM in_store_sales")

        gross_sales = (online_sales + pos_sales).quantize(Decimal("0.01"))
        gross_collected = (online_collected + pos_sales).quantize(Decimal("0.01"))
        net_collected = (gross_collected - successful_refunds).quantize(Decimal("0.01"))

        mismatches: List[str] = []
        # Verify an order marked paid has a corresponding paid/collected payment record (do not assume payment row == paid!)
        paid_orders = conn.execute(
            "SELECT id, order_number, total, payment_method, payment_status FROM orders WHERE payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed')"
        ).fetchall()
        for o in paid_orders:
            pay_row = conn.execute(
                "SELECT amount, status FROM payments WHERE order_id=? AND status IN ('paid','collected') ORDER BY id DESC LIMIT 1",
                (o["id"],),
            ).fetchone()
            if pay_row is None:
                mismatches.append(f"paid order {o['order_number']} missing paid/collected payment record")
            elif _to_decimal(pay_row["amount"], "0.01") != _to_decimal(o["total"], "0.01"):
                mismatches.append(f"order {o['order_number']} payment amount mismatch")

        # Verify payment rows still in 'created'/'failed' did not mistakenly mark order paid
        unpaid_payments = conn.execute(
            "SELECT p.id, o.order_number, o.payment_status FROM payments p JOIN orders o ON o.id = p.order_id WHERE p.status IN ('created','failed','verification_failed','pending')"
        ).fetchall()
        for p in unpaid_payments:
            if p["payment_status"] in collected_statuses:
                # Only valid if a SEPARATE later retry payment succeeded
                other_paid = conn.execute(
                    "SELECT id FROM payments WHERE order_id=? AND status IN ('paid','collected') LIMIT 1",
                    (conn.execute("SELECT order_id FROM payments WHERE id=?", (p["id"],)).fetchone()[0],),
                ).fetchone()
                if other_paid is None:
                    mismatches.append(f"order {p['order_number']} marked {p['payment_status']} with only unpaid payment #{p['id']}")

        return {
            "reconciled": len(mismatches) == 0,
            "mismatches": mismatches,
            "online_sales": f"{online_sales}",
            "online_discounts": f"{online_discounts}",
            "online_collected": f"{online_collected}",
            "pending_cod": f"{pending_cod}",
            "pending_razorpay": f"{pending_razorpay}",
            "failed_payments_amount": f"{failed_payments_amt}",
            "successful_refunds": f"{successful_refunds}",
            "processing_refunds": f"{processing_refunds}",
            "pos_sales": f"{pos_sales}",
            "pos_discounts": f"{pos_discounts}",
            "gross_combined_sales": f"{gross_sales}",
            "actual_collected_revenue": f"{gross_collected}",
            "net_collected_revenue": f"{net_collected}",
        }
    finally:
        conn.close()


def sequence_sync_sql(table: str) -> str:
    """Return PostgreSQL setval() statement aligning identity sequence safely without resetting active ranges."""
    return (
        f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
        f"COALESCE((SELECT MAX(id) FROM {table}), 1), "
        f"(SELECT COUNT(*) > 0 FROM {table}))"
    )


def build_migration_rehearsal_plan(source_sqlite_path: Path) -> dict:
    """Construct a complete dry-run migration plan & baseline snapshot from a synthetic SQLite DB."""
    resolved = validate_disposable_source_sqlite(source_sqlite_path)
    metrics = collect_sqlite_reconciliation_metrics(resolved)
    sequence_statements = [sequence_sync_sql(tbl) for tbl in IDENTITY_TABLES]
    return {
        "status": "plan_ready",
        "source_path": str(resolved),
        "table_order": list(TABLE_MIGRATION_ORDER),
        "table_count": len(TABLE_MIGRATION_ORDER),
        "identity_sync_count": len(sequence_statements),
        "sequence_sync_sql": sequence_statements,
        "baseline_metrics": metrics,
    }


def run_disposable_migration_rehearsal(
    *,
    source_sqlite_path: Path,
    target_pg_url: str,
    approved_db_name: str,
    confirm_disposable: bool = False,
) -> dict:
    """Execute a full SQLite -> disposable PostgreSQL migration rehearsal inside a transaction.

    Refuses execution unless confirm_disposable=True, psycopg is installed, target DB name
    matches approved_db_name, and target passes disposable identity checks.
    """
    if not confirm_disposable:
        raise RuntimeError("Refusing PostgreSQL migration rehearsal without confirm_disposable=True.")

    resolved_src = validate_disposable_source_sqlite(source_sqlite_path)

    import sys
    tests_dir = BACKEND_DIR / "tests"
    if str(tests_dir) not in sys.path:
        sys.path.insert(0, str(tests_dir))
    import postgres_test_config as pg_cfg  # noqa: E402
    import db_adapter  # noqa: E402

    target = pg_cfg.validate_disposable_postgres_url(target_pg_url)
    if target.database_name.lower() != (approved_db_name or "").strip().lower():
        raise RuntimeError(
            f"Target DB '{target.database_name}' does not match explicitly approved DB name '{approved_db_name}'."
        )
    if not db_adapter.PSYCOPG_AVAILABLE:
        raise RuntimeError("Cannot execute PostgreSQL migration rehearsal: 'psycopg' is not installed.")

    src_conn = sqlite3.connect(f"file:{resolved_src}?mode=ro", uri=True)
    src_conn.row_factory = sqlite3.Row
    pg_conn = db_adapter.open_connection(
        env_engine="postgresql",
        database_url=target.raw_url,
        shopease_env="test",
    )
    try:
        pg_cfg.verify_disposable_postgres_identity(pg_conn, target)
        source_metrics = collect_sqlite_reconciliation_metrics(resolved_src)
        transferred_counts: Dict[str, int] = {}

        with pg_conn:
            for tbl in TABLE_MIGRATION_ORDER:
                cols = [r[1] for r in src_conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                if not cols:
                    transferred_counts[tbl] = 0
                    continue
                rows = src_conn.execute(f'SELECT * FROM "{tbl}"').fetchall()
                if not rows:
                    transferred_counts[tbl] = 0
                    continue
                col_list = ", ".join(cols)
                placeholders = ", ".join("%s" for _ in cols)
                insert_sql = f"INSERT INTO {tbl} ({col_list}) VALUES ({placeholders})"
                batch = []
                for r in rows:
                    converted = convert_row_for_postgres(tbl, dict(r))
                    batch.append(tuple(converted[c] for c in cols))
                pg_conn.executemany(insert_sql, batch)
                transferred_counts[tbl] = len(batch)

            for tbl in IDENTITY_TABLES:
                pg_conn.execute(sequence_sync_sql(tbl))

            target_metrics = collect_postgres_reconciliation_metrics(pg_conn)
            reconciliation = reconcile_snapshots(source_metrics, target_metrics)
            if not reconciliation["matched"]:
                raise RuntimeError(f"Reconciliation mismatch after rehearsal transfer: {reconciliation}")

        return {
            "status": "rehearsal_complete",
            "database_name": target.database_name,
            "masked_url": target.masked_url,
            "transferred_counts": transferred_counts,
            "reconciliation": reconciliation,
        }
    finally:
        src_conn.close()
        pg_conn.close()
