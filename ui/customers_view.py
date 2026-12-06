from datetime import date
import customtkinter as ctk
from tkinter import messagebox
from db import repository as repo
from ui.icons import get_icon
from ui.theme import (
    get_colors, scrollable_kwargs, fmt_currency, fmt_int, create_kpi_row,
    create_treeview, copy_to_clipboard, show_sql_popup,
)


class CustomerFormModal(ctk.CTkToplevel):
    def __init__(self, parent, app, on_saved, customer: dict | None = None):
        super().__init__(parent)
        self.app = app
        self.on_saved = on_saved
        self.customer = customer
        self.title("Edit Customer" if customer else "Add Customer")
        self.geometry("430x380")
        self.transient(parent)
        self.grab_set()

        ctk.CTkLabel(
            self,
            text="  Edit Customer" if customer else "  Add Customer",
            image=get_icon("customers", size=(18, 18), variant="blue"),
            compound="left",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w", padx=20, pady=(14, 6))

        ctk.CTkLabel(self, text="Full Name:").pack(anchor="w", padx=20, pady=(4, 2))
        self.name_entry = ctk.CTkEntry(self)
        self.name_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Email (Unique):").pack(anchor="w", padx=20, pady=(4, 2))
        self.email_entry = ctk.CTkEntry(self)
        self.email_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="City:").pack(anchor="w", padx=20, pady=(4, 2))
        self.city_entry = ctk.CTkEntry(self, placeholder_text="Cairo, Alexandria, Giza...")
        self.city_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Registration Date (YYYY-MM-DD):").pack(anchor="w", padx=20, pady=(4, 2))
        self.reg_entry = ctk.CTkEntry(self)
        self.reg_entry.pack(fill="x", padx=20, pady=(0, 12))

        if customer:
            self.name_entry.insert(0, customer["Full_Name"])
            self.email_entry.insert(0, customer["Email"])
            self.city_entry.insert(0, customer["City"] or "")
            self.reg_entry.insert(0, str(customer["Registration_Date"]))
        else:
            self.reg_entry.insert(0, date.today().isoformat())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=8)
        ctk.CTkButton(
            btns,
            text="Save Customer",
            image=get_icon("check", size=(15, 15), variant="white"),
            compound="left",
            command=self._save,
        ).pack(side="left")
        ctk.CTkButton(btns, text="Cancel", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _save(self):
        name = self.name_entry.get().strip()
        email = self.email_entry.get().strip()
        city = self.city_entry.get().strip()
        reg = self.reg_entry.get().strip() or date.today().isoformat()
        if not name or not email:
            messagebox.showwarning("Required Fields", "Full Name and Email are required.")
            return
        try:
            if self.customer:
                repo.update_customer(self.customer["Customer_ID"], name, email, city, reg)
                self.app.show_toast(f"Customer '{name}' updated.", kind="success")
                self.on_saved(self.customer["Customer_ID"])
            else:
                new_id = repo.create_customer(name, email, city, reg)
                self.app.show_toast(f"Customer '{name}' created.", kind="success")
                self.on_saved(new_id)
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Database Error (check unique Email)", str(exc))


class CustomerOrdersModal(ctk.CTkToplevel):
    def __init__(self, parent, app, customer: dict, on_updated):
        super().__init__(parent)
        self.app = app
        self.customer = customer
        self.on_updated = on_updated
        self.title(f"Customer Orders · {customer['Full_Name']}")
        self.geometry("830x500")
        self.transient(parent)
        self.grab_set()
        self._build()

    def _build(self):
        for w in self.winfo_children():
            w.destroy()
        c = get_colors()
        orders = repo.fetch_orders(customer_id=self.customer["Customer_ID"])

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=18, pady=(16, 6))
        ctk.CTkLabel(
            hdr,
            text=f"  {self.customer['Full_Name']} (#{self.customer['Customer_ID']})",
            image=get_icon("customers", size=(20, 20), variant="blue"),
            compound="left",
            font=("Segoe UI", 18, "bold"),
        ).pack(side="left")

        ctk.CTkButton(
            hdr,
            text="New Order",
            image=get_icon("plus", size=(14, 14), variant="white"),
            compound="left",
            width=118,
            command=self._new_order_for_customer,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            hdr,
            text="Edit Customer",
            image=get_icon("edit", size=(14, 14), variant="auto"),
            compound="left",
            width=128,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._edit_customer,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            hdr,
            text="Filter in Orders",
            image=get_icon("filter", size=(14, 14), variant="auto"),
            compound="left",
            width=135,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._filter_in_orders,
        ).pack(side="right")

        ctk.CTkLabel(
            self,
            text=f"{self.customer['Email']}  ·  City: {self.customer['City'] or 'N/A'}  ·  Registered: {self.customer['Registration_Date']}",
            font=("Segoe UI", 11), text_color=c["muted"]
        ).pack(anchor="w", padx=18, pady=(0, 10))

        create_kpi_row(self, [
            ("Total Orders", fmt_int(len(orders)), "All statuses", c["accent"], "orders"),
            ("Lifetime Spend", fmt_currency(self.customer["Lifetime_Spend"]), "Active orders total", c["success"], "dollar"),
            ("Average Order Value", fmt_currency(self.customer["AOV"]), "Per order average", None, "award"),
        ]).pack(fill="x", padx=18, pady=(0, 10))

        wrap, self.tree = create_treeview(
            self,
            [
                ("id", "Order #", 80, "center"),
                ("date", "Date", 100, "center"),
                ("items", "Lines / Qty", 95, "center"),
                ("status", "Status", 105, "center"),
                ("total", "Total", 105, "e"),
                ("paid", "Paid", 100, "e"),
                ("recon", "Reconciliation", 130, "center"),
            ],
            height=9,
        )
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        for idx, o in enumerate(orders):
            self.tree.insert(
                "", "end", iid=str(o["Order_ID"]),
                values=(
                    f"#{o['Order_ID']}", str(o["Order_Date"]), f"{o['Item_Lines']} / {o['Total_Qty']}",
                    o["Order_Status"], fmt_currency(o["Total_Amount"]), fmt_currency(o["Paid_Completed"]), o["Reconciliation"]
                ),
                tags=("odd" if idx % 2 else "even",),
            )
        self.tree.bind("<Double-1>", lambda _e: self._inspect_selected())

        bot = ctk.CTkFrame(self, fg_color="transparent")
        bot.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkButton(
            bot,
            text="Inspect Selected Order ",
            image=get_icon("arrow_right", size=(14, 14), variant="white"),
            compound="right",
            command=self._inspect_selected,
        ).pack(side="left")
        ctk.CTkButton(bot, text="Close", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _inspect_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select Order", "Select an order from the list first.")
            return
        oid = int(sel[0])
        self.destroy()
        self.app.open_order_details(oid)

    def _new_order_for_customer(self):
        cid = self.customer["Customer_ID"]
        self.destroy()
        self.app.navigate("new_order", preset_customer_id=cid)

    def _filter_in_orders(self):
        cid = self.customer["Customer_ID"]
        self.destroy()
        self.app.navigate("orders", customer_filter_id=cid)

    def _edit_customer(self):
        def done(_cid=None):
            refreshed = repo.fetch_customers()
            for r in refreshed:
                if r["Customer_ID"] == self.customer["Customer_ID"]:
                    self.customer = r
                    break
            self.on_updated()
            self._build()
        CustomerFormModal(self, self.app, on_saved=done, customer=self.customer)


class CustomersView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.search_text = ""
        self.city_filter = "All"
        self.top_n = 5
        self.render()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def render(self):
        self.clear()
        c = get_colors()
        try:
            all_custs = repo.fetch_customers()
            cities = ["All"] + repo.fetch_customer_cities()
            customers = repo.fetch_customers(search=self.search_text, city=self.city_filter)
            top_custs = repo.fetch_top_customers_completed(self.top_n)
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text="  Customers Directory",
            image=get_icon("customers", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            hdr,
            text="Add Customer",
            image=get_icon("plus", size=(15, 15), variant="white"),
            compound="left",
            width=140,
            command=lambda: CustomerFormModal(self, self.app, on_saved=lambda _cid=None: self.render()),
        ).pack(side="right")

        total_spend = sum(cu["Lifetime_Spend"] for cu in customers)
        avg_spend = total_spend / len(customers) if customers else 0.0
        top_c = max(customers, key=lambda x: x["Lifetime_Spend"], default=None)

        create_kpi_row(self, [
            ("Customers in View", fmt_int(len(customers)), f"Out of {len(all_custs)} total accounts", c["accent"], "customers"),
            ("Combined Lifetime Spend", fmt_currency(total_spend), "Active orders across view", c["success"], "dollar"),
            ("Avg Spend / Customer", fmt_currency(avg_spend), "Mean customer value", None, "orders"),
            ("Top Customer", top_c["Full_Name"] if top_c else "N/A",
             fmt_currency(top_c["Lifetime_Spend"]) if top_c else "$0.00", None, "award"),
        ]).pack(fill="x", pady=(0, 12))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        self.search_entry = ctk.CTkEntry(bar, placeholder_text="Search name, email, city, ID...", width=250)
        self.search_entry.insert(0, self.search_text)
        self.search_entry.pack(side="left", padx=(0, 6))
        self.search_entry.bind("<Return>", lambda _e: self._apply_filters())

        self.city_cb = ctk.CTkComboBox(bar, values=cities, width=135, command=lambda _: self._apply_filters())
        self.city_cb.set(self.city_filter if self.city_filter in cities else "All")
        self.city_cb.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            bar,
            text="Filter",
            image=get_icon("filter", size=(14, 14), variant="white"),
            compound="left",
            width=82,
            command=self._apply_filters,
        ).pack(side="left")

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
            text="Edit Customer",
            image=get_icon("edit", size=(14, 14), variant="auto"),
            compound="left",
            width=128,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._edit_selected,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="View Customer Orders ",
            image=get_icon("arrow_right", size=(14, 14), variant="white"),
            compound="right",
            width=185,
            command=self._open_orders_modal,
        ).pack(side="right")

        wrap, self.tree = create_treeview(
            self,
            [
                ("id", "ID", 55, "center"),
                ("name", "Full Name", 180, "w"),
                ("email", "Email", 215, "w"),
                ("city", "City", 110, "w"),
                ("reg", "Registered", 100, "center"),
                ("orders", "Orders", 75, "center"),
                ("spend", "Lifetime Spend", 115, "e"),
            ],
            height=8,
        )
        wrap.pack(fill="x", pady=(0, 14))
        self._cust_by_id = {}
        for idx, cu in enumerate(customers):
            self._cust_by_id[cu["Customer_ID"]] = cu
            self.tree.insert(
                "", "end", iid=str(cu["Customer_ID"]),
                values=(
                    cu["Customer_ID"], cu["Full_Name"], cu["Email"], cu["City"] or "-",
                    str(cu["Registration_Date"]), cu["Order_Count"], fmt_currency(cu["Lifetime_Spend"]),
                ),
                tags=("odd" if idx % 2 else "even",),
            )
        self.tree.bind("<Double-1>", lambda _e: self._open_orders_modal())

        # Embedded SQL Leaderboard: Top 5 Customers by Completed Order Expenditure
        lb_card = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["success"], corner_radius=12)
        lb_card.pack(fill="x", pady=(0, 10))

        lh = ctk.CTkFrame(lb_card, fg_color="transparent")
        lh.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            lh,
            text=f"  Top {self.top_n} Customers by Completed Order Expenditure",
            image=get_icon("award", size=(16, 16), variant="green"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
            text_color=c["success"],
        ).pack(side="left")

        sql_text = repo.SQL_TOP_CUSTOMERS_COMPLETED.format(top_n=self.top_n)

        top_cb = ctk.CTkComboBox(lh, values=["Top 3", "Top 5", "Top 10"], width=95, command=self._change_top_n)
        top_cb.set(f"Top {self.top_n}")
        top_cb.pack(side="right", padx=(6, 6))

        tw, self.top_tree = create_treeview(
            lb_card,
            [
                ("rank", "Rank", 60, "center"),
                ("name", "Full_Name", 190, "w"),
                ("email", "Email", 210, "w"),
                ("city", "City", 110, "w"),
                ("orders", "Completed Orders", 130, "center"),
                ("exp", "Total_Expenditure", 140, "e"),
            ],
            height=5,
        )
        tw.pack(fill="x", padx=12, pady=(0, 12))
        for idx, tc in enumerate(top_custs, start=1):
            self.top_tree.insert(
                "", "end", iid=str(tc["Customer_ID"]),
                values=(
                    f"#{idx}", tc["Full_Name"], tc["Email"], tc["City"] or "-",
                    tc["Completed_Orders"], fmt_currency(tc["Total_Expenditure"]),
                ),
                tags=("odd" if idx % 2 else "even",),
            )
        self.top_tree.bind("<Double-1>", self._open_orders_from_top)

    def _apply_filters(self):
        self.search_text = self.search_entry.get().strip()
        self.city_filter = self.city_cb.get()
        self.render()

    def _change_top_n(self, val: str):
        self.top_n = int(val.replace("Top", "").strip())
        self.render()

    def _selected_customer(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select Customer", "Select a customer row first.")
            return None
        return self._cust_by_id.get(int(sel[0]))

    def _edit_selected(self):
        cu = self._selected_customer()
        if cu:
            CustomerFormModal(self, self.app, on_saved=lambda _cid=None: self.render(), customer=cu)

    def _delete_selected(self):
        cu = self._selected_customer()
        if not cu:
            return
        ok, msg = repo.delete_customer(cu["Customer_ID"])
        if ok:
            self.app.show_toast(msg, kind="success")
            self.render()
        else:
            messagebox.showerror("Foreign Key Protection", msg)

    def _open_orders_modal(self):
        cu = self._selected_customer()
        if cu:
            CustomerOrdersModal(self, self.app, cu, on_updated=self.render)

    def _open_orders_from_top(self, _event=None):
        sel = self.top_tree.selection()
        if not sel:
            return
        cid = int(sel[0])
        all_c = repo.fetch_customers()
        cu = next((x for x in all_c if x["Customer_ID"] == cid), None)
        if cu:
            CustomerOrdersModal(self, self.app, cu, on_updated=self.render)
