-- ============================================================================
-- OMS Control - SQL Server Queries (T-SQL)
-- ============================================================================
-- Loaded at runtime by db/repository.py using `-- name: <query_name>` markers.
-- All runtime queries use parameterized `?` placeholders for pyodbc safety.
-- ============================================================================

-- ============================================================================
-- Display / Analytics SQL Templates (Rendered in UI Info Panels)
-- ============================================================================

-- name: sql_ra_products_over_price
SELECT Product_ID, Product_Name, Category, Unit_Price, Warehouse_ID
FROM Products
WHERE Unit_Price > {threshold}
ORDER BY Unit_Price DESC;

-- name: sql_ra_customers_join_orders
SELECT c.Full_Name, o.Order_ID, o.Total_Amount
FROM Customers c
INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID
ORDER BY o.Order_ID DESC;

-- name: sql_top_customers_completed
SELECT TOP ({top_n})
    c.Customer_ID,
    c.Full_Name,
    c.Email,
    c.City,
    COUNT(DISTINCT o.Order_ID) AS Completed_Orders,
    SUM(p.Total_Amount) AS Total_Expenditure
FROM Customers c
INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID
INNER JOIN Payments p ON o.Order_ID = p.Order_ID
WHERE p.Payment_Status = 'Completed'
GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City
ORDER BY Total_Expenditure DESC;

-- name: sql_unordered_warehouse_products
SELECT p.Product_ID, p.Product_Name, p.Category, p.Unit_Price, w.Warehouse_Name
FROM Products p
INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID
WHERE w.Warehouse_Name = '{warehouse_name}'
  AND oi.Product_ID IS NULL
ORDER BY p.Product_Name;

-- ============================================================================
-- Operations Dashboard Queries
-- ============================================================================

-- name: dashboard_kpis
SELECT
    (SELECT COUNT(*) FROM Orders) AS Total_Orders,
    (SELECT COUNT(*) FROM Orders WHERE Order_Status IN ('Pending', 'Processing')) AS Open_Orders,
    (SELECT ISNULL(SUM(Total_Amount), 0) FROM Orders WHERE Order_Status <> 'Cancelled') AS Active_Order_Volume,
    (SELECT ISNULL(SUM(Total_Amount), 0) FROM Payments WHERE Payment_Status = 'Completed') AS Completed_Revenue,
    (SELECT COUNT(*) FROM Warehouses) AS Warehouse_Count,
    (SELECT COUNT(*) FROM Products) AS Product_Count,
    (SELECT COUNT(*) FROM Customers) AS Customer_Count;

-- name: dashboard_warehouse_perf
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
ORDER BY Total_Revenue DESC, w.Warehouse_Name;

-- name: dashboard_fulfillment
SELECT
    SUM(CASE WHEN LOWER(ISNULL(c.City, '')) = LOWER(ISNULL(w.City, '')) AND c.City IS NOT NULL THEN 1 ELSE 0 END) AS Same_City_Lines,
    SUM(CASE WHEN LOWER(ISNULL(c.City, '')) <> LOWER(ISNULL(w.City, '')) OR c.City IS NULL THEN 1 ELSE 0 END) AS Inter_City_Lines,
    COUNT(*) AS Total_Lines
FROM Order_Items oi
INNER JOIN Orders o ON oi.Order_ID = o.Order_ID
INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
INNER JOIN Products p ON oi.Product_ID = p.Product_ID
INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID;

-- ============================================================================
-- Orders & Order Details Queries
-- ============================================================================

-- name: fetch_orders
DECLARE @StatusFilter VARCHAR(20)  = ?;
DECLARE @CustomerID   INT          = ?;
DECLARE @Search       VARCHAR(200) = ?;
DECLARE @Like         VARCHAR(202) = '%' + @Search + '%';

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
WHERE (@StatusFilter = 'All' OR o.Order_Status = @StatusFilter)
  AND (@CustomerID IS NULL OR o.Customer_ID = @CustomerID)
  AND (
      @Search = ''
      OR CAST(o.Order_ID AS VARCHAR(20)) LIKE @Like
      OR c.Full_Name LIKE @Like
      OR ISNULL(c.City, '') LIKE @Like
  )
ORDER BY o.Order_Date DESC, o.Order_ID DESC;

-- name: fetch_order_header
SELECT
    o.Order_ID,
    o.Customer_ID,
    o.Order_Date,
    o.Order_Status,
    o.Total_Amount,
    c.Full_Name AS Customer_Name,
    c.Email AS Customer_Email,
    c.City AS Customer_City
FROM Orders o
INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
WHERE o.Order_ID = ?;

-- name: fetch_order_items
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
ORDER BY oi.Item_ID;

-- name: fetch_order_payments
SELECT
    Payment_ID,
    Order_ID,
    Payment_Date,
    Payment_Method,
    Payment_Status,
    Total_Amount,
    ISNULL(Transaction_Reference, '') AS Transaction_Reference
FROM Payments
WHERE Order_ID = ?
ORDER BY Payment_ID DESC;

-- name: update_order_status
UPDATE Orders
SET Order_Status = ?
WHERE Order_ID = ?;

-- name: fetch_ra_customers_join_orders
SELECT c.Full_Name, o.Order_ID, o.Total_Amount
FROM Customers c
INNER JOIN Orders o ON c.Customer_ID = o.Customer_ID
ORDER BY o.Order_ID DESC;

-- name: get_product_unit_price
SELECT Unit_Price
FROM Products
WHERE Product_ID = ?;

-- name: insert_order
INSERT INTO Orders (Customer_ID, Order_Date, Order_Status, Total_Amount)
OUTPUT INSERTED.Order_ID
VALUES (?, ?, ?, ?);

-- name: insert_order_item
INSERT INTO Order_Items (Order_ID, Product_ID, Quantity, Unit_Price_At_Purchase)
VALUES (?, ?, ?, ?);

-- ============================================================================
-- Warehouses Queries & Unordered Stock Analytics
-- ============================================================================

-- name: fetch_warehouses
DECLARE @Search VARCHAR(200) = ?;
DECLARE @Like   VARCHAR(202) = '%' + @Search + '%';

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
WHERE (@Search = '' OR w.Warehouse_Name LIKE @Like OR w.City LIKE @Like)
GROUP BY w.Warehouse_ID, w.Warehouse_Name, w.City, w.Total_Square_Feet
ORDER BY w.Warehouse_ID;

-- name: create_warehouse
INSERT INTO Warehouses (Warehouse_Name, City, Total_Square_Feet)
OUTPUT INSERTED.Warehouse_ID
VALUES (?, ?, ?);

-- name: update_warehouse
UPDATE Warehouses
SET Warehouse_Name = ?, City = ?, Total_Square_Feet = ?
WHERE Warehouse_ID = ?;

-- name: count_warehouse_products
SELECT COUNT(*)
FROM Products
WHERE Warehouse_ID = ?;

-- name: delete_warehouse
DELETE FROM Warehouses
WHERE Warehouse_ID = ?;

-- name: fetch_unordered_products_in_warehouse
SELECT
    p.Product_ID,
    p.Product_Name,
    ISNULL(p.Category, 'Uncategorized') AS Category,
    p.Unit_Price,
    w.Warehouse_Name,
    w.Warehouse_ID
FROM Products p
INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
LEFT JOIN Order_Items oi ON p.Product_ID = oi.Product_ID
WHERE w.Warehouse_Name = ?
  AND oi.Product_ID IS NULL
ORDER BY p.Product_Name;

-- ============================================================================
-- Products Queries & Relational Algebra Selection
-- ============================================================================

-- name: fetch_products
DECLARE @Search            VARCHAR(200)   = ?;
DECLARE @Like              VARCHAR(202)   = '%' + @Search + '%';
DECLARE @Category          VARCHAR(100)   = ?;
DECLARE @WarehouseID       INT            = ?;
DECLARE @MinPriceExclusive DECIMAL(10, 2) = ?;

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
WHERE (
      @Search = ''
      OR p.Product_Name LIKE @Like
      OR ISNULL(p.Category, '') LIKE @Like
      OR w.Warehouse_Name LIKE @Like
  )
  AND (@Category = 'All' OR ISNULL(p.Category, 'Uncategorized') = @Category)
  AND (@WarehouseID IS NULL OR p.Warehouse_ID = @WarehouseID)
  AND (@MinPriceExclusive IS NULL OR p.Unit_Price > @MinPriceExclusive)
GROUP BY p.Product_ID, p.Product_Name, p.Category, p.Unit_Price, p.Warehouse_ID, w.Warehouse_Name, w.City
ORDER BY p.Product_ID;

-- name: fetch_product_categories
SELECT DISTINCT ISNULL(Category, 'Uncategorized')
FROM Products
ORDER BY 1;

-- name: fetch_ra_products_over_price
SELECT
    p.Product_ID,
    p.Product_Name,
    ISNULL(p.Category, 'Uncategorized') AS Category,
    p.Unit_Price,
    p.Warehouse_ID,
    w.Warehouse_Name
FROM Products p
INNER JOIN Warehouses w ON p.Warehouse_ID = w.Warehouse_ID
WHERE p.Unit_Price > ?
ORDER BY p.Unit_Price DESC;

-- name: create_product
INSERT INTO Products (Product_Name, Category, Unit_Price, Warehouse_ID)
OUTPUT INSERTED.Product_ID
VALUES (?, ?, ?, ?);

-- name: update_product
UPDATE Products
SET Product_Name = ?, Category = ?, Unit_Price = ?, Warehouse_ID = ?
WHERE Product_ID = ?;

-- name: reassign_product_warehouse
UPDATE Products
SET Warehouse_ID = ?
WHERE Product_ID = ?;

-- name: count_product_order_items
SELECT COUNT(*)
FROM Order_Items
WHERE Product_ID = ?;

-- name: delete_product
DELETE FROM Products
WHERE Product_ID = ?;

-- ============================================================================
-- Customers Queries & Top Customers Leaderboard
-- ============================================================================

-- name: fetch_customers
DECLARE @Search VARCHAR(200) = ?;
DECLARE @Like   VARCHAR(202) = '%' + @Search + '%';
DECLARE @City   VARCHAR(100) = ?;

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
WHERE (
      @Search = ''
      OR c.Full_Name LIKE @Like
      OR c.Email LIKE @Like
      OR ISNULL(c.City, '') LIKE @Like
      OR CAST(c.Customer_ID AS VARCHAR(20)) LIKE @Like
  )
  AND (@City = 'All' OR ISNULL(c.City, '') = @City)
GROUP BY c.Customer_ID, c.Full_Name, c.Email, c.City, c.Registration_Date
ORDER BY c.Customer_ID;

-- name: fetch_customer_cities
SELECT DISTINCT City
FROM Customers
WHERE City IS NOT NULL AND City <> ''
ORDER BY City;

-- name: fetch_top_customers_completed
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
ORDER BY Total_Expenditure DESC;

-- name: create_customer
INSERT INTO Customers (Full_Name, Email, City, Registration_Date)
OUTPUT INSERTED.Customer_ID
VALUES (?, ?, ?, ?);

-- name: update_customer
UPDATE Customers
SET Full_Name = ?, Email = ?, City = ?, Registration_Date = ?
WHERE Customer_ID = ?;

-- name: count_customer_orders
SELECT COUNT(*)
FROM Orders
WHERE Customer_ID = ?;

-- name: delete_customer
DELETE FROM Customers
WHERE Customer_ID = ?;

-- ============================================================================
-- Payments & Reconciliation Queries
-- ============================================================================

-- name: fetch_payments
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
    ISNULL(p.Transaction_Reference, '') AS Transaction_Reference
FROM Payments p
INNER JOIN Orders o ON p.Order_ID = o.Order_ID
INNER JOIN Customers c ON o.Customer_ID = c.Customer_ID
WHERE (@StatusFilter = 'All' OR p.Payment_Status = @StatusFilter)
  AND (
      @Search = ''
      OR CAST(p.Payment_ID AS VARCHAR(20)) LIKE @Like
      OR CAST(p.Order_ID AS VARCHAR(20)) LIKE @Like
      OR c.Full_Name LIKE @Like
      OR ISNULL(p.Transaction_Reference, '') LIKE @Like
      OR p.Payment_Method LIKE @Like
  )
ORDER BY p.Payment_ID DESC;

-- name: fetch_order_paid_totals
SELECT
    Order_ID,
    ISNULL(SUM(CASE WHEN Payment_Status = 'Completed' THEN Total_Amount ELSE 0 END), 0) AS Paid_Total
FROM Payments
GROUP BY Order_ID;

-- name: fetch_payment_method_breakdown
SELECT
    Payment_Method,
    COUNT(*) AS Txn_Count,
    ISNULL(SUM(Total_Amount), 0) AS Total_Volume
FROM Payments
WHERE Payment_Status = 'Completed'
GROUP BY Payment_Method
ORDER BY Total_Volume DESC;

-- name: insert_payment
INSERT INTO Payments (Order_ID, Payment_Date, Payment_Method, Payment_Status, Total_Amount, Transaction_Reference)
OUTPUT INSERTED.Payment_ID
VALUES (?, ?, ?, ?, ?, ?);

-- name: update_payment_status
UPDATE Payments
SET Payment_Status = ?, Payment_Date = ISNULL(Payment_Date, GETDATE())
WHERE Payment_ID = ?;
