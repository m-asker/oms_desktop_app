from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from db.connection import get_connection


# ============================================================================
# SQL Constants Displayed in Embedded Relational Algebra & Analytics Panels
# ============================================================================

SQL_RA_PRODUCTS_OVER_PRICE = (
    "SELECT Product_ID, Product_Name, Category, Unit_Price, Warehouse_ID\n"
    "FROM Products\n"
    "WHERE Unit_Price > {threshold}\n"
    "ORDER BY Unit_Price DESC;"
)

SQL_RA_CUSTOMERS_JOIN_ORDERS = (
    "SELECT c.Full_Name, o.Order_ID, o.Total_Amount\n"
    "FROM Customers c\n"
    "INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID\n"
    "ORDER BY o.Order_ID DESC;"
)

SQL_TOP_CUSTOMERS_COMPLETED = (
    "SELECT TOP ({top_n})\n"
    "    c.Customer_ID,\n"
    "    c.Full_Name,\n"
    "    c.Email,\n"
    "    c.City,\n"
    "    COUNT(DISTINCT o.Order_ID) AS Completed_Orders,\n"
    "    SUM(p.Total_Amount) AS Total_Expenditure\n"
    "FROM Customers c\n"
    "INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID\n"
    "INNER JOIN Payments p ON o.Order_ID = p.Order_ID\n"
    "WHERE p.Payment_Status = 'Completed'\n"
    "GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City\n"
    "ORDER BY Total_Expenditure DESC;"
)

SQL_UNORDERED_WAREHOUSE_PRODUCTS = (
    "SELECT p.Product_ID, p.Product_Name, p.Category, p.Unit_Price, w.Warehouse_Name\n"
    "FROM Products p\n"
    "INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID\n"
    "LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID\n"
    "WHERE w.Warehouse_Name = '{warehouse_name}'\n"
    "  AND oi.Product_ID IS NULL\n"
    "ORDER BY p.Product_Name;"
)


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

        cur.execute("""
            SELECT
                (SELECT COUNT(*) FROM Orders) AS Total_Orders,
                (SELECT COUNT(*) FROM Orders WHERE Order_Status IN ('Pending', 'Processing')) AS Open_Orders,
                (SELECT ISNULL(SUM(Total_Amount), 0) FROM Orders WHERE Order_Status <> 'Cancelled') AS Active_Order_Volume,
                (SELECT ISNULL(SUM(Total_Amount), 0) FROM Payments WHERE Payment_Status = 'Completed') AS Completed_Revenue,
                (SELECT COUNT(*) FROM Warehouses) AS Warehouse_Count,
                (SELECT COUNT(*) FROM Products) AS Product_Count,
                (SELECT COUNT(*) FROM Customers) AS Customer_Count
        """)
        kpis = _rows_to_dicts(cur)[0]

        cur.execute("""
            SELECT
                w.Warehouse_ID,
                w.Warehouse_Name,
                w.City,
                w.Total_Square_Feet,
                COUNT(DISTINCT p.Product_ID) AS SKU_Count,
                ISNULL(SUM(oi.Quantity * oi.Unit_Price_At_Purchase), 0) AS Total_Revenue
            FROM Warehouses w
            LEFT JOIN Products p ON w.Warehouse_ID = p.Warehouse_ID
            LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID
            GROUP BY w.Warehouse_ID, w.Warehouse_Name, w.City, w.Total_Square_Feet
            ORDER BY Total_Revenue DESC, w.Warehouse_Name
        """)
        warehouse_perf = _rows_to_dicts(cur)

        cur.execute("""
            SELECT
                SUM(CASE WHEN LOWER(ISNULL(c.City, '')) = LOWER(ISNULL(w.City, '')) AND c.City IS NOT NULL THEN 1 ELSE 0 END) AS Same_City_Lines,
                SUM(CASE WHEN LOWER(ISNULL(c.City, '')) <> LOWER(ISNULL(w.City, '')) OR c.City IS NULL THEN 1 ELSE 0 END) AS Inter_City_Lines,
                COUNT(*) AS Total_Lines
            FROM Order_Items oi
            INNER JOIN Orders o ON oi.Order_ID = o.Order_ID
            INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
            INNER JOIN Products p ON oi.Product_ID = p.Product_ID
            INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
        """)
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
    query = """
        SELECT
            o.Order_ID,
            o.Customer_ID,
            c.Full_Name AS Customer_Name,
            c.City AS Customer_City,
            o.Order_Date,
            o.Order_Status,
            o.Total_Amount,
            (SELECT COUNT(*) FROM Order_Items oi WHERE oi.Order_ID = o.Order_ID) AS Item_Lines,
            (SELECT ISNULL(SUM(oi.Quantity), 0) FROM Order_Items oi WHERE oi.Order_ID = o.Order_ID) AS Total_Qty,
            (SELECT ISNULL(SUM(CASE WHEN p.Payment_Status = 'Completed' THEN p.Total_Amount ELSE 0 END), 0)
             FROM Payments p WHERE p.Order_ID = o.Order_ID) AS Paid_Completed,
            (SELECT COUNT(*) FROM Payments p WHERE p.Order_ID = o.Order_ID) AS Payment_Count,
            (SELECT COUNT(*) FROM Payments p WHERE p.Order_ID = o.Order_ID AND p.Payment_Status = 'Failed') AS Failed_Payments,
            (SELECT COUNT(*) FROM Payments p WHERE p.Order_ID = o.Order_ID AND p.Payment_Status = 'Pending') AS Pending_Payments
        FROM Orders o
        INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
        WHERE 1 = 1
    """
    params = []
    if status_filter and status_filter != "All":
        query += " AND o.Order_Status = ?"
        params.append(status_filter)
    if customer_id is not None:
        query += " AND o.Customer_ID = ?"
        params.append(customer_id)
    if search.strip():
        like = f"%{search.strip()}%"
        query += " AND (CAST(o.Order_ID AS VARCHAR(20)) LIKE ? OR c.Full_Name LIKE ? OR ISNULL(c.City, '') LIKE ?)"
        params.extend([like, like, like])

    query += " ORDER BY o.Order_Date DESC, o.Order_ID DESC"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, params)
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
        cur.execute("""
            SELECT
                o.Order_ID, o.Customer_ID, o.Order_Date, o.Order_Status, o.Total_Amount,
                c.Full_Name AS Customer_Name, c.Email AS Customer_Email, c.City AS Customer_City
            FROM Orders o
            INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
            WHERE o.Order_ID = ?
        """, (order_id,))
        order_rows = _rows_to_dicts(cur)
        if not order_rows:
            return None
        order = order_rows[0]

        cur.execute("""
            SELECT
                oi.Item_ID,
                oi.Order_ID,
                oi.Product_ID,
                p.Product_Name,
                ISNULL(p.Category, 'Uncategorized') AS Category,
                oi.Quantity,
                oi.Unit_Price_At_Purchase,
                p.Unit_Price AS Current_Catalog_Price,
                (oi.Quantity * oi.Unit_Price_At_Purchase) AS Line_Total,
                w.Warehouse_ID,
                w.Warehouse_Name,
                w.City AS Warehouse_City
            FROM Order_Items oi
            INNER JOIN Products p ON oi.Product_ID = p.Product_ID
            INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
            WHERE oi.Order_ID = ?
            ORDER BY oi.Item_ID
        """, (order_id,))
        items = _rows_to_dicts(cur)

        cur.execute("""
            SELECT Payment_ID, Order_ID, Payment_Date, Payment_Method,
                   Payment_Status, Total_Amount, ISNULL(Transaction_Reference, '') AS Transaction_Reference
            FROM Payments
            WHERE Order_ID = ?
            ORDER BY Payment_ID DESC
        """, (order_id,))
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
        cur.execute(
            "UPDATE Orders SET Order_Status = ? WHERE Order_ID = ?",
            (new_status, order_id),
        )
        conn.commit()


def fetch_ra_customers_join_orders() -> list[dict]:
    """Relational Algebra: pi_(Full_Name, Order_ID, Total_Amount)(Customers JOIN Orders)"""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT c.Full_Name, o.Order_ID, o.Total_Amount
            FROM Customers c
            INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID
            ORDER BY o.Order_ID DESC
        """)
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
            cur.execute("SELECT Unit_Price FROM Products WHERE Product_ID = ?", (pid,))
            row = cur.fetchone()
            if not row:
                raise ValueError(f"Product ID {pid} does not exist.")
            unit_price = Decimal(str(row[0]))
            total_amount += unit_price * qty
            locked_items.append((pid, qty, unit_price))

        cur.execute(
            """
            INSERT INTO Orders (Customer_ID, Order_Date, Order_Status, Total_Amount)
            OUTPUT INSERTED.Order_ID
            VALUES (?, ?, ?, ?)
            """,
            (customer_id, order_date, order_status, total_amount),
        )
        order_id = int(cur.fetchone()[0])

        for pid, qty, unit_price in locked_items:
            cur.execute(
                """
                INSERT INTO Order_Items (Order_ID, Product_ID, Quantity, Unit_Price_At_Purchase)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, pid, qty, unit_price),
            )

        if initial_payment:
            pay_amount = Decimal(str(initial_payment.get("total_amount", total_amount)))
            cur.execute(
                """
                INSERT INTO Payments (Order_ID, Payment_Date, Payment_Method, Payment_Status, Total_Amount, Transaction_Reference)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    datetime.now(),
                    initial_payment["payment_method"],
                    initial_payment["payment_status"],
                    pay_amount,
                    initial_payment.get("transaction_reference") or None,
                ),
            )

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
    query = """
        SELECT
            w.Warehouse_ID,
            w.Warehouse_Name,
            w.City,
            w.Total_Square_Feet,
            COUNT(DISTINCT p.Product_ID) AS SKU_Count,
            ISNULL(SUM(oi.Quantity * oi.Unit_Price_At_Purchase), 0) AS Total_Revenue,
            ISNULL(SUM(oi.Quantity), 0) AS Units_Sold
        FROM Warehouses w
        LEFT JOIN Products p ON w.Warehouse_ID = p.Warehouse_ID
        LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID
        WHERE 1 = 1
    """
    params = []
    if search.strip():
        like = f"%{search.strip()}%"
        query += " AND (w.Warehouse_Name LIKE ? OR w.City LIKE ?)"
        params.extend([like, like])

    query += """
        GROUP BY w.Warehouse_ID, w.Warehouse_Name, w.City, w.Total_Square_Feet
        ORDER BY w.Warehouse_ID
    """
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, params)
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
        cur.execute(
            """
            INSERT INTO Warehouses (Warehouse_Name, City, Total_Square_Feet)
            OUTPUT INSERTED.Warehouse_ID
            VALUES (?, ?, ?)
            """,
            (name.strip(), city.strip(), total_sqft),
        )
        wid = int(cur.fetchone()[0])
        conn.commit()
        return wid


def update_warehouse(warehouse_id: int, name: str, city: str, total_sqft: int | None) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE Warehouses
            SET Warehouse_Name = ?, City = ?, Total_Square_Feet = ?
            WHERE Warehouse_ID = ?
            """,
            (name.strip(), city.strip(), total_sqft, warehouse_id),
        )
        conn.commit()


def delete_warehouse(warehouse_id: int) -> tuple[bool, str, int]:
    """FK-protected delete: checks linked products first."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM Products WHERE Warehouse_ID = ?", (warehouse_id,))
        linked = int(cur.fetchone()[0])
        if linked > 0:
            return (
                False,
                f"Cannot delete warehouse: {linked} product(s) are still assigned to it. Reassign them first.",
                linked,
            )
        cur.execute("DELETE FROM Warehouses WHERE Warehouse_ID = ?", (warehouse_id,))
        conn.commit()
        return True, "Warehouse deleted successfully.", 0


def fetch_unordered_products_in_warehouse(warehouse_name: str = "Cairo Warehouse") -> list[dict]:
    """SQL Requirement: Products stocked in a given warehouse never ordered in any transaction."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT p.Product_ID, p.Product_Name, ISNULL(p.Category, 'Uncategorized') AS Category,
                   p.Unit_Price, w.Warehouse_Name, w.Warehouse_ID
            FROM Products p
            INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
            LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID
            WHERE w.Warehouse_Name = ?
              AND oi.Product_ID IS NULL
            ORDER BY p.Product_Name
            """,
            (warehouse_name,),
        )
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
    query = """
        SELECT
            p.Product_ID,
            p.Product_Name,
            ISNULL(p.Category, 'Uncategorized') AS Category,
            p.Unit_Price,
            p.Warehouse_ID,
            w.Warehouse_Name,
            w.City AS Warehouse_City,
            ISNULL(SUM(oi.Quantity), 0) AS Units_Sold,
            ISNULL(SUM(oi.Quantity * oi.Unit_Price_At_Purchase), 0) AS Revenue
        FROM Products p
        INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
        LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID
        WHERE 1 = 1
    """
    params = []
    if search.strip():
        like = f"%{search.strip()}%"
        query += " AND (p.Product_Name LIKE ? OR ISNULL(p.Category, '') LIKE ? OR w.Warehouse_Name LIKE ?)"
        params.extend([like, like, like])
    if category and category != "All":
        query += " AND ISNULL(p.Category, 'Uncategorized') = ?"
        params.append(category)
    if warehouse_id is not None:
        query += " AND p.Warehouse_ID = ?"
        params.append(warehouse_id)
    if min_price_exclusive is not None:
        query += " AND p.Unit_Price > ?"
        params.append(min_price_exclusive)

    query += """
        GROUP BY p.Product_ID, p.Product_Name, p.Category, p.Unit_Price, p.Warehouse_ID, w.Warehouse_Name, w.City
        ORDER BY p.Product_ID
    """
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, params)
        return _rows_to_dicts(cur)


def fetch_product_categories() -> list[str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT ISNULL(Category, 'Uncategorized') FROM Products ORDER BY 1")
        return [r[0] for r in cur.fetchall()]


def fetch_ra_products_over_price(threshold: float = 100.0) -> list[dict]:
    """Relational Algebra: sigma_(Unit_Price > threshold)(Products)"""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT p.Product_ID, p.Product_Name, ISNULL(p.Category, 'Uncategorized') AS Category,
                   p.Unit_Price, p.Warehouse_ID, w.Warehouse_Name
            FROM Products p
            INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
            WHERE p.Unit_Price > ?
            ORDER BY p.Unit_Price DESC
            """,
            (threshold,),
        )
        return _rows_to_dicts(cur)


def create_product(name: str, category: str, unit_price: float, warehouse_id: int) -> int:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO Products (Product_Name, Category, Unit_Price, Warehouse_ID)
            OUTPUT INSERTED.Product_ID
            VALUES (?, ?, ?, ?)
            """,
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
            """
            UPDATE Products
            SET Product_Name = ?, Category = ?, Unit_Price = ?, Warehouse_ID = ?
            WHERE Product_ID = ?
            """,
            (name.strip(), category.strip() or None, Decimal(str(unit_price)), warehouse_id, product_id),
        )
        conn.commit()


def reassign_product_warehouse(product_id: int, new_warehouse_id: int) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE Products SET Warehouse_ID = ? WHERE Product_ID = ?",
            (new_warehouse_id, product_id),
        )
        conn.commit()


def delete_product(product_id: int) -> tuple[bool, str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM Order_Items WHERE Product_ID = ?", (product_id,))
        refs = int(cur.fetchone()[0])
        if refs > 0:
            return (
                False,
                f"Cannot delete product: it appears in {refs} historical order line item(s).",
            )
        cur.execute("DELETE FROM Products WHERE Product_ID = ?", (product_id,))
        conn.commit()
        return True, "Product deleted successfully."


# ============================================================================
# Customers Queries & Top Customers Leaderboard
# ============================================================================

def fetch_customers(search: str = "", city: str = "All") -> list[dict]:
    query = """
        SELECT
            c.Customer_ID,
            c.Full_Name,
            c.Email,
            ISNULL(c.City, '') AS City,
            c.Registration_Date,
            COUNT(DISTINCT o.Order_ID) AS Order_Count,
            ISNULL(SUM(CASE WHEN o.Order_Status <> 'Cancelled' THEN o.Total_Amount ELSE 0 END), 0) AS Lifetime_Spend
        FROM Customers c
        LEFT JOIN Orders o ON c.Customer_ID = o.Customer_ID
        WHERE 1 = 1
    """
    params = []
    if search.strip():
        like = f"%{search.strip()}%"
        query += (
            " AND (c.Full_Name LIKE ? OR c.Email LIKE ? OR ISNULL(c.City, '') LIKE ? "
            "OR CAST(c.Customer_ID AS VARCHAR(20)) LIKE ?)"
        )
        params.extend([like, like, like, like])
    if city and city != "All":
        query += " AND ISNULL(c.City, '') = ?"
        params.append(city)

    query += """
        GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City, c.Registration_Date
        ORDER BY c.Customer_ID
    """
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, params)
        rows = _rows_to_dicts(cur)

    for r in rows:
        cnt = r["Order_Count"] or 0
        r["AOV"] = round(r["Lifetime_Spend"] / cnt, 2) if cnt > 0 else 0.0
    return rows


def fetch_customer_cities() -> list[str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT City FROM Customers WHERE City IS NOT NULL AND City <> '' ORDER BY City")
        return [r[0] for r in cur.fetchall()]


def fetch_top_customers_completed(top_n: int = 5) -> list[dict]:
    """SQL Requirement: Top N customers by aggregate order expenditure across Completed transactions."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT TOP (?)
                c.Customer_ID,
                c.Full_Name,
                c.Email,
                ISNULL(c.City, '') AS City,
                COUNT(DISTINCT o.Order_ID) AS Completed_Orders,
                SUM(p.Total_Amount) AS Total_Expenditure
            FROM Customers c
            INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID
            INNER JOIN Payments p ON o.Order_ID = p.Order_ID
            WHERE p.Payment_Status = 'Completed'
            GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City
            ORDER BY Total_Expenditure DESC
            """,
            (int(top_n),),
        )
        return _rows_to_dicts(cur)


def create_customer(full_name: str, email: str, city: str, registration_date: str | None = None) -> int:
    reg = registration_date or date.today().isoformat()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO Customers (Full_Name, Email, City, Registration_Date)
            OUTPUT INSERTED.Customer_ID
            VALUES (?, ?, ?, ?)
            """,
            (full_name.strip(), email.strip(), city.strip() or None, reg),
        )
        cid = int(cur.fetchone()[0])
        conn.commit()
        return cid


def update_customer(customer_id: int, full_name: str, email: str, city: str, registration_date: str) -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE Customers
            SET Full_Name = ?, Email = ?, City = ?, Registration_Date = ?
            WHERE Customer_ID = ?
            """,
            (full_name.strip(), email.strip(), city.strip() or None, registration_date.strip(), customer_id),
        )
        conn.commit()


def delete_customer(customer_id: int) -> tuple[bool, str]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM Orders WHERE Customer_ID = ?", (customer_id,))
        orders_cnt = int(cur.fetchone()[0])
        if orders_cnt > 0:
            return (
                False,
                f"Cannot delete customer: {orders_cnt} order(s) are linked to this account.",
            )
        cur.execute("DELETE FROM Customers WHERE Customer_ID = ?", (customer_id,))
        conn.commit()
        return True, "Customer deleted successfully."


# ============================================================================
# Payments & Reconciliation Queries
# ============================================================================

def fetch_payments(status_filter: str = "All", search: str = "") -> list[dict]:
    query = """
        SELECT
            p.Payment_ID,
            p.Order_ID,
            c.Full_Name AS Customer_Name,
            o.Order_Status,
            o.Total_Amount AS Order_Total,
            p.Payment_Date,
            p.Payment_Method,
            p.Payment_Status,
            p.Total_Amount AS Payment_Amount,
            ISNULL(p.Transaction_Reference, '') AS Transaction_Reference
        FROM Payments p
        INNER JOIN Orders o ON p.Order_ID = o.Order_ID
        INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
        WHERE 1 = 1
    """
    params = []
    if status_filter and status_filter not in ("All", "Mismatch"):
        query += " AND p.Payment_Status = ?"
        params.append(status_filter)
    if search.strip():
        like = f"%{search.strip()}%"
        query += (
            " AND (CAST(p.Payment_ID AS VARCHAR(20)) LIKE ? OR CAST(p.Order_ID AS VARCHAR(20)) LIKE ? "
            "OR c.Full_Name LIKE ? OR ISNULL(p.Transaction_Reference, '') LIKE ? OR p.Payment_Method LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    query += " ORDER BY p.Payment_ID DESC"
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, params)
        rows = _rows_to_dicts(cur)

    order_paid = {}
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT Order_ID, ISNULL(SUM(CASE WHEN Payment_Status = 'Completed' THEN Total_Amount ELSE 0 END), 0)
            FROM Payments
            GROUP BY Order_ID
        """)
        for oid, paid in cur.fetchall():
            order_paid[int(oid)] = float(paid)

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
        cur.execute("""
            SELECT Payment_Method, COUNT(*) AS Txn_Count, ISNULL(SUM(Total_Amount), 0) AS Total_Volume
            FROM Payments
            WHERE Payment_Status = 'Completed'
            GROUP BY Payment_Method
            ORDER BY Total_Volume DESC
        """)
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
            """
            INSERT INTO Payments (Order_ID, Payment_Date, Payment_Method, Payment_Status, Total_Amount, Transaction_Reference)
            OUTPUT INSERTED.Payment_ID
            VALUES (?, ?, ?, ?, ?, ?)
            """,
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
        cur.execute(
            "UPDATE Payments SET Payment_Status = ?, Payment_Date = ISNULL(Payment_Date, GETDATE()) WHERE Payment_ID = ?",
            (new_status, payment_id),
        )
        conn.commit()
