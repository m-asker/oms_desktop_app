from __future__ import annotations

import os
import re
from datetime import date, datetime
from decimal import Decimal
from db.connection import get_connection


# ============================================================================
# External SQL Loader (loads all named queries from sql/queries.sql)
# ============================================================================

QUERIES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "sql",
    "queries.sql",
)

_NAME_MARKER_RE = re.compile(r"^--\s*name:\s*([A-Za-z0-9_]+)\s*$", re.IGNORECASE)


def _load_queries(path: str = QUERIES_PATH) -> dict[str, str]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"SQL queries file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    queries: dict[str, str] = {}
    current_name: str | None = None
    buffer: list[str] = []

    def _flush() -> None:
        if current_name is None:
            return
        # Trim leading/trailing blank lines and pure `--` section comment lines
        start = 0
        end = len(buffer)
        while start < end and (not buffer[start].strip() or buffer[start].lstrip().startswith("--")):
            start += 1
        while end > start and (not buffer[end - 1].strip() or buffer[end - 1].lstrip().startswith("--")):
            end -= 1
        queries[current_name] = "".join(buffer[start:end]).strip()

    for line in lines:
        match = _NAME_MARKER_RE.match(line.strip())
        if match:
            _flush()
            current_name = match.group(1)
            buffer = []
        elif current_name is not None:
            buffer.append(line)

    _flush()
    return queries


QUERIES: dict[str, str] = _load_queries()


def get_query(name: str) -> str:
    try:
        return QUERIES[name]
    except KeyError as exc:
        raise KeyError(f"Query '{name}' not found in {QUERIES_PATH}") from exc


# SQL display constants kept for UI views (loaded from sql/queries.sql)
SQL_RA_PRODUCTS_OVER_PRICE = get_query("sql_ra_products_over_price")
SQL_RA_CUSTOMERS_JOIN_ORDERS = get_query("sql_ra_customers_join_orders")
SQL_TOP_CUSTOMERS_COMPLETED = get_query("sql_top_customers_completed")
SQL_UNORDERED_WAREHOUSE_PRODUCTS = get_query("sql_unordered_warehouse_products")


# ============================================================================
# Shared Helpers & Reconciliation Logic
# ============================================================================

def _rows_to_dicts(cursor) -> list[dict]:
    cols = [col[0] for col in cursor.description]
    out = []
    for row in cursor.fetchall():
        item = {}
        for idx, col in enumerate(cols):
            val = row[idx]
            if isinstance(val, Decimal):
                val = float(val)
            item[col] = val
        out.append(item)
    return out


def compute_reconciliation_flag(
    order_status: str,
    order_total: float,
    paid_completed: float,
    payment_count: int,
    failed_count: int,
    pending_count: int,
) -> str:
    if order_status == "Cancelled":
        return "Cancelled"
    diff = round(paid_completed - order_total, 2)
    if payment_count == 0:
        if order_status in ("Shipped", "Delivered"):
            return "Shipped Unpaid"
        return "Unpaid"
    if abs(diff) < 0.01:
        return "Reconciled"
    if order_status in ("Shipped", "Delivered") and paid_completed < order_total:
        return "Shipped Unpaid" if paid_completed == 0 else "Amount Mismatch"
    if paid_completed > 0 and abs(diff) >= 0.01:
        return "Amount Mismatch"
    if failed_count > 0:
        return "Payment Failed"
    if pending_count > 0:
        return "Pending Payment"
    return "Unpaid"


# ============================================================================
# Operations Dashboard Queries
# ============================================================================

def fetch_dashboard_summary() -> dict:
    with get_connection() as conn:
        cur = conn.cursor()

        cur.execute(get_query("dashboard_kpis"))
        kpis = _rows_to_dicts(cur)[0]

        cur.execute(get_query("dashboard_warehouse_perf"))
        warehouse_perf = _rows_to_dicts(cur)

        cur.execute(get_query("dashboard_fulfillment"))
        fulfillment = _rows_to_dicts(cur)[0]

    orders = fetch_orders()
    alerts = [
        o for o in orders
        if o["Reconciliation"] in ("Amount Mismatch", "Shipped Unpaid", "Payment Failed", "Unpaid")
    ]
    kpis["Alert_Count"] = len(alerts)

    return {
        "kpis": kpis,
        "recent_orders": orders[:10],
        "alerts": alerts,
        "warehouse_perf": warehouse_perf,
        "fulfillment": fulfillment,
    }


# ============================================================================
# Orders & Order Details Queries
# ============================================================================

def fetch_orders(status_filter: str = "All", search: str = "", customer_id: int | None = None) -> list[dict]:
    params = (status_filter or "All", customer_id, search.strip())
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_orders"), params)
        rows = _rows_to_dicts(cur)

    for r in rows:
        r["Reconciliation"] = compute_reconciliation_flag(
            r["Order_Status"],
            r["Total_Amount"],
            r["Paid_Completed"],
            r["Payment_Count"],
            r["Failed_Payments"],
            r["Pending_Payments"],
        )
        r["Balance_Due"] = round(max(0.0, r["Total_Amount"] - r["Paid_Completed"]), 2)
    return rows


def fetch_order_detail(order_id: int) -> dict | None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_order_header"), (order_id,))
        order_rows = _rows_to_dicts(cur)
        if not order_rows:
            return None
        order = order_rows[0]

        cur.execute(get_query("fetch_order_items"), (order_id,))
        items = _rows_to_dicts(cur)

        cur.execute(get_query("fetch_order_payments"), (order_id,))
        payments = _rows_to_dicts(cur)

    cust_city = (order.get("Customer_City") or "").strip().lower()
    same_city_count = 0
    for it in items:
        wh_city = (it.get("Warehouse_City") or "").strip().lower()
        it["Fulfillment"] = "Same-City" if (cust_city and cust_city == wh_city) else "Inter-City"
        if it["Fulfillment"] == "Same-City":
            same_city_count += 1
        it["Price_Changed"] = abs(it["Unit_Price_At_Purchase"] - it["Current_Catalog_Price"]) >= 0.01

    paid_completed = round(sum(p["Total_Amount"] for p in payments if p["Payment_Status"] == "Completed"), 2)
    failed_cnt = sum(1 for p in payments if p["Payment_Status"] == "Failed")
    pending_cnt = sum(1 for p in payments if p["Payment_Status"] == "Pending")

    order["Paid_Completed"] = paid_completed
    order["Balance_Due"] = round(max(0.0, order["Total_Amount"] - paid_completed), 2)
    order["Reconciliation"] = compute_reconciliation_flag(
        order["Order_Status"], order["Total_Amount"], paid_completed, len(payments), failed_cnt, pending_cnt
    )
    order["Same_City_Lines"] = same_city_count
    order["Inter_City_Lines"] = len(items) - same_city_count

    return {"order": order, "items": items, "payments": payments}


def update_order_status(order_id: int, new_status: str) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("update_order_status"), (new_status, order_id))
        conn.commit()


def fetch_ra_customers_join_orders() -> list[dict]:
    """Relational Algebra: pi_(Full_Name, Order_ID, Total_Amount)(Customers JOIN Orders)"""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_ra_customers_join_orders"))
        return _rows_to_dicts(cur)


def create_order_transaction(
    customer_id: int,
    order_date: str,
    order_status: str,
    items: list[dict],
    initial_payment: dict | None = None,
) -> int:
    """
    Atomic transaction:
      1. Looks up authoritative Products.Unit_Price (locks Unit_Price_At_Purchase)
      2. Inserts Orders row
      3. Inserts Order_Items rows
      4. Optionally inserts initial Payments row
    """
    if not items:
        raise ValueError("Cannot create an order with zero items.")

    conn = get_connection(autocommit=False)
    try:
        cur = conn.cursor()
        locked_items = []
        total_amount = Decimal("0.00")

        for item in items:
            pid = int(item["product_id"])
            qty = int(item["quantity"])
            if qty <= 0:
                raise ValueError("Quantity must be greater than zero.")
            cur.execute(get_query("get_product_unit_price"), (pid,))
            row = cur.fetchone()
            if not row:
                raise ValueError(f"Product ID {pid} does not exist.")
            unit_price = Decimal(str(row[0]))
            total_amount += unit_price * qty
            locked_items.append((pid, qty, unit_price))

        cur.execute(
            get_query("insert_order"),
            (customer_id, order_date, order_status, total_amount),
        )
        order_id = int(cur.fetchone()[0])

        for pid, qty, unit_price in locked_items:
            cur.execute(
                get_query("insert_order_item_from_product"),
                (order_id, qty, pid),
            )

        if initial_payment:
            pay_amount = Decimal(str(initial_payment.get("total_amount", total_amount)))
            cur.execute(
                get_query("insert_payment"),
                (
                    order_id,
                    datetime.now(),
                    initial_payment["payment_method"],
                    initial_payment["payment_status"],
                    pay_amount,
                    initial_payment.get("transaction_reference") or None,
                ),
            )
            cur.fetchone()

        conn.commit()
        return order_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================================
# Warehouses Queries & Unordered Stock Analytics
# ============================================================================

def fetch_warehouses(search: str = "") -> list[dict]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_warehouses"), (search.strip(),))
        rows = _rows_to_dicts(cur)

    for r in rows:
        sqft = r["Total_Square_Feet"] or 0
        skus = r["SKU_Count"] or 0
        r["SqFt_Per_SKU"] = round(sqft / skus, 1) if (sqft > 0 and skus > 0) else 0.0
        r["Rev_Per_SqFt"] = round(r["Total_Revenue"] / sqft, 2) if sqft > 0 else 0.0
    return rows


def create_warehouse(name: str, city: str, total_sqft: int | None) -> int:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("create_warehouse"), (name.strip(), city.strip(), total_sqft))
        wid = int(cur.fetchone()[0])
        conn.commit()
        return wid


def update_warehouse(warehouse_id: int, name: str, city: str, total_sqft: int | None) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("update_warehouse"), (name.strip(), city.strip(), total_sqft, warehouse_id))
        conn.commit()


def delete_warehouse(warehouse_id: int) -> tuple[bool, str, int]:
    """FK-protected delete: checks linked products first."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("count_warehouse_products"), (warehouse_id,))
        linked = int(cur.fetchone()[0])
        if linked > 0:
            return (
                False,
                f"Cannot delete warehouse: {linked} product(s) are still assigned to it. Reassign them first.",
                linked,
            )
        cur.execute(get_query("delete_warehouse"), (warehouse_id,))
        conn.commit()
        return True, "Warehouse deleted successfully.", 0


def fetch_unordered_products_in_warehouse(warehouse_name: str = "Cairo Warehouse") -> list[dict]:
    """SQL Requirement: Products stocked in a given warehouse never ordered in any transaction."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_unordered_products_in_warehouse"), (warehouse_name,))
        return _rows_to_dicts(cur)


# ============================================================================
# Products Queries & Relational Algebra Selection
# ============================================================================

def fetch_products(
    search: str = "",
    category: str = "All",
    warehouse_id: int | None = None,
    min_price_exclusive: float | None = None,
) -> list[dict]:
    min_price_param = Decimal(str(min_price_exclusive)) if min_price_exclusive is not None else None
    params = (search.strip(), category or "All", warehouse_id, min_price_param)
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_products"), params)
        return _rows_to_dicts(cur)


def fetch_product_categories() -> list[str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_product_categories"))
        return [r[0] for r in cur.fetchall()]


def fetch_ra_products_over_price(threshold: float = 100.0) -> list[dict]:
    """Relational Algebra: sigma_(Unit_Price > threshold)(Products)"""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_ra_products_over_price"), (Decimal(str(threshold)),))
        return _rows_to_dicts(cur)


def create_product(name: str, category: str, unit_price: float, warehouse_id: int) -> int:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            get_query("create_product"),
            (name.strip(), category.strip() or None, Decimal(str(unit_price)), warehouse_id),
        )
        pid = int(cur.fetchone()[0])
        conn.commit()
        return pid


def update_product(product_id: int, name: str, category: str, unit_price: float, warehouse_id: int) -> None:
    """Updating Products.Unit_Price NEVER alters historical Order_Items.Unit_Price_At_Purchase."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            get_query("update_product"),
            (name.strip(), category.strip() or None, Decimal(str(unit_price)), warehouse_id, product_id),
        )
        conn.commit()


def reassign_product_warehouse(product_id: int, new_warehouse_id: int) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("reassign_product_warehouse"), (new_warehouse_id, product_id))
        conn.commit()


def delete_product(product_id: int) -> tuple[bool, str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("count_product_order_items"), (product_id,))
        refs = int(cur.fetchone()[0])
        if refs > 0:
            return (
                False,
                f"Cannot delete product: it appears in {refs} historical order line item(s).",
            )
        cur.execute(get_query("delete_product"), (product_id,))
        conn.commit()
        return True, "Product deleted successfully."


# ============================================================================
# Customers Queries & Top Customers Leaderboard
# ============================================================================

def fetch_customers(search: str = "", city: str = "All") -> list[dict]:
    params = (search.strip(), city or "All")
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_customers"), params)
        rows = _rows_to_dicts(cur)

    for r in rows:
        cnt = r["Order_Count"] or 0
        r["AOV"] = round(r["Lifetime_Spend"] / cnt, 2) if cnt > 0 else 0.0
    return rows


def fetch_customer_cities() -> list[str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_customer_cities"))
        return [r[0] for r in cur.fetchall()]


def fetch_top_customers_completed(top_n: int = 5) -> list[dict]:
    """SQL Requirement: Top N customers by aggregate order expenditure across Completed transactions."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_top_customers_completed"), (int(top_n),))
        return _rows_to_dicts(cur)


def create_customer(full_name: str, email: str, city: str, registration_date: str | None = None) -> int:
    reg = registration_date or date.today().isoformat()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            get_query("create_customer"),
            (full_name.strip(), email.strip(), city.strip() or None, reg),
        )
        cid = int(cur.fetchone()[0])
        conn.commit()
        return cid


def update_customer(customer_id: int, full_name: str, email: str, city: str, registration_date: str) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            get_query("update_customer"),
            (full_name.strip(), email.strip(), city.strip() or None, registration_date.strip(), customer_id),
        )
        conn.commit()


def delete_customer(customer_id: int) -> tuple[bool, str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("count_customer_orders"), (customer_id,))
        orders_cnt = int(cur.fetchone()[0])
        if orders_cnt > 0:
            return (
                False,
                f"Cannot delete customer: {orders_cnt} order(s) are linked to this account.",
            )
        cur.execute(get_query("delete_customer"), (customer_id,))
        conn.commit()
        return True, "Customer deleted successfully."


# ============================================================================
# Payments & Reconciliation Queries
# ============================================================================

def fetch_payments(status_filter: str = "All", search: str = "") -> list[dict]:
    db_status = "All" if (not status_filter or status_filter in ("All", "Mismatch")) else status_filter
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_payments"), (db_status, search.strip()))
        rows = _rows_to_dicts(cur)

        cur.execute(get_query("fetch_order_paid_totals"))
        order_paid = {int(oid): float(paid) for oid, paid in cur.fetchall()}

    for r in rows:
        paid = order_paid.get(r["Order_ID"], 0.0)
        diff = round(paid - r["Order_Total"], 2)
        if r["Payment_Status"] == "Completed" and abs(diff) >= 0.01:
            r["Reconciliation"] = "Amount Mismatch"
        elif r["Payment_Status"] == "Failed":
            r["Reconciliation"] = "Payment Failed"
        elif r["Payment_Status"] == "Pending":
            r["Reconciliation"] = "Pending Payment"
        elif r["Payment_Status"] == "Refunded":
            r["Reconciliation"] = "Refunded"
        else:
            r["Reconciliation"] = "Reconciled"

    if status_filter == "Mismatch":
        rows = [r for r in rows if r["Reconciliation"] != "Reconciled"]
    return rows


def fetch_unpaid_or_underpaid_orders() -> list[dict]:
    return [
        o for o in fetch_orders()
        if o["Order_Status"] != "Cancelled" and o["Balance_Due"] > 0.009
    ]


def fetch_payment_method_breakdown() -> list[dict]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(get_query("fetch_payment_method_breakdown"))
        return _rows_to_dicts(cur)


def record_payment(
    order_id: int,
    payment_method: str,
    payment_status: str,
    total_amount: float,
    transaction_reference: str = "",
) -> int:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            get_query("insert_payment"),
            (
                order_id,
                datetime.now(),
                payment_method.strip(),
                payment_status.strip(),
                Decimal(str(total_amount)),
                transaction_reference.strip() or None,
            ),
        )
        pid = int(cur.fetchone()[0])
        conn.commit()
        return pid


def update_payment_status(payment_id: int, new_status: str) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        if new_status != "Completed":
            raise ValueError("Only completion is supported by this action.")
        cur.execute(get_query("update_payment_status"), (new_status, payment_id))
        if cur.rowcount == 0:
            raise ValueError("Payment does not exist or is not Pending/Failed.")
        conn.commit()
