from datetime import date
import customtkinter as ctk
from tkinter import messagebox
from db import repository as repo
from ui.icons import get_icon
from ui.theme import get_colors, scrollable_kwargs, fmt_currency, create_kpi_row, create_treeview


class NewOrderView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, preset_customer_id: int | None = None, preset_product_id: int | None = None):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.customers = []
        self.products = []
        self.warehouses = []
        self.selected_customer_id = preset_customer_id
        self.cart: dict[int, dict] = {}
        self._preset_product_id = preset_product_id
        self._load_reference_data()
        self._build_layout()

    def _load_reference_data(self):
        try:
            self.customers = repo.fetch_customers()
            self.products = repo.fetch_products()
            self.warehouses = repo.fetch_warehouses()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        if self.selected_customer_id is None and self.customers:
            self.selected_customer_id = self.customers[0]["Customer_ID"]

        if self._preset_product_id is not None:
            for p in self.products:
                if p["Product_ID"] == self._preset_product_id:
                    self.cart[p["Product_ID"]] = {
                        "product_id": p["Product_ID"],
                        "name": p["Product_Name"],
                        "price": p["Unit_Price"],
                        "qty": 1,
                        "warehouse_city": p["Warehouse_City"],
                        "warehouse_name": p["Warehouse_Name"],
                    }
                    break

    def _get_selected_customer(self) -> dict | None:
        for c in self.customers:
            if c["Customer_ID"] == self.selected_customer_id:
                return c
        return None

    def _build_layout(self):
        c = get_colors()

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text="  Create New Order",
            image=get_icon("new_order", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            hdr,
            text=" Orders List",
            image=get_icon("arrow_left", size=(15, 15), variant="auto"),
            compound="left",
            width=125,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=lambda: self.app.navigate("orders"),
        ).pack(side="right")

        self.kpi_container = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_container.pack(fill="x", pady=(0, 12))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)

        left = ctk.CTkFrame(body, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        # Customer Search Card
        cust_card = ctk.CTkFrame(left, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        cust_card.pack(fill="x", pady=(0, 12))

        ch = ctk.CTkFrame(cust_card, fg_color="transparent")
        ch.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            ch,
            text="  1. Select Customer (Live Search)",
            image=get_icon("customers", size=(16, 16), variant="blue"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            ch,
            text="Add Customer",
            image=get_icon("plus", size=(14, 14), variant="white"),
            compound="left",
            width=130,
            height=28,
            command=self._open_add_customer,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            ch,
            text="Edit Selected",
            image=get_icon("edit", size=(14, 14), variant="auto"),
            compound="left",
            width=115,
            height=28,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._open_edit_customer,
        ).pack(side="right")

        srow = ctk.CTkFrame(cust_card, fg_color="transparent")
        srow.pack(fill="x", padx=14, pady=(0, 6))
        self.cust_search_entry = ctk.CTkEntry(srow, placeholder_text="Search by name, email, city, or ID...")
        self.cust_search_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.cust_search_entry.bind("<KeyRelease>", lambda _e: self._populate_customer_tree())
        ctk.CTkButton(srow, text="Clear", width=65, fg_color="transparent", border_width=1,
                      command=self._clear_cust_search).pack(side="right")

        cw, self.cust_tree = create_treeview(
            cust_card,
            [
                ("id", "ID", 50, "center"),
                ("name", "Full Name", 165, "w"),
                ("email", "Email", 190, "w"),
                ("city", "City", 100, "w"),
            ],
            height=4,
        )
        cw.pack(fill="x", padx=12, pady=(0, 8))
        self.cust_tree.bind("<<TreeviewSelect>>", self._on_customer_select)

        self.selected_cust_lbl = ctk.CTkLabel(cust_card, text="", font=("Segoe UI", 11, "bold"), text_color=c["accent"])
        self.selected_cust_lbl.pack(anchor="w", padx=14, pady=(0, 10))

        # Product Catalog Card
        prod_card = ctk.CTkFrame(left, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        prod_card.pack(fill="x")

        ph = ctk.CTkFrame(prod_card, fg_color="transparent")
        ph.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            ph,
            text="  2. Add Products to Cart",
            image=get_icon("products", size=(16, 16), variant="blue"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")

        pbar = ctk.CTkFrame(prod_card, fg_color="transparent")
        pbar.pack(fill="x", padx=14, pady=(0, 8))
        self.prod_search = ctk.CTkEntry(pbar, placeholder_text="Search product or category...", width=200)
        self.prod_search.pack(side="left", padx=(0, 6))
        self.prod_search.bind("<KeyRelease>", lambda _e: self._populate_product_tree())

        wh_names = ["All Warehouses"] + [w["Warehouse_Name"] for w in self.warehouses]
        self.prod_wh_cb = ctk.CTkComboBox(pbar, values=wh_names, width=165, command=lambda _: self._populate_product_tree())
        self.prod_wh_cb.set("All Warehouses")
        self.prod_wh_cb.pack(side="left", padx=(0, 6))

        self.qty_entry = ctk.CTkEntry(pbar, width=55, placeholder_text="Qty")
        self.qty_entry.insert(0, "1")
        self.qty_entry.pack(side="right", padx=(6, 0))
        ctk.CTkLabel(pbar, text="Qty:").pack(side="right")

        pw, self.prod_tree = create_treeview(
            prod_card,
            [
                ("id", "SKU", 50, "center"),
                ("name", "Product Name", 185, "w"),
                ("cat", "Category", 95, "w"),
                ("price", "Unit Price", 85, "e"),
                ("wh", "Warehouse", 135, "w"),
                ("route", "Route", 80, "center"),
            ],
            height=8,
        )
        pw.pack(fill="x", padx=12, pady=(0, 8))
        self.prod_tree.bind("<Double-1>", lambda _e: self._add_selected_product())

        ctk.CTkButton(
            prod_card,
            text="Add Selected Product to Cart",
            image=get_icon("plus", size=(15, 15), variant="white"),
            compound="left",
            command=self._add_selected_product,
        ).pack(anchor="e", padx=14, pady=(0, 12))

        # RIGHT COLUMN: Live Cart + Order Settings + Payment
        right = ctk.CTkFrame(body, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        ctk.CTkLabel(
            right,
            text="  3. Order Cart & Checkout",
            image=get_icon("new_order", size=(16, 16), variant="green"),
            compound="left",
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 6))

        cart_w, self.cart_tree = create_treeview(
            right,
            [
                ("name", "Product", 150, "w"),
                ("qty", "Qty", 45, "center"),
                ("price", "Unit", 75, "e"),
                ("sub", "Subtotal", 85, "e"),
            ],
            height=7,
        )
        cart_w.pack(fill="x", padx=12, pady=(0, 8))

        cctrl = ctk.CTkFrame(right, fg_color="transparent")
        cctrl.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkButton(cctrl, text="+1", width=44, height=28, command=lambda: self._adjust_cart_qty(1)).pack(side="left", padx=(0, 4))
        ctk.CTkButton(cctrl, text="-1", width=44, height=28, command=lambda: self._adjust_cart_qty(-1)).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            cctrl,
            text="Remove",
            image=get_icon("trash", size=(14, 14), variant="white"),
            compound="left",
            width=92,
            height=28,
            fg_color=c["danger"],
            command=self._remove_cart_item,
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(cctrl, text="Clear Cart", width=85, height=28, fg_color="transparent", border_width=1,
                      command=self._clear_cart).pack(side="right")

        meta = ctk.CTkFrame(right, fg_color=c["surface"], corner_radius=8)
        meta.pack(fill="x", padx=14, pady=(0, 10))
        meta.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(meta, text="Order Date (YYYY-MM-DD):").grid(row=0, column=0, sticky="w", padx=10, pady=6)
        self.date_entry = ctk.CTkEntry(meta)
        self.date_entry.insert(0, date.today().isoformat())
        self.date_entry.grid(row=0, column=1, sticky="ew", padx=10, pady=6)

        ctk.CTkLabel(meta, text="Initial Order Status:").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        self.status_cb = ctk.CTkComboBox(meta, values=["Pending", "Processing", "Shipped", "Delivered"])
        self.status_cb.set("Pending")
        self.status_cb.grid(row=1, column=1, sticky="ew", padx=10, pady=6)

        self.include_pay_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            right, text="Record Initial Payment in Same Transaction",
            variable=self.include_pay_var, command=self._toggle_pay_fields
        ).pack(anchor="w", padx=14, pady=(4, 6))

        self.pay_frame = ctk.CTkFrame(right, fg_color=c["surface"], corner_radius=8)
        self.pay_frame.pack(fill="x", padx=14, pady=(0, 10))
        self.pay_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.pay_frame, text="Payment Method:").grid(row=0, column=0, sticky="w", padx=10, pady=5)
        self.pay_method_cb = ctk.CTkComboBox(self.pay_frame, values=["Credit Card", "Bank Transfer", "InstaPay", "Cash on Delivery"])
        self.pay_method_cb.set("Credit Card")
        self.pay_method_cb.grid(row=0, column=1, sticky="ew", padx=10, pady=5)

        ctk.CTkLabel(self.pay_frame, text="Payment Status:").grid(row=1, column=0, sticky="w", padx=10, pady=5)
        self.pay_status_cb = ctk.CTkComboBox(self.pay_frame, values=["Completed", "Pending", "Failed"])
        self.pay_status_cb.set("Completed")
        self.pay_status_cb.grid(row=1, column=1, sticky="ew", padx=10, pady=5)

        ctk.CTkLabel(self.pay_frame, text="Transaction Ref:").grid(row=2, column=0, sticky="w", padx=10, pady=5)
        self.pay_ref_entry = ctk.CTkEntry(self.pay_frame, placeholder_text="e.g., TXN-20261205-001")
        self.pay_ref_entry.grid(row=2, column=1, sticky="ew", padx=10, pady=5)

        self.total_lbl = ctk.CTkLabel(right, text="Draft Total: $0.00", font=("Segoe UI", 18, "bold"), text_color=c["success"])
        self.total_lbl.pack(anchor="e", padx=14, pady=(4, 10))

        ctk.CTkButton(
            right,
            text="  Submit Order (SQL Transaction)",
            image=get_icon("check", size=(16, 16), variant="white"),
            compound="left",
            height=40,
            font=("Segoe UI", 13, "bold"),
            command=self._submit_order,
        ).pack(fill="x", padx=14, pady=(0, 14))

        self._populate_customer_tree()
        self._populate_product_tree()
        self._refresh_cart_and_kpis()

    def _toggle_pay_fields(self):
        state = "normal" if self.include_pay_var.get() else "disabled"
        self.pay_method_cb.configure(state=state)
        self.pay_status_cb.configure(state=state)
        self.pay_ref_entry.configure(state=state)

    def _clear_cust_search(self):
        self.cust_search_entry.delete(0, "end")
        self._populate_customer_tree()

    def _populate_customer_tree(self):
        q = self.cust_search_entry.get().strip().lower()
        self.cust_tree.delete(*self.cust_tree.get_children())
        matched = []
        for cust in self.customers:
            blob = f"{cust['Customer_ID']} {cust['Full_Name']} {cust['Email']} {cust['City']}".lower()
            if not q or q in blob:
                matched.append(cust)
        for idx, cust in enumerate(matched):
            self.cust_tree.insert(
                "", "end", iid=str(cust["Customer_ID"]),
                values=(cust["Customer_ID"], cust["Full_Name"], cust["Email"], cust["City"] or "-"),
                tags=("odd" if idx % 2 else "even",),
            )
        if self.selected_customer_id and self.cust_tree.exists(str(self.selected_customer_id)):
            self.cust_tree.selection_set(str(self.selected_customer_id))
        self._update_selected_customer_label()

    def _on_customer_select(self, _event=None):
        sel = self.cust_tree.selection()
        if sel:
            self.selected_customer_id = int(sel[0])
            self._update_selected_customer_label()
            self._populate_product_tree()
            self._refresh_cart_and_kpis()

    def _update_selected_customer_label(self):
        cust = self._get_selected_customer()
        if cust:
            self.selected_cust_lbl.configure(
                text=f"Selected: {cust['Full_Name']} (#{cust['Customer_ID']}) · {cust['City'] or 'No City'} · Lifetime Spend: {fmt_currency(cust['Lifetime_Spend'])}"
            )
        else:
            self.selected_cust_lbl.configure(text="No customer selected.")

    def _populate_product_tree(self):
        q = self.prod_search.get().strip().lower()
        wh_filter = self.prod_wh_cb.get()
        cust = self._get_selected_customer()
        cust_city = (cust["City"] or "").strip().lower() if cust else ""

        self.prod_tree.delete(*self.prod_tree.get_children())
        self._visible_products = {}
        idx = 0
        for p in self.products:
            if wh_filter != "All Warehouses" and p["Warehouse_Name"] != wh_filter:
                continue
            blob = f"{p['Product_Name']} {p['Category']} {p['Warehouse_Name']}".lower()
            if q and q not in blob:
                continue
            wh_city = (p["Warehouse_City"] or "").strip().lower()
            route = "Same-City" if (cust_city and cust_city == wh_city) else "Inter-City"
            self._visible_products[str(p["Product_ID"])] = p
            self.prod_tree.insert(
                "", "end", iid=str(p["Product_ID"]),
                values=(p["Product_ID"], p["Product_Name"], p["Category"], fmt_currency(p["Unit_Price"]), p["Warehouse_Name"], route),
                tags=("odd" if idx % 2 else "even",),
            )
            idx += 1

    def _add_selected_product(self):
        sel = self.prod_tree.selection()
        if not sel:
            messagebox.showwarning("Select Product", "Select a product from the catalog first.")
            return
        try:
            qty = int(self.qty_entry.get().strip())
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Quantity", "Enter a positive integer quantity.")
            return

        p = self._visible_products[sel[0]]
        pid = p["Product_ID"]
        if pid in self.cart:
            self.cart[pid]["qty"] += qty
        else:
            self.cart[pid] = {
                "product_id": pid,
                "name": p["Product_Name"],
                "price": p["Unit_Price"],
                "qty": qty,
                "warehouse_city": p["Warehouse_City"],
                "warehouse_name": p["Warehouse_Name"],
            }
        self._refresh_cart_and_kpis()

    def _adjust_cart_qty(self, delta: int):
        sel = self.cart_tree.selection()
        if not sel:
            return
        pid = int(sel[0])
        if pid in self.cart:
            self.cart[pid]["qty"] += delta
            if self.cart[pid]["qty"] <= 0:
                del self.cart[pid]
        self._refresh_cart_and_kpis()

    def _remove_cart_item(self):
        sel = self.cart_tree.selection()
        if not sel:
            return
        pid = int(sel[0])
        self.cart.pop(pid, None)
        self._refresh_cart_and_kpis()

    def _clear_cart(self):
        self.cart.clear()
        self._refresh_cart_and_kpis()

    def _refresh_cart_and_kpis(self):
        c = get_colors()
        self.cart_tree.delete(*self.cart_tree.get_children())
        total = 0.0
        total_units = 0
        same_city = 0
        cust = self._get_selected_customer()
        cust_city = (cust["City"] or "").strip().lower() if cust else ""

        for idx, (pid, item) in enumerate(self.cart.items()):
            sub = item["qty"] * item["price"]
            total += sub
            total_units += item["qty"]
            if cust_city and cust_city == (item["warehouse_city"] or "").strip().lower():
                same_city += 1
            self.cart_tree.insert(
                "", "end", iid=str(pid),
                values=(item["name"], item["qty"], fmt_currency(item["price"]), fmt_currency(sub)),
                tags=("odd" if idx % 2 else "even",),
            )

        self.total_lbl.configure(text=f"Draft Total: {fmt_currency(total)}")

        for w in self.kpi_container.winfo_children():
            w.destroy()
        inter_city = len(self.cart) - same_city
        cust_name = cust["Full_Name"] if cust else "None"
        cust_hist = f"{cust['Order_Count']} orders · {fmt_currency(cust['Lifetime_Spend'])}" if cust else "Select a customer"

        create_kpi_row(self.kpi_container, [
            ("Draft Total", fmt_currency(total), "Prices locked on submit", c["success"], "dollar"),
            ("Cart Volume", f"{len(self.cart)} lines / {total_units} units", "Distinct SKUs & total qty", c["accent"], "new_order"),
            ("Target Customer", cust_name, cust_hist, None, "customers"),
            ("Fulfillment Preview", f"{same_city} Same / {inter_city} Inter",
             f"Ship-to: {cust['City'] if cust and cust['City'] else 'N/A'}", None, "truck"),
        ]).pack(fill="x")

    def _open_add_customer(self):
        from ui.customers_view import CustomerFormModal
        def on_done(new_cid=None):
            self.customers = repo.fetch_customers()
            if new_cid:
                self.selected_customer_id = new_cid
            self._populate_customer_tree()
            self._populate_product_tree()
            self._refresh_cart_and_kpis()
        CustomerFormModal(self, self.app, on_saved=on_done)

    def _open_edit_customer(self):
        cust = self._get_selected_customer()
        if not cust:
            messagebox.showwarning("No Customer", "Select a customer first.")
            return
        from ui.customers_view import CustomerFormModal
        def on_done(_cid=None):
            self.customers = repo.fetch_customers()
            self._populate_customer_tree()
            self._populate_product_tree()
            self._refresh_cart_and_kpis()
        CustomerFormModal(self, self.app, on_saved=on_done, customer=cust)

    def _submit_order(self):
        if self.selected_customer_id is None:
            messagebox.showwarning("Missing Customer", "Please select a customer.")
            return
        if not self.cart:
            messagebox.showwarning("Empty Cart", "Add at least one product to the cart.")
            return

        order_date = self.date_entry.get().strip() or date.today().isoformat()
        order_status = self.status_cb.get()
        items = [{"product_id": pid, "quantity": it["qty"]} for pid, it in self.cart.items()]

        init_pay = None
        if self.include_pay_var.get():
            init_pay = {
                "payment_method": self.pay_method_cb.get(),
                "payment_status": self.pay_status_cb.get(),
                "transaction_reference": self.pay_ref_entry.get().strip(),
            }

        try:
            new_oid = repo.create_order_transaction(
                customer_id=self.selected_customer_id,
                order_date=order_date,
                order_status=order_status,
                items=items,
                initial_payment=init_pay,
            )
            self.app.show_toast(f"Order #{new_oid} created in SQL Server.", kind="success")
            self.app.open_order_details(new_oid)
        except Exception as exc:
            messagebox.showerror("Transaction Failed", str(exc))
