import customtkinter as ctk
from tkinter import messagebox
from db import repository as repo
from ui.icons import get_icon
from ui.theme import (
    get_colors, scrollable_kwargs, fmt_currency, fmt_int, create_kpi_row,
    create_treeview, copy_to_clipboard, show_sql_popup,
)

ORDER_STATUSES = ["All", "Pending", "Processing", "Shipped", "Delivered", "Cancelled"]


class OrdersView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, selected_order_id: int | None = None, customer_filter_id: int | None = None):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.selected_order_id = selected_order_id
        self.customer_filter_id = customer_filter_id
        self.status_filter = "All"
        self.search_text = ""
        self.orders_cache = []
        self.render()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def render(self):
        self.clear()
        if self.selected_order_id is not None:
            self._render_order_details_subpage(self.selected_order_id)
        else:
            self._render_orders_list()

    def _render_orders_list(self):
        c = get_colors()
        try:
            all_orders = repo.fetch_orders(customer_id=self.customer_filter_id)
            orders = repo.fetch_orders(
                status_filter=self.status_filter,
                search=self.search_text,
                customer_id=self.customer_filter_id,
            )
            ra_rows = repo.fetch_ra_customers_join_orders()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        self.orders_cache = orders

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        title = "  Orders Management"
        if self.customer_filter_id is not None:
            title += f" (Customer #{self.customer_filter_id})"
        ctk.CTkLabel(
            hdr,
            text=title,
            image=get_icon("orders", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        ctk.CTkButton(
            hdr,
            text="New Order",
            image=get_icon("plus", size=(15, 15), variant="white"),
            compound="left",
            width=125,
            command=lambda: self.app.navigate("new_order"),
        ).pack(side="right", padx=(8, 0))
        if self.customer_filter_id is not None:
            ctk.CTkButton(
                hdr,
                text="Clear Customer Filter",
                width=155,
                fg_color="transparent",
                border_width=1,
                command=self._clear_customer_filter,
            ).pack(side="right", padx=(8, 0))

        active_val = sum(o["Total_Amount"] for o in orders if o["Order_Status"] != "Cancelled")
        non_cancel = [o for o in orders if o["Order_Status"] != "Cancelled"]
        aov = active_val / len(non_cancel) if non_cancel else 0.0
        flagged = sum(1 for o in orders if o["Reconciliation"] in ("Amount Mismatch", "Shipped Unpaid", "Payment Failed", "Unpaid"))

        create_kpi_row(self, [
            ("Number Of Orders", fmt_int(len(orders)), f"Total scope: {len(all_orders)} orders", c["accent"], "orders"),
            ("Active Order Value", fmt_currency(active_val), "Excludes cancelled orders", c["success"], "dollar"),
            ("Average Order Value", fmt_currency(aov), "Across active orders in view", None, "award"),
            ("Reconciliation Flags", fmt_int(flagged), "Unpaid, failed, or mismatched",
             c["danger"] if flagged else c["success"], "alert"),
        ]).pack(fill="x", pady=(0, 10))

        # Status Pipeline Pills
        pipe = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=10)
        pipe.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(pipe, text="Order Status Pipeline:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=12, pady=8)

        counts = {s: 0 for s in ORDER_STATUSES}
        counts["All"] = len(all_orders)
        for o in all_orders:
            if o["Order_Status"] in counts:
                counts[o["Order_Status"]] += 1

        for st in ORDER_STATUSES:
            active = (st == self.status_filter)
            ctk.CTkButton(
                pipe,
                text=f"{st} ({counts[st]})",
                height=28,
                width=96,
                fg_color=c["accent"] if active else "transparent",
                border_width=0 if active else 1,
                border_color=c["card_border"],
                text_color="#ffffff" if active else c["text"],
                command=lambda s=st: self._set_status_filter(s),
            ).pack(side="left", padx=4, pady=6)

        # Toolbar
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        self.search_entry = ctk.CTkEntry(bar, placeholder_text="Search Order #, Customer Name, or City...", width=320)
        self.search_entry.insert(0, self.search_text)
        self.search_entry.pack(side="left", padx=(0, 8))
        self.search_entry.bind("<Return>", lambda _e: self._apply_search())

        ctk.CTkButton(
            bar,
            text="Search",
            image=get_icon("search", size=(14, 14), variant="white"),
            compound="left",
            width=92,
            command=self._apply_search,
        ).pack(side="left", padx=(0, 6))
        if self.search_text:
            ctk.CTkButton(bar, text="Reset", width=70, fg_color="transparent", border_width=1,
                          command=self._reset_search).pack(side="left")

        ctk.CTkButton(
            bar,
            text="Open Order Details ",
            image=get_icon("arrow_right", size=(15, 15), variant="white"),
            compound="right",
            width=165,
            command=self._open_selected_order,
        ).pack(side="right")

        wrap, self.orders_tree = create_treeview(
            self,
            [
                ("id", "Order #", 80, "center"),
                ("customer", "Customer", 180, "w"),
                ("city", "City", 110, "w"),
                ("date", "Order Date", 100, "center"),
                ("items", "Lines / Qty", 95, "center"),
                ("status", "Status", 105, "center"),
                ("total", "Order Total", 105, "e"),
                ("paid", "Paid", 100, "e"),
                ("recon", "Reconciliation", 130, "center"),
            ],
            height=10,
        )
        wrap.pack(fill="x", pady=(0, 14))
        for idx, o in enumerate(orders):
            tag = "alert" if o["Reconciliation"] in ("Amount Mismatch", "Shipped Unpaid", "Payment Failed") else ("odd" if idx % 2 else "even")
            self.orders_tree.insert(
                "", "end", iid=str(o["Order_ID"]),
                values=(
                    f"#{o['Order_ID']}", o["Customer_Name"], o["Customer_City"] or "-",
                    str(o["Order_Date"]), f"{o['Item_Lines']} / {o['Total_Qty']}",
                    o["Order_Status"], fmt_currency(o["Total_Amount"]),
                    fmt_currency(o["Paid_Completed"]), o["Reconciliation"],
                ),
                tags=(tag,),
            )
        self.orders_tree.bind("<Double-1>", lambda _e: self._open_selected_order())

        # Embedded Relational Algebra Projection Panel
        ra_card = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["accent"], corner_radius=12)
        ra_card.pack(fill="x", pady=(0, 10))

        rah = ctk.CTkFrame(ra_card, fg_color="transparent")
        rah.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            rah,
            text="  Relational Algebra Projection:  π_(Full_Name, Order_ID, Total_Amount)(Customers ⋈ Orders)",
            image=get_icon("code", size=(16, 16), variant="blue"),
            compound="left",
            font=("Consolas", 13, "bold"),
            text_color=c["accent"],
        ).pack(side="left")

        ra_wrap, self.ra_tree = create_treeview(
            ra_card,
            [
                ("full_name", "Full_Name", 260, "w"),
                ("order_id", "Order_ID", 130, "center"),
                ("total", "Total_Amount", 160, "e"),
            ],
            height=6,
        )
        ra_wrap.pack(fill="x", padx=12, pady=(0, 12))
        for idx, r in enumerate(ra_rows):
            self.ra_tree.insert(
                "", "end", iid=str(r["Order_ID"]),
                values=(r["Full_Name"], r["Order_ID"], fmt_currency(r["Total_Amount"])),
                tags=("odd" if idx % 2 else "even",),
            )
        self.ra_tree.bind("<Double-1>", self._open_from_ra_tree)

    def _set_status_filter(self, status: str):
        self.status_filter = status
        self.render()

    def _apply_search(self):
        self.search_text = self.search_entry.get().strip()
        self.render()

    def _reset_search(self):
        self.search_text = ""
        self.render()

    def _clear_customer_filter(self):
        self.customer_filter_id = None
        self.render()

    def _open_selected_order(self):
        sel = self.orders_tree.selection()
        if not sel:
            messagebox.showwarning("Select Order", "Select an order from the table first.")
            return
        self.selected_order_id = int(sel[0])
        self.render()

    def _open_from_ra_tree(self, _event=None):
        sel = self.ra_tree.selection()
        if sel:
            self.selected_order_id = int(sel[0])
            self.render()

    # ------------------------------------------------------------------
    # ORDER DETAILS SUB-PAGE
    # ------------------------------------------------------------------
    def _render_order_details_subpage(self, order_id: int):
        c = get_colors()
        try:
            detail = repo.fetch_order_detail(order_id)
            all_ids = [o["Order_ID"] for o in repo.fetch_orders()]
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        if not detail:
            messagebox.showerror("Not Found", f"Order #{order_id} was not found.")
            self.selected_order_id = None
            self.render()
            return

        o = detail["order"]
        items = detail["items"]
        payments = detail["payments"]

        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", pady=(0, 10))
        ctk.CTkButton(
            nav,
            text=" Back to Orders",
            image=get_icon("arrow_left", size=(15, 15), variant="auto"),
            compound="left",
            width=140,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._back_to_list,
        ).pack(side="left")
        ctk.CTkLabel(nav, text=f"Orders  /  Order #{o['Order_ID']}", font=("Segoe UI", 20, "bold")).pack(side="left", padx=14)

        if order_id in all_ids:
            idx = all_ids.index(order_id)
            if idx + 1 < len(all_ids):
                ctk.CTkButton(
                    nav,
                    text="Older ",
                    image=get_icon("arrow_right", size=(14, 14), variant="auto"),
                    compound="right",
                    width=90,
                    fg_color="transparent",
                    border_width=1,
                    border_color=c["card_border"],
                    text_color=c["text"],
                    command=lambda oid=all_ids[idx + 1]: self._step_order(oid),
                ).pack(side="right", padx=(6, 0))
            if idx - 1 >= 0:
                ctk.CTkButton(
                    nav,
                    text=" Newer",
                    image=get_icon("arrow_left", size=(14, 14), variant="auto"),
                    compound="left",
                    width=90,
                    fg_color="transparent",
                    border_width=1,
                    border_color=c["card_border"],
                    text_color=c["text"],
                    command=lambda oid=all_ids[idx - 1]: self._step_order(oid),
                ).pack(side="right")

        strip = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        strip.pack(fill="x", pady=(0, 12))

        left_info = ctk.CTkFrame(strip, fg_color="transparent")
        left_info.pack(side="left", padx=14, pady=12)
        ctk.CTkLabel(
            left_info,
            text=f"  Customer: {o['Customer_Name']} (#{o['Customer_ID']})",
            image=get_icon("customers", size=(16, 16), variant="blue"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            left_info,
            text=f"{o['Customer_Email']}  ·  City: {o['Customer_City'] or 'N/A'}  ·  Order Date: {o['Order_Date']}",
            font=("Segoe UI", 11), text_color=c["muted"]
        ).pack(anchor="w", padx=(24, 0))

        right_ctrl = ctk.CTkFrame(strip, fg_color="transparent")
        right_ctrl.pack(side="right", padx=14, pady=12)
        ctk.CTkLabel(right_ctrl, text="Status:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=(0, 6))
        self.detail_status_cb = ctk.CTkComboBox(
            right_ctrl, values=["Pending", "Processing", "Shipped", "Delivered", "Cancelled"], width=130
        )
        self.detail_status_cb.set(o["Order_Status"])
        self.detail_status_cb.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            right_ctrl,
            text="Save Status",
            image=get_icon("check", size=(14, 14), variant="white"),
            compound="left",
            width=115,
            command=lambda: self._save_order_status(o["Order_ID"]),
        ).pack(side="left")

        create_kpi_row(self, [
            ("Order Total", fmt_currency(o["Total_Amount"]), f"{len(items)} line item(s)", c["accent"], "orders"),
            ("Paid (Completed)", fmt_currency(o["Paid_Completed"]), f"{len(payments)} payment record(s)", c["success"], "payments"),
            ("Balance Due", fmt_currency(o["Balance_Due"]), f"Status: {o['Reconciliation']}",
             c["danger"] if o["Balance_Due"] > 0 else c["success"], "alert"),
            ("Fulfillment Routing", f"{o['Same_City_Lines']} Same / {o['Inter_City_Lines']} Inter",
             f"Customer City: {o['Customer_City'] or 'N/A'}", None, "truck"),
        ]).pack(fill="x", pady=(0, 14))

        items_card = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        items_card.pack(fill="x", pady=(0, 14))
        ih = ctk.CTkFrame(items_card, fg_color="transparent")
        ih.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            ih,
            text="  Order Line Items (Historical Purchase Price Snapshot)",
            image=get_icon("products", size=(16, 16), variant="blue"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            ih,
            text="Go to Selected Product ",
            image=get_icon("arrow_right", size=(14, 14), variant="auto"),
            compound="right",
            width=185,
            height=28,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._jump_to_item_product,
        ).pack(side="right")

        iw, self.items_tree = create_treeview(
            items_card,
            [
                ("item_id", "Item #", 65, "center"),
                ("product", "Product", 200, "w"),
                ("warehouse", "Fulfillment Warehouse", 170, "w"),
                ("route", "Routing", 95, "center"),
                ("qty", "Qty", 55, "center"),
                ("locked", "Price @ Purchase", 125, "e"),
                ("catalog", "Current Catalog", 120, "e"),
                ("line_total", "Line Total", 105, "e"),
            ],
            height=6,
        )
        iw.pack(fill="x", padx=12, pady=(0, 12))
        self._detail_items_map = {}
        for idx, it in enumerate(items):
            self._detail_items_map[str(it["Item_ID"])] = it
            cat_text = fmt_currency(it["Current_Catalog_Price"])
            if it["Price_Changed"]:
                cat_text += " (Changed)"
            self.items_tree.insert(
                "", "end", iid=str(it["Item_ID"]),
                values=(
                    it["Item_ID"], it["Product_Name"],
                    f"{it['Warehouse_Name']} ({it['Warehouse_City']})",
                    it["Fulfillment"], it["Quantity"],
                    fmt_currency(it["Unit_Price_At_Purchase"]),
                    cat_text, fmt_currency(it["Line_Total"]),
                ),
                tags=("odd" if idx % 2 else "even",),
            )

        pay_card = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        pay_card.pack(fill="x", pady=(0, 10))
        ph = ctk.CTkFrame(pay_card, fg_color="transparent")
        ph.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            ph,
            text="  Linked Payments",
            image=get_icon("payments", size=(16, 16), variant="green"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            ph,
            text="Record Payment",
            image=get_icon("plus", size=(14, 14), variant="white"),
            compound="left",
            width=150,
            height=28,
            command=lambda: self._open_quick_payment(o),
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            ph,
            text="Mark Completed",
            image=get_icon("check", size=(14, 14), variant="white"),
            compound="left",
            width=145,
            height=28,
            fg_color=c["success"],
            command=self._mark_selected_payment_completed,
        ).pack(side="right")

        pw, self.pay_tree = create_treeview(
            pay_card,
            [
                ("pid", "Payment #", 90, "center"),
                ("date", "Payment Date", 155, "center"),
                ("method", "Method", 125, "center"),
                ("status", "Status", 105, "center"),
                ("amount", "Amount", 110, "e"),
                ("ref", "Transaction Ref", 180, "w"),
            ],
            height=5,
        )
        pw.pack(fill="x", padx=12, pady=(0, 12))
        for idx, p in enumerate(payments):
            dt_str = str(p["Payment_Date"])[:19] if p["Payment_Date"] else "-"
            tag = "alert" if p["Payment_Status"] in ("Failed", "Pending") else ("odd" if idx % 2 else "even")
            self.pay_tree.insert(
                "", "end", iid=str(p["Payment_ID"]),
                values=(
                    f"#{p['Payment_ID']}", dt_str, p["Payment_Method"],
                    p["Payment_Status"], fmt_currency(p["Total_Amount"]), p["Transaction_Reference"] or "-",
                ),
                tags=(tag,),
            )

    def _back_to_list(self):
        self.selected_order_id = None
        self.render()

    def _step_order(self, order_id: int):
        self.selected_order_id = order_id
        self.render()

    def _save_order_status(self, order_id: int):
        new_st = self.detail_status_cb.get()
        try:
            repo.update_order_status(order_id, new_st)
            self.app.show_toast(f"Order #{order_id} status updated to {new_st}.", kind="success")
            self.render()
        except Exception as exc:
            messagebox.showerror("Update Failed", str(exc))

    def _jump_to_item_product(self):
        sel = self.items_tree.selection()
        if not sel:
            messagebox.showinfo("Select Line Item", "Select an order line item first.")
            return
        item = self._detail_items_map.get(sel[0])
        if item:
            self.app.navigate("products", focus_product_id=item["Product_ID"])

    def _mark_selected_payment_completed(self):
        sel = self.pay_tree.selection()
        if not sel:
            messagebox.showwarning("Select Payment", "Select a payment row first.")
            return
        pid = int(sel[0])
        try:
            repo.update_payment_status(pid, "Completed")
            self.app.show_toast(f"Payment #{pid} marked Completed.", kind="success")
            self.render()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))

    def _open_quick_payment(self, order: dict):
        from ui.payments_view import RecordPaymentModal
        RecordPaymentModal(
            self, self.app, on_saved=self.render,
            preset_order_id=order["Order_ID"],
            preset_amount=order["Balance_Due"] if order["Balance_Due"] > 0 else order["Total_Amount"],
        )
