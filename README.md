# OMS Control v2 — Python Desktop App (CustomTkinter + Microsoft SQL Server)

A complete desktop Warehouse & Order Management System built with **Python**, **CustomTkinter**, **Pillow** (bundled dark/light high-DPI icons), and **Microsoft SQL Server (`pyodbc`)** implementing all 6 relational tables (`Customers`, `Warehouses`, `Products`, `Orders`, `Order_Items`, `Payments`).

## What's New in v2
* **Bundled Crisp Dark/Light Icon Suite (`assets/icons/`):** High-DPI anti-aliased icons across the sidebar, page headers, KPI card badges, action buttons, modals, and SQL/Relational Algebra panels that automatically adapt between Dark Mode and Light Mode.
* **Modern Rounded Auto-Hide Table Scrollbars:** Replaced classic gray `ttk.Scrollbar` widgets with dark/light-matched `CTkScrollbar` bars that automatically hide when rows or columns already fit inside the table.
* **Frameless Dark/Light Treeview Tables:** Removed the classic `clam` white border rectangle around data grids for a seamless modern desktop finish.

## 1. Prerequisites
1. **Python 3.10+**
2. **Microsoft SQL Server** (Express, Developer, or Standard)
3. **Microsoft ODBC Driver 17 or 18 for SQL Server**

## 2. Install Dependencies
```bash
pip install -r requirements.txt
```

## 3. Initialize & Run
```bash
python sql/setup_db.py
python main.py
```
*(Or click **DB Settings / Seed** in the sidebar to configure your server instance and seed directly from the GUI.)*
