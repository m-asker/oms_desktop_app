import customtkinter as ctk
from tkinter import messagebox
from db import repository as repo
from ui.icons import get_icon
from ui.theme import (
    get_colors, scrollable_kwargs, fmt_currency, fmt_int, create_kpi_row,
    create_treeview, copy_to_clipboard, show_sql_popup,
)


class WarehouseFormModal(ctk.CTkToplevel):
    def __init__(self, parent, app, on_saved, warehouse: dict | None = None):
        super().__init__(parent)
        self.app = app
        self.on_saved = on_saved
        self.warehouse = warehouse
        self.title("Edit Warehouse" if warehouse else "Add Warehouse")
        self.geometry("420x320")
        self.transient(parent)
        self.grab_set()

        ctk.CTkLabel(
            self,
            text="  Edit Warehouse" if warehouse else "  Add Warehouse",
            image=get_icon("warehouses", size=(18, 18), variant="blue"),
            compound="left",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w", padx=20, pady=(14, 6))

        ctk.CTkLabel(self, text="Warehouse Name:").pack(anchor="w", padx=20, pady=(4, 2))
        self.name_entry = ctk.CTkEntry(self)
        self.name_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="City:").pack(anchor="w", padx=20, pady=(4, 2))
        self.city_entry = ctk.CTkEntry(self)
        self.city_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Total Square Feet:").pack(anchor="w", padx=20, pady=(4, 2))
        self.sqft_entry = ctk.CTkEntry(self, placeholder_text="e.g., 45000")
        self.sqft_entry.pack(fill="x", padx=20, pady=(0, 14))

        if warehouse:
            self.name_entry.insert(0, warehouse["Warehouse_Name"])
            self.city_entry.insert(0, warehouse["City"])
            if warehouse["Total_Square_Feet"]:
                self.sqft_entry.insert(0, str(warehouse["Total_Square_Feet"]))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=8)
        ctk.CTkButton(
            btns,
            text="Save Warehouse",
            image=get_icon("check", size=(15, 15), variant="white"),
            compound="left",
            command=self._save,
        ).pack(side="left")
        ctk.CTkButton(btns, text="Cancel", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _save(self):
        name = self.name_entry.get().strip()
        city = self.city_entry.get().strip()
        sqft_raw = self.sqft_entry.get().strip()
        if not name or not city:
            messagebox.showwarning("Required Fields", "Warehouse Name and City are required.")
            return
        sqft = None
        if sqft_raw:
            try:
                sqft = int(sqft_raw)
                if sqft <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Invalid Number", "Total Square Feet must be a positive integer.")
                return
        try:
            if self.warehouse:
                repo.update_warehouse(self.warehouse["Warehouse_ID"], name, city, sqft)
                self.app.show_toast(f"Warehouse '{name}' updated.", kind="success")
            else:
                repo.create_warehouse(name, city, sqft)
                self.app.show_toast(f"Warehouse '{name}' created.", kind="success")
            self.on_saved()
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))


class WarehouseProductsModal(ctk.CTkToplevel):
    def __init__(self, parent, app, warehouse: dict, all_warehouses: list[dict], on_changed):
        super().__init__(parent)
        self.app = app
        self.warehouse = warehouse
        self.all_warehouses = all_warehouses
        self.on_changed = on_changed
        self.title(f"Products in {warehouse['Warehouse_Name']}")
        self.geometry("790x510")
        self.transient(parent)
        self.grab_set()
        self._build()

    def _build(self):
        for w in self.winfo_children():
            w.destroy()
        c = get_colors()
        products = repo.fetch_products(warehouse_id=self.warehouse["Warehouse_ID"])

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=18, pady=(16, 8))
        ctk.CTkLabel(
            hdr,
            text=f"  {self.warehouse['Warehouse_Name']} ({self.warehouse['City']})",
            image=get_icon("warehouses", size=(20, 20), variant="blue"),
            compound="left",
            font=("Segoe UI", 18, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            hdr,
            text="Open in Products Page ",
            image=get_icon("arrow_right", size=(14, 14), variant="white"),
            compound="right",
            width=185,
            command=self._open_in_products_page,
        ).pack(side="right")

        create_kpi_row(self, [
            ("Assigned SKUs", fmt_int(len(products)), "Active catalog items", c["accent"], "products"),
            ("Facility Area", f"{fmt_int(self.warehouse['Total_Square_Feet'] or 0)} sq ft",
             f"{self.warehouse['SqFt_Per_SKU']} sq ft / SKU", None, "warehouses"),
            ("Warehouse Revenue", fmt_currency(self.warehouse["Total_Revenue"]),
             f"{fmt_currency(self.warehouse['Rev_Per_SqFt'])} / sq ft", c["success"], "dollar"),
        ]).pack(fill="x", padx=18, pady=(0, 10))

        wrap, self.tree = create_treeview(
            self,
            [
                ("id", "SKU", 60, "center"),
                ("name", "Product Name", 230, "w"),
                ("cat", "Category", 110, "w"),
                ("price", "Unit Price", 95, "e"),
                ("sold", "Units Sold", 85, "center"),
                ("rev", "Revenue", 105, "e"),
            ],
            height=9,
        )
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        for idx, p in enumerate(products):
            self.tree.insert(
                "", "end", iid=str(p["Product_ID"]),
                values=(p["Product_ID"], p["Product_Name"], p["Category"],
                        fmt_currency(p["Unit_Price"]), p["Units_Sold"], fmt_currency(p["Revenue"])),
                tags=("odd" if idx % 2 else "even",),
            )

        ctrl = ctk.CTkFrame(self, fg_color=c["surface"], corner_radius=8)
        ctrl.pack(fill="x", padx=18, pady=(0, 14))

        ctk.CTkLabel(ctrl, text="Reassign Selected SKU to:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=10, pady=10)
        other_whs = [w for w in self.all_warehouses if w["Warehouse_ID"] != self.warehouse["Warehouse_ID"]]
        self._wh_map = {f"{w['Warehouse_ID']} - {w['Warehouse_Name']}": w["Warehouse_ID"] for w in other_whs}
        self.target_cb = ctk.CTkComboBox(ctrl, values=list(self._wh_map.keys()) or ["No other warehouses"], width=230)
        if self._wh_map:
            self.target_cb.set(next(iter(self._wh_map.keys())))
        self.target_cb.pack(side="left", padx=6, pady=10)

        ctk.CTkButton(
            ctrl,
            text="Transfer SKU",
            image=get_icon("transfer", size=(14, 14), variant="white"),
            compound="left",
            width=125,
            command=self._reassign_selected,
            state="normal" if self._wh_map else "disabled",
        ).pack(side="left", padx=6)
        ctk.CTkButton(
            ctrl,
            text="Add Product Here",
            image=get_icon("plus", size=(14, 14), variant="white"),
            compound="left",
            width=150,
            command=self._add_product_here,
        ).pack(side="right", padx=10)

    def _reassign_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select Product", "Select a product to transfer first.")
            return
        target_id = self._wh_map.get(self.target_cb.get())
        if not target_id:
            return
        try:
            repo.reassign_product_warehouse(int(sel[0]), target_id)
            self.app.show_toast("Product reassigned to new warehouse.", kind="success")
            self.on_changed()
            self._build()
        except Exception as exc:
            messagebox.showerror("Reassign Failed", str(exc))

    def _add_product_here(self):
        from ui.products_view import ProductFormModal
        def done():
            self.on_changed()
            self._build()
        ProductFormModal(self, self.app, on_saved=done, preset_warehouse_id=self.warehouse["Warehouse_ID"])

    def _open_in_products_page(self):
        wid = self.warehouse["Warehouse_ID"]
        self.destroy()
        self.app.navigate("products", warehouse_filter_id=wid)


class WarehousesView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, focus_warehouse_id: int | None = None):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.focus_warehouse_id = focus_warehouse_id
        self.search_text = ""
        self.audit_warehouse_name = "Cairo Warehouse"
        self.warehouses = []
        self.render()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def render(self):
        self.clear()
        c = get_colors()
        try:
            all_whs = repo.fetch_warehouses()
            warehouses = repo.fetch_warehouses(search=self.search_text)
            if all_whs and not any(w["Warehouse_Name"] == self.audit_warehouse_name for w in all_whs):
                self.audit_warehouse_name = all_whs[0]["Warehouse_Name"]
            unordered = repo.fetch_unordered_products_in_warehouse(self.audit_warehouse_name)
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        self.warehouses = all_whs

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text="  Warehouses Management",
            image=get_icon("warehouses", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            hdr,
            text="Add Warehouse",
            image=get_icon("plus", size=(15, 15), variant="white"),
            compound="left",
            width=145,
            command=lambda: WarehouseFormModal(self, self.app, on_saved=self.render),
        ).pack(side="right")

        total_sqft = sum((w["Total_Square_Feet"] or 0) for w in warehouses)
        total_skus = sum(w["SKU_Count"] for w in warehouses)
        total_rev = sum(w["Total_Revenue"] for w in warehouses)
        avg_density = round(total_sqft / total_skus, 1) if total_skus else 0.0

        create_kpi_row(self, [
            ("Total Facilities", fmt_int(len(warehouses)), "Active distribution hubs", c["accent"], "warehouses"),
            ("Combined Capacity", f"{fmt_int(total_sqft)} sq ft", f"Avg {fmt_int(avg_density)} sq ft / SKU", None, "truck"),
            ("Assigned Catalog SKUs", fmt_int(total_skus), "Products linked across hubs", None, "products"),
            ("Facility Sales Revenue", fmt_currency(total_rev), "From fulfilled Order_Items", c["success"], "dollar"),
        ]).pack(fill="x", pady=(0, 12))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        self.search_entry = ctk.CTkEntry(bar, placeholder_text="Search warehouse name or city...", width=280)
        self.search_entry.insert(0, self.search_text)
        self.search_entry.pack(side="left", padx=(0, 6))
        self.search_entry.bind("<Return>", lambda _e: self._apply_search())
        ctk.CTkButton(
            bar,
            text="Search",
            image=get_icon("search", size=(14, 14), variant="white"),
            compound="left",
            width=92,
            command=self._apply_search,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            bar,
            text="Delete",
            image=get_icon("trash", size=(14, 14), variant="white"),
            compound="left",
            width=90,
            fg_color=c["danger"],
            command=self._delete_selected,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="Edit",
            image=get_icon("edit", size=(14, 14), variant="auto"),
            compound="left",
            width=82,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._edit_selected,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="View Linked Products ",
            image=get_icon("arrow_right", size=(14, 14), variant="white"),
            compound="right",
            width=180,
            command=self._open_linked_products,
        ).pack(side="right")

        wrap, self.tree = create_treeview(
            self,
            [
                ("id", "ID", 55, "center"),
                ("name", "Warehouse Name", 190, "w"),
                ("city", "City", 115, "w"),
                ("sqft", "Total Sq Ft", 105, "e"),
                ("skus", "Assigned SKUs", 105, "center"),
                ("density", "Sq Ft / SKU", 100, "e"),
                ("rev", "Revenue", 115, "e"),
            ],
            height=7,
        )
        wrap.pack(fill="x", pady=(0, 14))
        self._wh_by_id = {}
        for idx, w in enumerate(warehouses):
            self._wh_by_id[w["Warehouse_ID"]] = w
            self.tree.insert(
                "", "end", iid=str(w["Warehouse_ID"]),
                values=(
                    w["Warehouse_ID"], w["Warehouse_Name"], w["City"],
                    fmt_int(w["Total_Square_Feet"] or 0), w["SKU_Count"],
                    fmt_int(w["SqFt_Per_SKU"]), fmt_currency(w["Total_Revenue"]),
                ),
                tags=("odd" if idx % 2 else "even",),
            )
        if self.focus_warehouse_id and self.tree.exists(str(self.focus_warehouse_id)):
            self.tree.selection_set(str(self.focus_warehouse_id))
            self.tree.see(str(self.focus_warehouse_id))
            self.focus_warehouse_id = None
        self.tree.bind("<Double-1>", lambda _e: self._open_linked_products())

        # Embedded SQL Anti-Join Panel: Unordered Products in 'Cairo Warehouse'
        audit_card = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["warning"], corner_radius=12)
        audit_card.pack(fill="x", pady=(0, 10))

        ah = ctk.CTkFrame(audit_card, fg_color="transparent")
        ah.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            ah,
            text=f"  Unordered Stock in '{self.audit_warehouse_name}'",
            image=get_icon("alert", size=(16, 16), variant="amber"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
            text_color=c["warning"],
        ).pack(side="left")

        sql_text = repo.SQL_UNORDERED_WAREHOUSE_PRODUCTS.format(warehouse_name=self.audit_warehouse_name)

        wh_picker = ctk.CTkComboBox(
            ah,
            values=[w["Warehouse_Name"] for w in all_whs] or ["Cairo Warehouse"],
            width=190,
            command=self._change_audit_warehouse,
        )
        wh_picker.set(self.audit_warehouse_name)
        wh_picker.pack(side="right", padx=(6, 6))

        sub_row = ctk.CTkFrame(audit_card, fg_color="transparent")
        sub_row.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkLabel(
            sub_row,
            text=f"Found {len(unordered)} product(s) stocked in '{self.audit_warehouse_name}' with zero rows in Order_Items.",
            font=("Segoe UI", 11), text_color=c["muted"]
        ).pack(side="left")
        ctk.CTkButton(
            sub_row,
            text="Order Selected Now ",
            image=get_icon("new_order", size=(14, 14), variant="white"),
            compound="left",
            width=170,
            height=28,
            command=self._order_selected_unordered,
        ).pack(side="right")

        uw, self.unordered_tree = create_treeview(
            audit_card,
            [
                ("id", "Product_ID", 90, "center"),
                ("name", "Product_Name", 240, "w"),
                ("cat", "Category", 120, "w"),
                ("price", "Unit_Price", 110, "e"),
                ("wh", "Warehouse_Name", 170, "w"),
            ],
            height=5,
        )
        uw.pack(fill="x", padx=12, pady=(0, 12))
        for idx, p in enumerate(unordered):
            self.unordered_tree.insert(
                "", "end", iid=str(p["Product_ID"]),
                values=(p["Product_ID"], p["Product_Name"], p["Category"], fmt_currency(p["Unit_Price"]), p["Warehouse_Name"]),
                tags=("odd" if idx % 2 else "even",),
            )

    def _apply_search(self):
        self.search_text = self.search_entry.get().strip()
        self.render()

    def _change_audit_warehouse(self, wh_name: str):
        self.audit_warehouse_name = wh_name
        self.render()

    def _selected_warehouse(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select Warehouse", "Select a warehouse row first.")
            return None
        return self._wh_by_id.get(int(sel[0]))

    def _edit_selected(self):
        wh = self._selected_warehouse()
        if wh:
            WarehouseFormModal(self, self.app, on_saved=self.render, warehouse=wh)

    def _delete_selected(self):
        wh = self._selected_warehouse()
        if not wh:
            return
        ok, msg, linked = repo.delete_warehouse(wh["Warehouse_ID"])
        if ok:
            self.app.show_toast(msg, kind="success")
            self.render()
        else:
            if linked > 0:
                if messagebox.askyesno("Foreign Key Protection", f"{msg}\n\nOpen linked products to reassign them now?"):
                    WarehouseProductsModal(self, self.app, wh, self.warehouses, on_changed=self.render)
            else:
                messagebox.showerror("Cannot Delete", msg)

    def _open_linked_products(self):
        wh = self._selected_warehouse()
        if wh:
            WarehouseProductsModal(self, self.app, wh, self.warehouses, on_changed=self.render)

    def _order_selected_unordered(self):
        sel = self.unordered_tree.selection()
        if not sel:
            messagebox.showinfo("Select Product", "Select an unordered product first.")
            return
        self.app.navigate("new_order", preset_product_id=int(sel[0]))
