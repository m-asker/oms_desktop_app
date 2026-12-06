import customtkinter as ctk
from db import repository as repo
from ui.icons import get_icon
from ui.theme import get_colors, scrollable_kwargs, fmt_currency, fmt_int, create_kpi_row, create_treeview


class DashboardView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.build_ui()

    def build_ui(self):
        c = get_colors()
        try:
            data = repo.fetch_dashboard_summary()
        except Exception as exc:
            self._render_db_error(str(exc))
            return

        kpis = data["kpis"]
        fulfillment = data["fulfillment"]

        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(
            hdr,
            text="  Operations Dashboard",
            image=get_icon("dashboard", size=(24, 24), variant="blue"),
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

        ctk.CTkButton(
            hdr,
            text="",
            image=get_icon("refresh", size=(15, 15), variant="auto"),
            compound="left",
            width=25,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self.app.refresh_current_view,
        ).pack(side="right")

        # 4 Top KPIs with Icon Badges
        kpi_row = create_kpi_row(self, [
            ("Completed Revenue", fmt_currency(kpis["Completed_Revenue"]),
             f"Active order volume: {fmt_currency(kpis['Active_Order_Volume'])}", c["success"], "dollar"),
            ("Open Fulfillment", fmt_int(kpis["Open_Orders"]),
             f"Out of {fmt_int(kpis['Total_Orders'])} total orders", c["accent"], "orders"),
            ("Active Warehouses", fmt_int(kpis["Warehouse_Count"]),
             f"{fmt_int(kpis['Product_Count'])} catalog SKUs · {fmt_int(kpis['Customer_Count'])} customers", None, "warehouses"),
            ("Reconciliation Flags", fmt_int(kpis["Alert_Count"]),
             "Unpaid, failed, or mismatched orders",
             c["danger"] if kpis["Alert_Count"] > 0 else c["success"], "alert"),
        ])
        kpi_row.pack(fill="x", pady=(0, 14))

        # Two-column middle section: Recent Orders + Reconciliation Alerts
        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.pack(fill="x", pady=(0, 14))
        mid.grid_columnconfigure(0, weight=3)
        mid.grid_columnconfigure(1, weight=2)

        # Left: Recent Orders
        left_card = ctk.CTkFrame(mid, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        lh = ctk.CTkFrame(left_card, fg_color="transparent")
        lh.pack(fill="x", padx=14, pady=(12, 8))
        ctk.CTkLabel(
            lh,
            text="  Recent Orders (double-click to inspect)",
            image=get_icon("orders", size=(16, 16), variant="blue"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            lh,
            text="All Orders ",
            image=get_icon("arrow_right", size=(14, 14), variant="auto"),
            compound="right",
            width=105,
            height=28,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=lambda: self.app.navigate("orders"),
        ).pack(side="right")

        wrap, self.recent_tree = create_treeview(
            left_card,
            [
                ("id", "Order #", 75, "center"),
                ("customer", "Customer", 160, "w"),
                ("date", "Date", 95, "center"),
                ("status", "Status", 95, "center"),
                ("total", "Total", 95, "e"),
                ("recon", "Payment State", 125, "center"),
            ],
            height=8,
        )
        wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        for i, row in enumerate(data["recent_orders"]):
            tag = "alert" if row["Reconciliation"] in ("Amount Mismatch", "Shipped Unpaid", "Payment Failed") else ("odd" if i % 2 else "even")
            self.recent_tree.insert(
                "", "end", iid=str(row["Order_ID"]),
                values=(
                    f"#{row['Order_ID']}", row["Customer_Name"], str(row["Order_Date"]),
                    row["Order_Status"], fmt_currency(row["Total_Amount"]), row["Reconciliation"]
                ),
                tags=(tag,),
            )
        self.recent_tree.bind("<Double-1>", self._open_selected_recent)

        # Right: Reconciliation Alerts
        right_card = ctk.CTkFrame(mid, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        right_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        rh = ctk.CTkFrame(right_card, fg_color="transparent")
        rh.pack(fill="x", padx=14, pady=(12, 8))
        ctk.CTkLabel(
            rh,
            text="  Reconciliation Alerts",
            image=get_icon("alert", size=(16, 16), variant="red"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            rh,
            text="Payments ",
            image=get_icon("arrow_right", size=(14, 14), variant="auto"),
            compound="right",
            width=105,
            height=28,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=lambda: self.app.navigate("payments"),
        ).pack(side="right")

        alerts_box = ctk.CTkFrame(right_card, fg_color="transparent")
        alerts_box.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        if not data["alerts"]:
            ctk.CTkLabel(
                alerts_box,
                text="  All orders are fully reconciled.",
                image=get_icon("check", size=(18, 18), variant="green"),
                compound="left",
                text_color=c["success"],
                font=("Segoe UI", 13, "bold"),
            ).pack(pady=30)
        else:
            for al in data["alerts"][:6]:
                item = ctk.CTkFrame(alerts_box, fg_color=c["surface"], border_width=1, border_color=c["card_border"], corner_radius=8)
                item.pack(fill="x", pady=4)
                top = ctk.CTkFrame(item, fg_color="transparent")
                top.pack(fill="x", padx=10, pady=(6, 2))
                ctk.CTkLabel(top, text=f"Order #{al['Order_ID']} · {al['Customer_Name']}", font=("Segoe UI", 12, "bold")).pack(side="left")
                ctk.CTkLabel(top, text=al["Reconciliation"], font=("Segoe UI", 11, "bold"), text_color=c["danger"]).pack(side="right")

                bot = ctk.CTkFrame(item, fg_color="transparent")
                bot.pack(fill="x", padx=10, pady=(0, 6))
                ctk.CTkLabel(
                    bot,
                    text=f"Order {fmt_currency(al['Total_Amount'])} | Paid {fmt_currency(al['Paid_Completed'])} | Due {fmt_currency(al['Balance_Due'])}",
                    font=("Segoe UI", 11), text_color=c["muted"]
                ).pack(side="left")
                ctk.CTkButton(
                    bot,
                    text="Inspect",
                    image=get_icon("arrow_right", size=(12, 12), variant="white"),
                    compound="right",
                    width=80,
                    height=24,
                    font=("Segoe UI", 11),
                    command=lambda oid=al["Order_ID"]: self.app.open_order_details(oid),
                ).pack(side="right")

        # Bottom two-column section: Warehouse Performance + Cross-City Fulfillment
        bot_grid = ctk.CTkFrame(self, fg_color="transparent")
        bot_grid.pack(fill="x", pady=(0, 8))
        bot_grid.grid_columnconfigure(0, weight=3)
        bot_grid.grid_columnconfigure(1, weight=2)

        wh_card = ctk.CTkFrame(bot_grid, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        wh_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ctk.CTkLabel(
            wh_card,
            text="  Warehouse Revenue Performance",
            image=get_icon("warehouses", size=(16, 16), variant="blue"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 8))

        max_rev = max((w["Total_Revenue"] for w in data["warehouse_perf"]), default=1.0) or 1.0
        for w in data["warehouse_perf"]:
            row_f = ctk.CTkFrame(wh_card, fg_color="transparent")
            row_f.pack(fill="x", padx=14, pady=4)
            lbl_f = ctk.CTkFrame(row_f, fg_color="transparent")
            lbl_f.pack(fill="x")
            ctk.CTkLabel(lbl_f, text=f"{w['Warehouse_Name']} ({w['City']}) · {w['SKU_Count']} SKUs",
                         font=("Segoe UI", 12, "bold")).pack(side="left")
            ctk.CTkLabel(lbl_f, text=fmt_currency(w["Total_Revenue"]), font=("Segoe UI", 12, "bold"),
                         text_color=c["accent"]).pack(side="right")
            bar = ctk.CTkProgressBar(row_f, height=10)
            bar.pack(fill="x", pady=(3, 4))
            bar.set(min(1.0, w["Total_Revenue"] / max_rev))
        ctk.CTkLabel(wh_card, text="", height=4).pack()

        ful_card = ctk.CTkFrame(bot_grid, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=12)
        ful_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ctk.CTkLabel(
            ful_card,
            text="  Cross-City Fulfillment Routing",
            image=get_icon("truck", size=(16, 16), variant="green"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 8))

        total_lines = fulfillment.get("Total_Lines") or 0
        same_lines = fulfillment.get("Same_City_Lines") or 0
        inter_lines = fulfillment.get("Inter_City_Lines") or 0
        same_pct = (same_lines / total_lines) if total_lines else 0.0
        inter_pct = (inter_lines / total_lines) if total_lines else 0.0

        ctk.CTkLabel(ful_card, text=f"Same-City Lines: {same_lines} ({same_pct * 100:.1f}%)",
                     font=("Segoe UI", 12, "bold"), text_color=c["success"]).pack(anchor="w", padx=14, pady=(4, 2))
        b1 = ctk.CTkProgressBar(ful_card, height=12, progress_color=c["success"])
        b1.pack(fill="x", padx=14, pady=(0, 12))
        b1.set(same_pct)

        ctk.CTkLabel(ful_card, text=f"Inter-City Lines: {inter_lines} ({inter_pct * 100:.1f}%)",
                     font=("Segoe UI", 12, "bold"), text_color=c["warning"]).pack(anchor="w", padx=14, pady=(4, 2))
        b2 = ctk.CTkProgressBar(ful_card, height=12, progress_color=c["warning"])
        b2.pack(fill="x", padx=14, pady=(0, 12))
        b2.set(inter_pct)

        ctk.CTkLabel(
            ful_card,
            text="Compares Customers.City against Warehouses.City across all Order_Items.",
            font=("Segoe UI", 11), text_color=c["muted"], wraplength=280, justify="left"
        ).pack(anchor="w", padx=14, pady=(2, 12))

    def _open_selected_recent(self, _event=None):
        sel = self.recent_tree.selection()
        if sel:
            self.app.open_order_details(int(sel[0]))

    def _render_db_error(self, msg: str):
        c = get_colors()
        box = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["danger"], corner_radius=12)
        box.pack(fill="x", pady=20)
        ctk.CTkLabel(
            box,
            text="  SQL Server Connection Needed",
            image=get_icon("alert", size=(20, 20), variant="red"),
            compound="left",
            font=("Segoe UI", 18, "bold"),
            text_color=c["danger"],
        ).pack(anchor="w", padx=18, pady=(16, 6))
        ctk.CTkLabel(box, text=msg, font=("Consolas", 11), wraplength=760, justify="left").pack(anchor="w", padx=18, pady=(0, 12))
        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack(anchor="w", padx=18, pady=(0, 16))
        ctk.CTkButton(
            btns,
            text="Open DB Settings",
            image=get_icon("database", size=(15, 15), variant="white"),
            compound="left",
            command=self.app.open_db_settings,
        ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            btns,
            text="Retry",
            image=get_icon("refresh", size=(15, 15), variant="auto"),
            compound="left",
            fg_color="transparent",
            border_width=1,
            command=self.app.refresh_current_view,
        ).pack(side="left")
