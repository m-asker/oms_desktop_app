-- ============================================================================
-- OMS Control - Microsoft SQL Server (T-SQL) Database Schema & Seed Script
-- ============================================================================
-- Run this script in SQL Server Management Studio (SSMS) or via sql/setup_db.py
-- ============================================================================

IF DB_ID(N'OMS_DB') IS NULL
BEGIN
    CREATE DATABASE OMS_DB;
END
GO

USE OMS_DB;
GO

-- Drop existing tables in reverse dependency order for clean re-initialization
IF OBJECT_ID(N'dbo.Payments', N'U') IS NOT NULL DROP TABLE dbo.Payments;
IF OBJECT_ID(N'dbo.Order_Items', N'U') IS NOT NULL DROP TABLE dbo.Order_Items;
IF OBJECT_ID(N'dbo.Orders', N'U') IS NOT NULL DROP TABLE dbo.Orders;
IF OBJECT_ID(N'dbo.Products', N'U') IS NOT NULL DROP TABLE dbo.Products;
IF OBJECT_ID(N'dbo.Warehouses', N'U') IS NOT NULL DROP TABLE dbo.Warehouses;
IF OBJECT_ID(N'dbo.Customers', N'U') IS NOT NULL DROP TABLE dbo.Customers;
GO

-- 1. Customers
CREATE TABLE dbo.Customers (
    Customer_ID       INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    Full_Name         VARCHAR(150)      NOT NULL,
    Email             VARCHAR(150)      NOT NULL UNIQUE,
    City              VARCHAR(100)      NULL,
    Registration_Date DATE              NOT NULL
);
GO

-- 2. Warehouses
CREATE TABLE dbo.Warehouses (
    Warehouse_ID      INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    Warehouse_Name    VARCHAR(100)      NOT NULL,
    City              VARCHAR(100)      NOT NULL,
    Total_Square_Feet INT               NULL CHECK (Total_Square_Feet IS NULL OR Total_Square_Feet > 0)
);
GO

-- 3. Products
CREATE TABLE dbo.Products (
    Product_ID   INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    Product_Name VARCHAR(150)      NOT NULL,
    Category     VARCHAR(100)      NULL,
    Unit_Price   DECIMAL(10, 2)    NOT NULL CHECK (Unit_Price >= 0),
    Warehouse_ID INT               NOT NULL,
    CONSTRAINT FK_Products_Warehouses
        FOREIGN KEY (Warehouse_ID) REFERENCES dbo.Warehouses(Warehouse_ID)
);
GO

-- 4. Orders
CREATE TABLE dbo.Orders (
    Order_ID     INT IDENTITY(1001,1) NOT NULL PRIMARY KEY,
    Customer_ID  INT                  NOT NULL,
    Order_Date   DATE                 NOT NULL,
    Order_Status VARCHAR(20)          NOT NULL
        CHECK (Order_Status IN ('Pending', 'Processing', 'Shipped', 'Delivered', 'Cancelled')),
    Total_Amount DECIMAL(12, 2)       NOT NULL CHECK (Total_Amount >= 0),
    CONSTRAINT FK_Orders_Customers
        FOREIGN KEY (Customer_ID) REFERENCES dbo.Customers(Customer_ID)
);
GO

-- 5. Order_Items
CREATE TABLE dbo.Order_Items (
    Item_ID                INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    Order_ID               INT               NOT NULL,
    Product_ID             INT               NOT NULL,
    Quantity               INT               NOT NULL CHECK (Quantity > 0),
    Unit_Price_At_Purchase DECIMAL(10, 2)    NOT NULL CHECK (Unit_Price_At_Purchase >= 0),
    CONSTRAINT FK_OrderItems_Orders
        FOREIGN KEY (Order_ID) REFERENCES dbo.Orders(Order_ID),
    CONSTRAINT FK_OrderItems_Products
        FOREIGN KEY (Product_ID) REFERENCES dbo.Products(Product_ID)
);
GO

-- 6. Payments
CREATE TABLE dbo.Payments (
    Payment_ID            INT IDENTITY(5001,1) NOT NULL PRIMARY KEY,
    Order_ID              INT                  NOT NULL,
    Payment_Date          DATETIME             NULL,
    Payment_Method        VARCHAR(50)          NOT NULL,
    Payment_Status        VARCHAR(30)          NOT NULL
        CHECK (Payment_Status IN ('Completed', 'Pending', 'Failed', 'Refunded')),
    Total_Amount          DECIMAL(12, 2)       NOT NULL CHECK (Total_Amount >= 0),
    Transaction_Reference VARCHAR(100)         NULL,
    CONSTRAINT FK_Payments_Orders
        FOREIGN KEY (Order_ID) REFERENCES dbo.Orders(Order_ID)
);
GO

-- Helpful indexes for joins and analytics
CREATE INDEX IX_Products_Warehouse_ID ON dbo.Products(Warehouse_ID);
CREATE INDEX IX_Orders_Customer_ID    ON dbo.Orders(Customer_ID);
CREATE INDEX IX_Orders_Status         ON dbo.Orders(Order_Status);
CREATE INDEX IX_OrderItems_Order_ID   ON dbo.Order_Items(Order_ID);
CREATE INDEX IX_OrderItems_Product_ID ON dbo.Order_Items(Product_ID);
CREATE INDEX IX_Payments_Order_ID     ON dbo.Payments(Order_ID);
CREATE INDEX IX_Payments_Status       ON dbo.Payments(Payment_Status);
GO

-- ============================================================================
-- Seed Data (includes 'Cairo Warehouse' with both ordered and unordered SKUs,
-- multiple cities, historical price differences, and reconciliation test cases)
-- ============================================================================

INSERT INTO dbo.Customers (Full_Name, Email, City, Registration_Date) VALUES
('Nadia Hassan',       'nadia.hassan@example.com',    'Cairo',      '2025-02-14'),
('Omar El-Sayed',      'omar.elsayed@example.com',    'Alexandria', '2025-03-08'),
('Sara Mansour',       'sara.mansour@example.com',    'Giza',       '2025-04-21'),
('Karim Abdelrahman',  'karim.abdel@example.com',     'Cairo',      '2025-05-11'),
('Youssef Ibrahim',    'youssef.ibrahim@example.com', 'Mansoura',   '2025-06-03'),
('Salma Tarek',        'salma.tarek@example.com',     'Alexandria', '2025-07-19'),
('Hossam Fathy',       'hossam.fathy@example.com',    'Cairo',      '2025-09-02'),
('Mariam Adel',        'mariam.adel@example.com',     'Giza',       '2025-10-15');
GO

INSERT INTO dbo.Warehouses (Warehouse_Name, City, Total_Square_Feet) VALUES
('Cairo Warehouse',       'Cairo',      48000),
('Alexandria Port Hub',   'Alexandria', 36000),
('Giza Logistics Center', 'Giza',       29500),
('Delta Regional Depot',  'Mansoura',   21000);
GO

INSERT INTO dbo.Products (Product_Name, Category, Unit_Price, Warehouse_ID) VALUES
-- Cairo Warehouse (Warehouse_ID = 1): includes ordered AND unordered items
('Mechanical Keyboard Pro',     'Electronics',  145.00, 1),
('27-inch 4K IPS Monitor',      'Electronics',  389.00, 1),
('USB-C Docking Station',       'Accessories',   89.50, 1),  -- Unordered
('Thermal Shipping Printer',    'Office',       215.00, 1),  -- Unordered
('Industrial Barcode Scanner',  'Hardware',     165.00, 1),  -- Unordered
-- Alexandria Port Hub (Warehouse_ID = 2)
('Noise-Cancelling Headset',    'Audio',        249.00, 2),
('Ergonomic Mesh Chair',        'Furniture',    320.00, 2),
('Wireless Vertical Mouse',     'Accessories',   64.00, 2),
-- Giza Logistics Center (Warehouse_ID = 3)
('Standing Desk Frame',         'Furniture',    410.00, 3),
('Smart UPS Backup 1500VA',     'Hardware',     195.00, 3),
('Cat6A Ethernet Roll 100m',    'Networking',    78.00, 3),
-- Delta Regional Depot (Warehouse_ID = 4)
('Aluminum Laptop Stand',       'Accessories',   49.00, 4),
('Portable SSD 2TB NVMe',       'Storage',      179.00, 4),
('Wi-Fi 6E Mesh Router',        'Networking',   260.00, 4);  -- Unordered
GO

-- Orders (Order_ID starts at 1001)
INSERT INTO dbo.Orders (Customer_ID, Order_Date, Order_Status, Total_Amount) VALUES
(1, '2026-10-05', 'Delivered',  923.00),  -- 1001: Nadia Hassan
(2, '2026-10-12', 'Delivered',  569.00),  -- 1002: Omar El-Sayed (historical price locked!)
(3, '2026-10-20', 'Shipped',    605.00),  -- 1003: Sara Mansour (mismatch payment test)
(4, '2026-11-01', 'Delivered',  718.00),  -- 1004: Karim Abdelrahman
(5, '2026-11-08', 'Processing', 456.00),  -- 1005: Youssef Ibrahim (pending payment)
(6, '2026-11-15', 'Pending',    384.00),  -- 1006: Salma Tarek (unpaid order!)
(1, '2026-11-22', 'Delivered',  503.00),  -- 1007: Nadia Hassan (repeat customer)
(7, '2026-11-28', 'Shipped',    410.00),  -- 1008: Hossam Fathy (failed payment + shipped alert!)
(4, '2026-12-01', 'Delivered',  358.00);  -- 1009: Karim Abdelrahman
GO

-- Order_Items (Product 6 locked at $239.00 in Order 1002 even though current catalog price is $249.00)
INSERT INTO dbo.Order_Items (Order_ID, Product_ID, Quantity, Unit_Price_At_Purchase) VALUES
(1001, 2, 2, 389.00),
(1001, 1, 1, 145.00),

(1002, 6, 1, 239.00),
(1002, 7, 1, 330.00),

(1003, 9,  1, 410.00),
(1003, 10, 1, 195.00),

(1004, 13, 2, 179.00),
(1004, 7,  1, 360.00),

(1005, 11, 4,  78.00),
(1005, 12, 3,  48.00),

(1006, 7,  1, 320.00),
(1006, 8,  1,  64.00),

(1007, 1,  2, 145.00),
(1007, 13, 1, 179.00),
(1007, 12, 1,  34.00),

(1008, 9,  1, 410.00),

(1009, 13, 2, 179.00);
GO

-- Payments (Payment_ID starts at 5001)
INSERT INTO dbo.Payments (Order_ID, Payment_Date, Payment_Method, Payment_Status, Total_Amount, Transaction_Reference) VALUES
(1001, '2026-10-05 14:22:00', 'Credit Card',   'Completed', 923.00, 'TXN-20261005-901'),
(1002, '2026-10-12 09:15:00', 'Bank Transfer', 'Completed', 569.00, 'TXN-20261012-902'),
(1003, '2026-10-20 16:40:00', 'Credit Card',   'Completed', 500.00, 'TXN-20261020-903'), -- Intentional $105 mismatch!
(1004, '2026-11-01 11:05:00', 'InstaPay',      'Completed', 718.00, 'TXN-20261101-904'),
(1005, '2026-11-08 18:30:00', 'Bank Transfer', 'Pending',   456.00, 'TXN-20261108-905'),
-- Order 1006 has NO payment record yet (Unpaid)
(1007, '2026-11-22 10:12:00', 'Credit Card',   'Completed', 503.00, 'TXN-20261122-907'),
(1008, '2026-11-28 13:50:00', 'Credit Card',   'Failed',    410.00, 'TXN-20261128-908'), -- Shipped with Failed payment!
(1009, '2026-12-01 15:00:00', 'InstaPay',      'Completed', 358.00, 'TXN-20261201-909');
GO
