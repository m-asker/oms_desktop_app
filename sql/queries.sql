-- ============================================================================
-- OMS Control - Complete SQL & Relational Algebra Query Catalog (T-SQL)
-- ============================================================================
-- Aligned with Silberschatz, Korth & Sudarshan:
--   - Chapter 2: Relational Model & Relational Algebra (annotated per query)
--   - Chapter 3: Introduction to SQL (WITH CTEs, AS aliases, FROM/WHERE joins,
--                COALESCE, NOT IN subqueries, INSERT INTO ... SELECT)
--
-- Loaded at runtime by db/repository.py using `-- name: <query_name>` markers.
-- Note on T-SQL dialect: SQL Server uses `+` for string concatenation rather
-- than ISO SQL `||` shown in Ch. 3 documentation, and `?` for pyodbc params.
-- ============================================================================

-- ============================================================================
-- Display / Analytics SQL Templates (Rendered in Embedded UI Panels)
-- ============================================================================

-- name: sql_ra_products_over_price
-- Sec 5.2 | RA: sigma_(Unit_Price > 100)(Products)
SELECT Product_ID, Product_Name, Category, Unit_Price, Warehouse_ID
FROM Products
WHERE Unit_Price > {threshold}
ORDER BY Unit_Price DESC;

-- name: sql_ra_customers_join_orders
-- Sec 2.2 | RA: pi_(Full_Name, Order_ID, Total_Amount)(Customers |><| Orders)
SELECT c.Full_Name, o.Order_ID, o.Total_Amount
FROM Customers AS c, Orders AS o
WHERE c.Customer_ID = o.Customer_ID
ORDER BY o.Order_ID ASC;

-- name: sql_top_customers_completed
-- Sec 6.2 | RA: Top5(tau_(Total_Expenditure DESC)(gamma_(Customer_ID, Full_Name, City; COUNT(DISTINCT Order_ID), SUM(Pay_Amount))((Customers |><| Orders) |><| P)))
SELECT TOP ({top_n})
    c.Customer_ID,
    c.Full_Name,
    c.Email,
    c.City,
    COUNT(DISTINCT o.Order_ID) AS Completed_Orders,
    SUM(p.Total_Amount) AS Total_Expenditure
FROM Customers AS c, Orders AS o, Payments AS p
WHERE c.Customer_ID = o.Customer_ID
  AND o.Order_ID = p.Order_ID
  AND p.Payment_Status = 'Completed'
GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City
ORDER BY Total_Expenditure DESC;

-- name: sql_unordered_warehouse_products
-- Sec 4.2 | RA: pi_(Product_ID, Product_Name, Category, Unit_Price)((CairoProds - OrderedProds) |><| Products)
SELECT p.Product_ID, p.Product_Name, p.Category, p.Unit_Price, w.Warehouse_Name
FROM Products AS p, Warehouses AS w
WHERE p.Warehouse_ID = w.Warehouse_ID
  AND w.Warehouse_Name = '{warehouse_name}'
  AND p.Product_ID NOT IN (
      SELECT Product_ID
      FROM Order_Items
  )
ORDER BY p.Product_Name;

-- ============================================================================
-- 1. Operations Dashboard
-- ============================================================================

-- name: dashboard_kpis
-- Sec 1.1 | Active Order Revenue, Open Fulfillment Queue & Entity Counts
-- RA: Result <- Rev x Queue x Cnt x CompletedRev x WhCnt x ProdCnt x CustCnt
WITH Active_Rev (Active_Order_Volume) AS (
    SELECT COALESCE(SUM(Total_Amount), 0)
    FROM Orders
    WHERE Order_Status <> 'Cancelled'
),
Open_Queue (Open_Orders) AS (
    SELECT COUNT(Order_ID)
    FROM Orders
    WHERE Order_Status IN ('Pending', 'Processing')
),
Total_Cnt (Total_Orders) AS (
    SELECT COUNT(*)
    FROM Orders
),
Completed_Rev (Completed_Revenue) AS (
    SELECT COALESCE(SUM(Total_Amount), 0)
    FROM Payments
    WHERE Payment_Status = 'Completed'
),
Wh_Cnt (Warehouse_Count) AS (
    SELECT COUNT(*)
    FROM Warehouses
),
Prod_Cnt (Product_Count) AS (
    SELECT COUNT(*)
    FROM Products
),
Cust_Cnt (Customer_Count) AS (
    SELECT COUNT(*)
    FROM Customers
)
SELECT
    Total_Cnt.Total_Orders,
    Open_Queue.Open_Orders,
    Active_Rev.Active_Order_Volume,
    Completed_Rev.Completed_Revenue,
    Wh_Cnt.Warehouse_Count,
    Prod_Cnt.Product_Count,
    Cust_Cnt.Customer_Count
FROM Active_Rev, Open_Queue, Total_Cnt, Completed_Rev, Wh_Cnt, Prod_Cnt, Cust_Cnt;

-- name: dashboard_warehouse_perf
-- Sec 1.2 | Warehouse Revenue Performance
-- RA: tau_(Revenue DESC)(gamma_(Warehouse_ID, Warehouse_Name, City; SUM(Quantity * Unit_Price_At_Purchase))(Warehouses =|><| Products =|><| Order_Items))
SELECT
    w.Warehouse_ID,
    w.Warehouse_Name,
    w.City,
    w.Total_Square_Feet,
    COUNT(DISTINCT p.Product_ID) AS SKU_Count,
    COALESCE(SUM(oi.Quantity * oi.Unit_Price_At_Purchase), 0) AS Total_Revenue
FROM Warehouses AS w
LEFT OUTER JOIN Products AS p ON w.Warehouse_ID = p.Warehouse_ID
LEFT OUTER JOIN Order_Items AS oi ON p.Product_ID = oi.Product_ID
GROUP BY w.Warehouse_ID, w.Warehouse_Name, w.City, w.Total_Square_Feet
ORDER BY Total_Revenue DESC, w.Warehouse_Name;

-- name: dashboard_fulfillment
-- Sec 1.3 | Cross-City Fulfillment Efficiency
-- RA: Lines <- pi_(Cust_City, Wh_City)((((Order_Items |><| Orders) |><| C) |><| Products) |><| W); Result <- SameCity x InterCity
WITH Line_Cities (Cust_City, Wh_City) AS (
    SELECT LOWER(c.City), LOWER(w.City)
    FROM Order_Items AS oi, Orders AS o, Customers AS c, Products AS p, Warehouses AS w
    WHERE oi.Order_ID = o.Order_ID
      AND o.Customer_ID = c.Customer_ID
      AND oi.Product_ID = p.Product_ID
      AND p.Warehouse_ID = w.Warehouse_ID
),
Same_City (Same_City_Lines) AS (
    SELECT COUNT(*)
    FROM Line_Cities
    WHERE Cust_City IS NOT NULL AND Cust_City = Wh_City
),
Inter_City (Inter_City_Lines) AS (
    SELECT COUNT(*)
    FROM Line_Cities
    WHERE Cust_City IS NULL OR Cust_City <> Wh_City
),
Total_Line_Cnt (Total_Lines) AS (
    SELECT COUNT(*)
    FROM Line_Cities
)
SELECT
    Same_City.Same_City_Lines,
    Inter_City.Inter_City_Lines,
    Total_Line_Cnt.Total_Lines
FROM Same_City, Inter_City, Total_Line_Cnt;

-- name: fetch_reconciliation_alerts
-- Sec 1.4 | Payment Reconciliation Alerts
-- RA: sigma_(|Total_Amount - Completed_Paid| >= 0.01)(OrderCust =|><| Paid)
SELECT
    o.Order_ID,
    c.Full_Name,
    o.Order_Status,
    o.Total_Amount AS Order_Total,
    COALESCE(SUM(p.Total_Amount), 0) AS Completed_Paid,
    o.Total_Amount - COALESCE(SUM(p.Total_Amount), 0) AS Balance_Due
FROM Orders AS o
INNER JOIN Customers AS c ON o.Customer_ID = c.Customer_ID
LEFT OUTER JOIN Payments AS p
    ON o.Order_ID = p.Order_ID AND p.Payment_Status = 'Completed'
WHERE o.Order_Status <> 'Cancelled'
GROUP BY o.Order_ID, c.Full_Name, o.Order_Status, o.Total_Amount
HAVING ABS(o.Total_Amount - COALESCE(SUM(p.Total_Amount), 0)) >= 0.01
ORDER BY o.Order_ID DESC;

-- ============================================================================
-- 2. Orders & Order Details Sub-Page
-- ============================================================================

-- name: fetch_orders
-- Sec 2.1 | Orders Directory with Status, Customer & Search Filters
-- RA: tau_(Order_Date DESC, Order_ID DESC)(gamma_(...; COUNT(Item_ID), SUM(Quantity))((Filtered |><| Customers) =|><| Order_Items))
DECLARE @StatusFilter VARCHAR(20)  = ?;
DECLARE @CustomerID   INT          = ?;
DECLARE @Search       VARCHAR(200) = ?;
DECLARE @Like         VARCHAR(202) = '%' + @Search + '%';

WITH Payment_Summary AS (
    SELECT
        Order_ID,
        COALESCE(SUM(CASE WHEN Payment_Status = 'Completed' THEN Total_Amount ELSE 0 END), 0) AS Paid_Completed,
        COUNT(*) AS Payment_Count,
        SUM(CASE WHEN Payment_Status = 'Failed' THEN 1 ELSE 0 END) AS Failed_Payments,
        SUM(CASE WHEN Payment_Status = 'Pending' THEN 1 ELSE 0 END) AS Pending_Payments
    FROM Payments
    GROUP BY Order_ID
)
SELECT
    o.Order_ID,
    o.Customer_ID,
    c.Full_Name AS Customer_Name,
    c.City AS Customer_City,
    o.Order_Date,
    o.Order_Status,
    o.Total_Amount,
    COUNT(oi.Item_ID) AS Item_Lines,
    COALESCE(SUM(oi.Quantity), 0) AS Total_Qty,
    COALESCE(ps.Paid_Completed, 0) AS Paid_Completed,
    COALESCE(ps.Payment_Count, 0) AS Payment_Count,
    COALESCE(ps.Failed_Payments, 0) AS Failed_Payments,
    COALESCE(ps.Pending_Payments, 0) AS Pending_Payments
FROM Orders AS o
INNER JOIN Customers AS c ON o.Customer_ID = c.Customer_ID
LEFT OUTER JOIN Order_Items AS oi ON o.Order_ID = oi.Order_ID
LEFT OUTER JOIN Payment_Summary AS ps ON o.Order_ID = ps.Order_ID
WHERE (@StatusFilter = 'All' OR o.Order_Status = @StatusFilter)
  AND (@CustomerID IS NULL OR o.Customer_ID = @CustomerID)
  AND (
      @Search = ''
      OR CAST(o.Order_ID AS VARCHAR(20)) LIKE @Like
      OR c.Full_Name LIKE @Like
      OR COALESCE(c.City, '') LIKE @Like
  )
GROUP BY
    o.Order_ID, o.Customer_ID, c.Full_Name, c.City,
    o.Order_Date, o.Order_Status, o.Total_Amount,
    ps.Paid_Completed, ps.Payment_Count, ps.Failed_Payments, ps.Pending_Payments
ORDER BY o.Order_Date DESC, o.Order_ID DESC;

-- name: fetch_ra_customers_join_orders
-- Sec 2.2 | Embedded Dashboard: Customer-Order Projection (Required Task)
-- RA: pi_(Full_Name, Order_ID, Total_Amount)(Customers |><| Orders)
SELECT c.Full_Name, o.Order_ID, o.Total_Amount
FROM Customers AS c, Orders AS o
WHERE c.Customer_ID = o.Customer_ID
ORDER BY o.Order_ID ASC;

-- name: fetch_order_header
-- Sec 2.3 | Order Details Header
SELECT
    o.Order_ID,
    o.Customer_ID,
    o.Order_Date,
    o.Order_Status,
    o.Total_Amount,
    c.Full_Name AS Customer_Name,
    c.Email AS Customer_Email,
    c.City AS Customer_City
FROM Orders AS o, Customers AS c
WHERE o.Customer_ID = c.Customer_ID
  AND o.Order_ID = ?;

-- name: fetch_order_items
-- Sec 2.3 | Order Details Sub-Page: Line Items & Fulfillment Routing
-- RA: pi_(Item_ID, Product_ID, Product_Name, Warehouse_ID, Warehouse_Name, City, Quantity, Unit_Price_At_Purchase, Unit_Price)((sigma_(Order_ID = :order_id)(Order_Items) |><| Products) |><| Warehouses)
SELECT
    oi.Item_ID,
    oi.Order_ID,
    p.Product_ID,
    p.Product_Name,
    COALESCE(p.Category, 'Uncategorized') AS Category,
    w.Warehouse_ID,
    w.Warehouse_Name,
    w.City AS Warehouse_City,
    oi.Quantity,
    oi.Unit_Price_At_Purchase,
    p.Unit_Price AS Current_Catalog_Price,
    (oi.Quantity * oi.Unit_Price_At_Purchase) AS Line_Total
FROM Order_Items AS oi, Products AS p, Warehouses AS w
WHERE oi.Product_ID = p.Product_ID
  AND p.Warehouse_ID = w.Warehouse_ID
  AND oi.Order_ID = ?
ORDER BY oi.Item_ID;

-- name: fetch_order_payments
-- Sec 2.4 | Linked Payments (READ)
-- RA: pi_(Payment_ID, Payment_Date, Payment_Method, Payment_Status, Total_Amount, Transaction_Reference)(sigma_(Order_ID = :order_id)(Payments))
SELECT
    Payment_ID,
    Order_ID,
    Payment_Date,
    Payment_Method,
    Payment_Status,
    Total_Amount,
    COALESCE(Transaction_Reference, '') AS Transaction_Reference
FROM Payments
WHERE Order_ID = ?
ORDER BY Payment_ID DESC;

-- name: update_order_status
-- Sec 2.4 | Update Order Status
UPDATE Orders
SET Order_Status = ?
WHERE Order_ID = ?;

-- ============================================================================
-- 3. New Order Builder
-- ============================================================================

-- name: search_customers_picker
-- Sec 3.1 | Live Customer Search Picker
-- RA: pi_(Customer_ID, Full_Name, Email, City)(sigma_(Full_Name LIKE :p v Email LIKE :p v City LIKE :p)(Customers))
-- Note: Ch. 3 uses `'%' || :q || '%'`; T-SQL uses `+` for string concatenation.
DECLARE @Query VARCHAR(200) = ?;
DECLARE @Pattern VARCHAR(202) = '%' + @Query + '%';

SELECT Customer_ID, Full_Name, Email, City
FROM Customers
WHERE Full_Name LIKE @Pattern
   OR Email LIKE @Pattern
   OR COALESCE(City, '') LIKE @Pattern
ORDER BY Full_Name ASC;

-- name: get_product_unit_price
-- Sec 3.2 | Authoritative Unit Price Lookup for Order Total Calculation
SELECT Unit_Price
FROM Products
WHERE Product_ID = ?;

-- name: insert_order
-- Sec 3.2 | 1. Insert Order Header
INSERT INTO Orders (Customer_ID, Order_Date, Order_Status, Total_Amount)
OUTPUT INSERTED.Order_ID
VALUES (?, ?, ?, ?);

-- name: insert_order_item_from_product
-- Sec 3.2 | 2. Insert Cart Item Locking Current Catalog Price (INSERT INTO ... SELECT)
INSERT INTO Order_Items (Order_ID, Product_ID, Quantity, Unit_Price_At_Purchase)
SELECT ?, Product_ID, ?, Unit_Price
FROM Products
WHERE Product_ID = ?;

-- ============================================================================
-- 4. Warehouses Management
-- ============================================================================

-- name: fetch_warehouses
-- Sec 4.1 | Warehouses Directory with SKU Density & Revenue
-- RA: gamma_(Warehouse_ID, Warehouse_Name, City, Total_Square_Feet; COUNT(DISTINCT Product_ID), SUM(Quantity * Unit_Price_At_Purchase))(Warehouses =|><| Products =|><| Order_Items)
DECLARE @Search VARCHAR(200) = ?;
DECLARE @Like   VARCHAR(202) = '%' + @Search + '%';

SELECT
    w.Warehouse_ID,
    w.Warehouse_Name,
    w.City,
    w.Total_Square_Feet,
    COUNT(DISTINCT p.Product_ID) AS SKU_Count,
    CASE
        WHEN COUNT(DISTINCT p.Product_ID) > 0
        THEN CAST(w.Total_Square_Feet AS NUMERIC(12, 2)) / COUNT(DISTINCT p.Product_ID)
        ELSE NULL
    END AS SqFt_Per_SKU,
    COALESCE(SUM(oi.Quantity * oi.Unit_Price_At_Purchase), 0) AS Total_Revenue,
    COALESCE(SUM(oi.Quantity), 0) AS Units_Sold
FROM Warehouses AS w
LEFT OUTER JOIN Products AS p ON w.Warehouse_ID = p.Warehouse_ID
LEFT OUTER JOIN Order_Items AS oi ON p.Product_ID = oi.Product_ID
WHERE (@Search = '' OR w.Warehouse_Name LIKE @Like OR w.City LIKE @Like)
GROUP BY w.Warehouse_ID, w.Warehouse_Name, w.City, w.Total_Square_Feet
ORDER BY w.Warehouse_ID;

-- name: fetch_unordered_products_in_warehouse
-- Sec 4.2 | Embedded Dashboard: Unordered Products in 'Cairo Warehouse' (Required Task)
-- RA: pi_(Product_ID, Product_Name, Category, Unit_Price)((CairoProds - OrderedProds) |><| Products)
SELECT
    p.Product_ID,
    p.Product_Name,
    COALESCE(p.Category, 'Uncategorized') AS Category,
    p.Unit_Price,
    w.Warehouse_Name,
    w.Warehouse_ID
FROM Products AS p, Warehouses AS w
WHERE p.Warehouse_ID = w.Warehouse_ID
  AND w.Warehouse_Name = ?
  AND p.Product_ID NOT IN (
      SELECT Product_ID
      FROM Order_Items
  )
ORDER BY p.Product_Name;

-- name: create_warehouse
-- Sec 4.3 | Create Warehouse
INSERT INTO Warehouses (Warehouse_Name, City, Total_Square_Feet)
OUTPUT INSERTED.Warehouse_ID
VALUES (?, ?, ?);

-- name: update_warehouse
-- Sec 4.3 | Update Warehouse
UPDATE Warehouses
SET Warehouse_Name = ?, City = ?, Total_Square_Feet = ?
WHERE Warehouse_ID = ?;

-- name: count_warehouse_products
-- Sec 4.3 | FK Delete Guard (must return 0 before DELETE)
-- RA: gamma_(COUNT(Product_ID) -> Assigned_SKUs)(sigma_(Warehouse_ID = :warehouse_id)(Products))
SELECT COUNT(*) AS Assigned_SKUs
FROM Products
WHERE Warehouse_ID = ?;

-- name: delete_warehouse
-- Sec 4.3 | Delete Warehouse
DELETE FROM Warehouses
WHERE Warehouse_ID = ?;

-- ============================================================================
-- 5. Products Catalog
-- ============================================================================

-- name: fetch_products
-- Sec 5.1 | Products Directory with Linked Warehouse & Units Sold
-- RA: gamma_(Product_ID, Product_Name, Category, Unit_Price, Warehouse_ID, Warehouse_Name, City; SUM(Quantity))((Products |><| Warehouses) =|><| Order_Items)
DECLARE @Search            VARCHAR(200)   = ?;
DECLARE @Like              VARCHAR(202)   = '%' + @Search + '%';
DECLARE @Category          VARCHAR(100)   = ?;
DECLARE @WarehouseID       INT            = ?;
DECLARE @MinPriceExclusive DECIMAL(10, 2) = ?;

SELECT
    p.Product_ID,
    p.Product_Name,
    COALESCE(p.Category, 'Uncategorized') AS Category,
    p.Unit_Price,
    w.Warehouse_ID,
    w.Warehouse_Name,
    w.City AS Warehouse_City,
    COALESCE(SUM(oi.Quantity), 0) AS Units_Sold,
    COALESCE(SUM(oi.Quantity * oi.Unit_Price_At_Purchase), 0) AS Revenue
FROM Products AS p
INNER JOIN Warehouses AS w ON p.Warehouse_ID = w.Warehouse_ID
LEFT OUTER JOIN Order_Items AS oi ON p.Product_ID = oi.Product_ID
WHERE (
      @Search = ''
      OR p.Product_Name LIKE @Like
      OR COALESCE(p.Category, '') LIKE @Like
      OR w.Warehouse_Name LIKE @Like
  )
  AND (@Category = 'All' OR COALESCE(p.Category, 'Uncategorized') = @Category)
  AND (@WarehouseID IS NULL OR p.Warehouse_ID = @WarehouseID)
  AND (@MinPriceExclusive IS NULL OR p.Unit_Price > @MinPriceExclusive)
GROUP BY
    p.Product_ID, p.Product_Name, p.Category, p.Unit_Price,
    w.Warehouse_ID, w.Warehouse_Name, w.City
ORDER BY p.Product_ID;

-- name: fetch_product_categories
-- Sec 5.1 | Distinct Product Categories for Filter Dropdown
SELECT DISTINCT COALESCE(Category, 'Uncategorized')
FROM Products
ORDER BY 1;

-- name: fetch_ra_products_over_price
-- Sec 5.2 | Embedded Dashboard: High-Price Product Selection (Required Task)
-- RA: sigma_(Unit_Price > 100)(Products)
SELECT
    p.Product_ID,
    p.Product_Name,
    COALESCE(p.Category, 'Uncategorized') AS Category,
    p.Unit_Price,
    p.Warehouse_ID,
    w.Warehouse_Name
FROM Products AS p, Warehouses AS w
WHERE p.Warehouse_ID = w.Warehouse_ID
  AND p.Unit_Price > ?
ORDER BY p.Unit_Price DESC;

-- name: create_product
-- Sec 5.3 | Create Product
INSERT INTO Products (Product_Name, Category, Unit_Price, Warehouse_ID)
OUTPUT INSERTED.Product_ID
VALUES (?, ?, ?, ?);

-- name: reassign_product_warehouse
-- Sec 5.3 | Reassign Warehouse
UPDATE Products
SET Warehouse_ID = ?
WHERE Product_ID = ?;

-- name: update_product
-- Sec 5.3 | Edit Product Details (preserves historical Order_Items.Unit_Price_At_Purchase)
UPDATE Products
SET Product_Name = ?, Category = ?, Unit_Price = ?, Warehouse_ID = ?
WHERE Product_ID = ?;

-- name: count_product_order_items
-- Sec 5.3 | FK Delete Guard (must return 0 before DELETE)
-- RA: gamma_(COUNT(Item_ID) -> Historical_Refs)(sigma_(Product_ID = :product_id)(Order_Items))
SELECT COUNT(*) AS Historical_Refs
FROM Order_Items
WHERE Product_ID = ?;

-- name: delete_product
-- Sec 5.3 | Delete Product
DELETE FROM Products
WHERE Product_ID = ?;

-- ============================================================================
-- 6. Customers Directory
-- ============================================================================

-- name: fetch_customers
-- Sec 6.1 | Customers Directory with Order Count & Lifetime Spend
-- RA: tau_(Customer_ID ASC)(gamma_(...; COUNT(Order_ID), SUM[Order_Status <> 'Cancelled'](Total_Amount))(Customers =|><| Orders))
DECLARE @Search VARCHAR(200) = ?;
DECLARE @Like   VARCHAR(202) = '%' + @Search + '%';
DECLARE @City   VARCHAR(100) = ?;

SELECT
    c.Customer_ID,
    c.Full_Name,
    c.Email,
    COALESCE(c.City, '') AS City,
    c.Registration_Date,
    COUNT(o.Order_ID) AS Order_Count,
    COALESCE(
        SUM(CASE WHEN o.Order_Status <> 'Cancelled' THEN o.Total_Amount ELSE 0 END),
        0
    ) AS Lifetime_Spend
FROM Customers AS c
LEFT OUTER JOIN Orders AS o ON c.Customer_ID = o.Customer_ID
WHERE (
      @Search = ''
      OR c.Full_Name LIKE @Like
      OR c.Email LIKE @Like
      OR COALESCE(c.City, '') LIKE @Like
      OR CAST(c.Customer_ID AS VARCHAR(20)) LIKE @Like
  )
  AND (@City = 'All' OR COALESCE(c.City, '') = @City)
GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City, c.Registration_Date
ORDER BY c.Customer_ID ASC;

-- name: fetch_customer_cities
-- Sec 6.1 | Distinct Customer Cities for Filter Dropdown
SELECT DISTINCT City
FROM Customers
WHERE City IS NOT NULL AND City <> ''
ORDER BY City;

-- name: fetch_top_customers_completed
-- Sec 6.2 | Embedded Dashboard: Top N Customers by Completed Expenditure (Required Task)
-- RA: Top5(tau_(Total_Expenditure DESC)(gamma_(Customer_ID, Full_Name, City; COUNT(DISTINCT Order_ID), SUM(Pay_Amount))((Customers |><| Orders) |><| P)))
SELECT TOP (?)
    c.Customer_ID,
    c.Full_Name,
    c.Email,
    COALESCE(c.City, '') AS City,
    COUNT(DISTINCT o.Order_ID) AS Completed_Orders,
    SUM(p.Total_Amount) AS Total_Expenditure
FROM Customers AS c, Orders AS o, Payments AS p
WHERE c.Customer_ID = o.Customer_ID
  AND o.Order_ID = p.Order_ID
  AND p.Payment_Status = 'Completed'
GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City
ORDER BY Total_Expenditure DESC;

-- name: fetch_customer_order_history
-- Sec 6.3 | Customer Order History Modal
-- RA: tau_(Order_Date DESC, Order_ID DESC)(pi_(Order_ID, Order_Date, Order_Status, Total_Amount)(sigma_(Customer_ID = :customer_id)(Orders)))
SELECT Order_ID, Order_Date, Order_Status, Total_Amount
FROM Orders
WHERE Customer_ID = ?
ORDER BY Order_Date DESC, Order_ID DESC;

-- name: check_unique_customer_email
-- Sec 6.3 | Unique Email Check (:customer_id is NULL on create)
DECLARE @Email      VARCHAR(150) = ?;
DECLARE @CustomerID INT          = ?;

SELECT COUNT(*) AS Email_Count
FROM Customers
WHERE LOWER(Email) = LOWER(@Email)
  AND (@CustomerID IS NULL OR Customer_ID <> @CustomerID);

-- name: create_customer
-- Sec 6.3 | Create Customer
INSERT INTO Customers (Full_Name, Email, City, Registration_Date)
OUTPUT INSERTED.Customer_ID
VALUES (?, ?, ?, ?);

-- name: update_customer
-- Sec 6.3 | Edit Customer
UPDATE Customers
SET Full_Name = ?, Email = ?, City = ?, Registration_Date = ?
WHERE Customer_ID = ?;

-- name: count_customer_orders
-- Sec 6.3 | FK Delete Guard for Customer
SELECT COUNT(*) AS Linked_Orders
FROM Orders
WHERE Customer_ID = ?;

-- name: delete_customer
-- Sec 6.3 | Delete Customer
DELETE FROM Customers
WHERE Customer_ID = ?;

-- ============================================================================
-- 7. Payments & Reconciliation
-- ============================================================================

-- name: fetch_payments
-- Sec 7.1 | Payments Ledger
-- RA: tau_(Payment_ID DESC)(pi_(Payment_ID, Order_ID, Full_Name, Payment_Date, Payment_Method, Payment_Status, Pay_Amount, Transaction_Reference)((P |><| Orders) |><| Customers))
DECLARE @StatusFilter VARCHAR(30)  = ?;
DECLARE @Search       VARCHAR(200) = ?;
DECLARE @Like         VARCHAR(202) = '%' + @Search + '%';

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
    COALESCE(p.Transaction_Reference, '') AS Transaction_Reference
FROM Payments AS p, Orders AS o, Customers AS c
WHERE p.Order_ID = o.Order_ID
  AND o.Customer_ID = c.Customer_ID
  AND (@StatusFilter = 'All' OR p.Payment_Status = @StatusFilter)
  AND (
      @Search = ''
      OR CAST(p.Payment_ID AS VARCHAR(20)) LIKE @Like
      OR CAST(p.Order_ID AS VARCHAR(20)) LIKE @Like
      OR c.Full_Name LIKE @Like
      OR COALESCE(p.Transaction_Reference, '') LIKE @Like
      OR p.Payment_Method LIKE @Like
  )
ORDER BY p.Payment_ID DESC;

-- name: fetch_order_paid_totals
-- Sec 7.1 | Aggregate Completed Payments per Order for Reconciliation
SELECT
    Order_ID,
    COALESCE(SUM(CASE WHEN Payment_Status = 'Completed' THEN Total_Amount ELSE 0 END), 0) AS Paid_Total
FROM Payments
GROUP BY Order_ID;

-- name: fetch_payment_method_breakdown
-- Sec 7.1 | Completed Volume by Payment Method
-- RA: tau_(Method_Volume DESC)(gamma_(Payment_Method; SUM(Total_Amount) -> Method_Volume)(sigma_(Payment_Status = 'Completed')(Payments)))
SELECT
    Payment_Method,
    COUNT(*) AS Txn_Count,
    COALESCE(SUM(Total_Amount), 0) AS Total_Volume
FROM Payments
WHERE Payment_Status = 'Completed'
GROUP BY Payment_Method
ORDER BY Total_Volume DESC;

-- name: insert_payment
-- Sec 7.2 | Record New Payment (also used by Sec 3.2 optional initial payment)
INSERT INTO Payments (Order_ID, Payment_Date, Payment_Method, Payment_Status, Total_Amount, Transaction_Reference)
OUTPUT INSERTED.Payment_ID
VALUES (?, ?, ?, ?, ?, ?);

-- name: update_payment_status
-- Sec 7.2 | Inline Payment Status Resolution (e.g., Pending/Failed -> Completed)
UPDATE Payments
SET Payment_Status = ?, Payment_Date = COALESCE(Payment_Date, GETDATE())
WHERE Payment_ID = ?;
