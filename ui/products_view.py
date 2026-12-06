import customtkinter as ctk
from tkinter import messagebox
from db import repository as repo
from ui.icons import get_icon
from ui.theme import (
    get_colors, scrollable_kwargs, fmt_currency, fmt_int, create_kpi_row,
    create_treeview, copy_to_clipboard, show_sql_popup,
)


class ProductFormModal(ctk.CTkToplevel):
    def __init__(self, parent, app, on_saved, product: dict | None = None, preset_warehouse_id: int | None = None):
        super().__init__(parent)
        self.app = app
        self.on_saved = on_saved
        self.product = product
        self.title("Edit Product" if product else "Add Product")
        self.geometry("440x400")
        self.transient(parent)
        self.grab_set()

        warehouses = repo.fetch_warehouses()
        self._wh_map = {f"{w['Warehouse_ID']} - {w['Warehouse_Name']} ({w['City']})": w["Warehouse_ID"] for w in warehouses}

        ctk.CTkLabel(
            self,
            text="  Edit Product" if product else "  Add Product",
            image=get_icon("products", size=(18, 18), variant="blue"),
            compound="left",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w", padx=20, pady=(14, 6))

        ctk.CTkLabel(self, text="Product Name:").pack(anchor="w", padx=20, pady=(4, 2))
        self.name_entry = ctk.CTkEntry(self)
        self.name_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Category:").pack(anchor="w", padx=20, pady=(4, 2))
        self.cat_entry = ctk.CTkEntry(self, placeholder_text="Electronics, Furniture, Audio...")
        self.cat_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Unit Price ($):").pack(anchor="w", padx=20, pady=(4, 2))
        self.price_entry = ctk.CTkEntry(self, placeholder_text="e.g., 149.99")
        self.price_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Stocking Warehouse:").pack(anchor="w", padx=20, pady=(4, 2))
        self.wh_cb = ctk.CTkComboBox(self, values=list(self._wh_map.keys()))
        self.wh_cb.pack(fill="x", padx=20, pady=(0, 10))

        target_wid = product["Warehouse_ID"] if product else preset_warehouse_id
        selected_key = next((k for k, v in self._wh_map.items() if v == target_wid), None)
        if selected_key:
            self.wh_cb.set(selected_key)
        elif self._wh_map:
            self.wh_cb.set(next(iter(self._wh_map.keys())))

        if product:
            self.name_entry.insert(0, product["Product_Name"])
            self.cat_entry.insert(0, product["Category"])
            self.price_entry.insert(0, f"{product['Unit_Price']:.2f}")
            ctk.CTkLabel(
                self,
                text="Note: Updating Unit Price will NOT modify historical Order_Items.Unit_Price_At_Purchase.",
                font=("Segoe UI", 10), text_color=get_colors()["muted"], wraplength=390, justify="left"
            ).pack(anchor="w", padx=20, pady=(0, 8))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=8)
        ctk.CTkButton(
            btns,
            text="Save Product",
            image=get_icon("check", size=(15, 15), variant="white"),
            compound="left",
            command=self._save,
        ).pack(side="left")
        ctk.CTkButton(btns, text="Cancel", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _save(self):
        name = self.name_entry.get().strip()
        cat = self.cat_entry.get().strip()
        try:
            price = float(self.price_entry.get().strip())
            if price < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Price", "Enter a valid non-negative number for Unit Price.")
            return
        if not name:
            messagebox.showwarning("Required Field", "Product Name is required.")
            return
        wid = self._wh_map.get(self.wh_cb.get())
        if not wid:
            messagebox.showwarning("Required Field", "Select a stocking warehouse.")
            return
        try:
            if self.product:
                repo.update_product(self.product["Product_ID"], name, cat, price, wid)
                self.app.show_toast(f"Product '{name}' updated.", kind="success")
            else:
                repo.create_product(name, cat, price, wid)
                self.app.show_toast(f"Product '{name}' added.", kind="success")
            self.on_saved()
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))


class LinkedWarehouseModal(ctk.CTkToplevel):
    def __init__(self, parent, app, product: dict, on_changed):
        super().__init__(parent)
        self.app = app
        self.product = product
        self.on_changed = on_changed
        self.title(f"Linked Warehouse · {product['Product_Name']}")
        self.geometry("620x430")
        self.transient(parent)
        self.grab_set()

        c = get_colors()
        all_whs = repo.fetch_warehouses()
        wh = next((w for w in all_whs if w["Warehouse_ID"] == product["Warehouse_ID"]), None)
        siblings = repo.fetch_products(warehouse_id=product["Warehouse_ID"])

        ctk.CTkLabel(
            self,
            text=f"  {product['Product_Name']} (SKU #{product['Product_ID']})",
            image=get_icon("products", size=(18, 18), variant="blue"),
            compound="left",
            font=("Segoe UI", 17, "bold"),
        ).pack(anchor="w", padx=18, pady=(16, 4))
        if wh:
            ctk.CTkLabel(
                self,
                text=f"Currently stocked at: {wh['Warehouse_Name']} ({wh['City']}) · {fmt_int(wh['Total_Square_Feet'] or 0)} sq ft · {wh['SKU_Count']} SKUs",
                font=("Segoe UI", 12), text_color=c["accent"]
            ).pack(anchor="w", padx=18, pady=(0, 10))

        rbox = ctk.CTkFrame(self, fg_color=c["surface"], corner_radius=8)
        rbox.pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkLabel(rbox, text="Transfer to Warehouse:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=10, pady=10)
        self._wh_map = {f"{w['Warehouse_ID']} - {w['Warehouse_Name']} ({w['City']})": w["Warehouse_ID"] for w in all_whs}
        self.wh_cb = ctk.CTkComboBox(rbox, values=list(self._wh_map.keys()), width=250)
        cur_key = next((k for k, v in self._wh_map.items() if v == product["Warehouse_ID"]), None)
        if cur_key:
            self.wh_cb.set(cur_key)
        self.wh_cb.pack(side="left", padx=6)
        ctk.CTkButton(
            rbox,
            text="Transfer",
            image=get_icon("transfer", size=(14, 14), variant="white"),
            compound="left",
            width=105,
            command=self._transfer,
        ).pack(side="left", padx=6)

        ctk.CTkLabel(self, text="Sibling Products in Same Warehouse:", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(2, 4))
        wrap, tree = create_treeview(
            self,
            [("id", "SKU", 55, "center"), ("name", "Product Name", 240, "w"), ("cat", "Category", 110, "w"), ("price", "Price", 90, "e")],
            height=6,
        )
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        for idx, s in enumerate(siblings):
            tree.insert("", "end", values=(s["Product_ID"], s["Product_Name"], s["Category"], fmt_currency(s["Unit_Price"])),
                        tags=("odd" if idx % 2 else "even",))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkButton(
            btns,
            text="Go to Warehouse Page ",
            image=get_icon("arrow_right", size=(14, 14), variant="white"),
            compound="right",
            command=self._go_to_warehouse,
        ).pack(side="left")
        ctk.CTkButton(btns, text="Close", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _transfer(self):
        new_wid = self._wh_map.get(self.wh_cb.get())
        if new_wid and new_wid != self.product["Warehouse_ID"]:
            repo.reassign_product_warehouse(self.product["Product_ID"], new_wid)
            self.app.show_toast("Product transferred to new warehouse.", kind="success")
            self.on_changed()
            self.destroy()

    def _go_to_warehouse(self):
        wid = self.product["Warehouse_ID"]
        self.destroy()
        self.app.navigate("warehouses", focus_warehouse_id=wid)


class ProductsView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, warehouse_filter_id: int | None = None, focus_product_id: int | None = None):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.warehouse_filter_id = warehouse_filter_id
        self.focus_product_id = focus_product_id
        self.search_text = ""
        self.category_filter = "All"
        self.ra_threshold = 100.0
        self.apply_ra_to_table = False
        self.render()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def render(self):
        self.clear()
        c = get_colors()
        try:
            all_products = repo.fetch_products()
            warehouses = repo.fetch_warehouses()
            categories = ["All"] + repo.fetch_product_categories()
            products = repo.fetch_products(
                search=self.search_text,
                category=self.category_filter,
                warehouse_id=self.warehouse_filter_id,
                min_price_exclusive=self.ra_threshold if self.apply_ra_to_table else None,
            )
            ra_products = repo.fetch_ra_products_over_price(self.ra_threshold)
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text="  Products Catalog",
            image=get_icon("products", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            hdr,
            text="Add Product",
            image=get_icon("plus", size=(15, 15), variant="white"),
            compound="left",
            width=135,
            command=lambda: ProductFormModal(self, self.app, on_saved=self.render),
        ).pack(side="right")

        avg_price = sum(p["Unit_Price"] for p in products) / len(products) if products else 0.0
        total_units = sum(p["Units_Sold"] for p in products)
        total_rev = sum(p["Revenue"] for p in products)
        top_prod = max(products, key=lambda x: x["Revenue"], default=None)

        create_kpi_row(self, [
            ("Catalog SKUs", fmt_int(len(products)), f"Out of {len(all_products)} total SKUs", c["accent"], "products"),
            ("Average Unit Price", fmt_currency(avg_price), "Current catalog pricing", None, "dollar"),
            ("Sales Volume & Revenue", fmt_currency(total_rev), f"{fmt_int(total_units)} units sold", c["success"], "orders"),
            ("Top Product", top_prod["Product_Name"][:20] if top_prod else "N/A",
             fmt_currency(top_prod["Revenue"]) if top_prod else "$0.00", None, "award"),
        ]).pack(fill="x", pady=(0, 12))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))

        self.search_entry = ctk.CTkEntry(bar, placeholder_text="Search product, category, warehouse...", width=220)
        self.search_entry.insert(0, self.search_text)
        self.search_entry.pack(side="left", padx=(0, 6))
        self.search_entry.bind("<Return>", lambda _e: self._apply_filters())

        self.cat_cb = ctk.CTkComboBox(bar, values=categories, width=130, command=lambda _: self._apply_filters())
        self.cat_cb.set(self.category_filter if self.category_filter in categories else "All")
        self.cat_cb.pack(side="left", padx=(0, 6))

        wh_choices = ["All Warehouses"] + [f"{w['Warehouse_ID']} - {w['Warehouse_Name']}" for w in warehouses]
        self._wh_filter_map = {f"{w['Warehouse_ID']} - {w['Warehouse_Name']}": w["Warehouse_ID"] for w in warehouses}
        self.wh_cb = ctk.CTkComboBox(bar, values=wh_choices, width=185, command=lambda _: self._apply_filters())
        cur_wh_label = next((k for k, v in self._wh_filter_map.items() if v == self.warehouse_filter_id), "All Warehouses")
        self.wh_cb.set(cur_wh_label)
        self.wh_cb.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            bar,
            text="Filter",
            image=get_icon("filter", size=(14, 14), variant="white"),
            compound="left",
            width=82,
            command=self._apply_filters,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            bar,
            text="Delete",
            image=get_icon("trash", size=(14, 14), variant="white"),
            compound="left",
            width=88,
            fg_color=c["danger"],
            command=self._delete_selected,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="Edit",
            image=get_icon("edit", size=(14, 14), variant="auto"),
            compound="left",
            width=78,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._edit_selected,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="Linked Warehouse ",
            image=get_icon("arrow_right", size=(14, 14), variant="white"),
            compound="right",
            width=160,
            command=self._open_linked_warehouse,
        ).pack(side="right")

        wrap, self.tree = create_treeview(
            self,
            [
                ("id", "SKU", 55, "center"),
                ("name", "Product Name", 210, "w"),
                ("cat", "Category", 110, "w"),
                ("price", "Unit Price", 95, "e"),
                ("wh", "Warehouse", 170, "w"),
                ("sold", "Units Sold", 85, "center"),
                ("rev", "Revenue", 105, "e"),
            ],
            height=9,
        )
        wrap.pack(fill="x", pady=(0, 14))
        self._prod_by_id = {}
        for idx, p in enumerate(products):
            self._prod_by_id[p["Product_ID"]] = p
            self.tree.insert(
                "", "end", iid=str(p["Product_ID"]),
                values=(
                    p["Product_ID"], p["Product_Name"], p["Category"],
                    fmt_currency(p["Unit_Price"]), f"{p['Warehouse_Name']} ({p['Warehouse_City']})",
                    p["Units_Sold"], fmt_currency(p["Revenue"]),
                ),
                tags=("odd" if idx % 2 else "even",),
            )
        if self.focus_product_id and self.tree.exists(str(self.focus_product_id)):
            self.tree.selection_set(str(self.focus_product_id))
            self.tree.see(str(self.focus_product_id))
            self.focus_product_id = None
        self.tree.bind("<Double-1>", lambda _e: self._open_linked_warehouse())

        # Embedded Relational Algebra Selection Panel
        ra_card = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["accent"], corner_radius=12)
        ra_card.pack(fill="x", pady=(0, 10))

        rah = ctk.CTkFrame(ra_card, fg_color="transparent")
        rah.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            rah,
            text=f"  Relational Algebra Selection:  σ_(Unit_Price > {self.ra_threshold:g})(Products)",
            image=get_icon("filter", size=(16, 16), variant="blue"),
            compound="left",
            font=("Consolas", 13, "bold"),
            text_color=c["accent"],
        ).pack(side="left")

        sql_text = repo.SQL_RA_PRODUCTS_OVER_PRICE.format(threshold=f"{self.ra_threshold:g}")

        ctrl = ctk.CTkFrame(ra_card, fg_color="transparent")
        ctrl.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(ctrl, text="Threshold ($):").pack(side="left", padx=(0, 6))
        self.thresh_entry = ctk.CTkEntry(ctrl, width=80)
        self.thresh_entry.insert(0, f"{self.ra_threshold:g}")
        self.thresh_entry.pack(side="left", padx=(0, 6))
        ctk.CTkButton(ctrl, text="Run σ", width=70, height=28, command=self._update_threshold).pack(side="left", padx=(0, 12))

        self.apply_ra_var = ctk.BooleanVar(value=self.apply_ra_to_table)
        ctk.CTkCheckBox(ctrl, text="Apply σ filter to main Products table", variable=self.apply_ra_var,
                        command=self._toggle_apply_ra).pack(side="left")

        share = (len(ra_products) / len(all_products) * 100) if all_products else 0.0
        ctk.CTkLabel(
            ctrl,
            text=f"{len(ra_products)} of {len(all_products)} SKUs match ({share:.1f}%)",
            font=("Segoe UI", 11, "bold"), text_color=c["success"]
        ).pack(side="right")

        rw, self.ra_tree = create_treeview(
            ra_card,
            [
                ("id", "Product_ID", 90, "center"),
                ("name", "Product_Name", 240, "w"),
                ("cat", "Category", 120, "w"),
                ("price", "Unit_Price", 110, "e"),
                ("wh", "Warehouse_ID / Name", 190, "w"),
            ],
            height=5,
        )
        rw.pack(fill="x", padx=12, pady=(0, 12))
        for idx, p in enumerate(ra_products):
            self.ra_tree.insert(
                "", "end",
                values=(p["Product_ID"], p["Product_Name"], p["Category"],
                        fmt_currency(p["Unit_Price"]), f"#{p['Warehouse_ID']} · {p['Warehouse_Name']}"),
                tags=("odd" if idx % 2 else "even",),
            )

    def _apply_filters(self):
        self.search_text = self.search_entry.get().strip()
        self.category_filter = self.cat_cb.get()
        self.warehouse_filter_id = self._wh_filter_map.get(self.wh_cb.get())
        self.render()

    def _update_threshold(self):
        try:
            self.ra_threshold = float(self.thresh_entry.get().strip())
        except ValueError:
            messagebox.showerror("Invalid Threshold", "Enter a numeric price threshold.")
            return
        self.render()

    def _toggle_apply_ra(self):
        self.apply_ra_to_table = self.apply_ra_var.get()
        self.render()

    def _selected_product(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select Product", "Select a product row first.")
            return None
        return self._prod_by_id.get(int(sel[0]))

    def _edit_selected(self):
        p = self._selected_product()
        if p:
            ProductFormModal(self, self.app, on_saved=self.render, product=p)

    def _delete_selected(self):
        p = self._selected_product()
        if not p:
            return
        ok, msg = repo.delete_product(p["Product_ID"])
        if ok:
            self.app.show_toast(msg, kind="success")
            self.render()
        else:
            messagebox.showerror("Foreign Key Protection", msg)

    def _open_linked_warehouse(self):
        p = self._selected_product()
        if p:
            LinkedWarehouseModal(self, self.app, p, on_changed=self.render)
