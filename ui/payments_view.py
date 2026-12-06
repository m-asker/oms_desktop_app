import customtkinter as ctk
from tkinter import messagebox
from db import repository as repo
from ui.icons import get_icon
from ui.theme import get_colors, scrollable_kwargs, fmt_currency, fmt_int, create_kpi_row, create_treeview


class RecordPaymentModal(ctk.CTkToplevel):
    def __init__(self, parent, app, on_saved, preset_order_id: int | None = None, preset_amount: float | None = None):
        super().__init__(parent)
        self.app = app
        self.on_saved = on_saved
        self.title("Record Payment")
        self.geometry("450x410")
        self.transient(parent)
        self.grab_set()

        orders = repo.fetch_orders()
        self._order_map = {
            f"#{o['Order_ID']} · {o['Customer_Name']} (Due: {fmt_currency(o['Balance_Due'])})": o
            for o in orders
        }

        ctk.CTkLabel(
            self,
            text="  Record Payment",
            image=get_icon("payments", size=(18, 18), variant="green"),
            compound="left",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w", padx=20, pady=(14, 6))

        ctk.CTkLabel(self, text="Order:").pack(anchor="w", padx=20, pady=(4, 2))
        self.order_cb = ctk.CTkComboBox(self, values=list(self._order_map.keys()), command=self._on_order_pick)
        self.order_cb.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Payment Method:").pack(anchor="w", padx=20, pady=(4, 2))
        self.method_cb = ctk.CTkComboBox(self, values=["Credit Card", "Bank Transfer", "InstaPay", "Cash on Delivery"])
        self.method_cb.set("Credit Card")
        self.method_cb.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Payment Status:").pack(anchor="w", padx=20, pady=(4, 2))
        self.status_cb = ctk.CTkComboBox(self, values=["Completed", "Pending", "Failed", "Refunded"])
        self.status_cb.set("Completed")
        self.status_cb.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Total Amount ($):").pack(anchor="w", padx=20, pady=(4, 2))
        self.amount_entry = ctk.CTkEntry(self)
        self.amount_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Transaction Reference:").pack(anchor="w", padx=20, pady=(4, 2))
        self.ref_entry = ctk.CTkEntry(self, placeholder_text="e.g., TXN-20261205-555")
        self.ref_entry.pack(fill="x", padx=20, pady=(0, 12))

        selected_key = next((k for k, o in self._order_map.items() if o["Order_ID"] == preset_order_id), None)
        if selected_key:
            self.order_cb.set(selected_key)
        elif self._order_map:
            self.order_cb.set(next(iter(self._order_map.keys())))

        if preset_amount is not None:
            self.amount_entry.insert(0, f"{preset_amount:.2f}")
        elif self.order_cb.get() in self._order_map:
            o = self._order_map[self.order_cb.get()]
            amt = o["Balance_Due"] if o["Balance_Due"] > 0 else o["Total_Amount"]
            self.amount_entry.insert(0, f"{amt:.2f}")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=8)
        ctk.CTkButton(
            btns,
            text="Save Payment",
            image=get_icon("check", size=(15, 15), variant="white"),
            compound="left",
            command=self._save,
        ).pack(side="left")
        ctk.CTkButton(btns, text="Cancel", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _on_order_pick(self, choice: str):
        o = self._order_map.get(choice)
        if o:
            amt = o["Balance_Due"] if o["Balance_Due"] > 0 else o["Total_Amount"]
            self.amount_entry.delete(0, "end")
            self.amount_entry.insert(0, f"{amt:.2f}")

    def _save(self):
        o = self._order_map.get(self.order_cb.get())
        if not o:
            messagebox.showwarning("Select Order", "Select an order first.")
            return
        try:
            amount = float(self.amount_entry.get().strip())
            if amount < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Amount", "Enter a valid non-negative payment amount.")
            return
        try:
            pid = repo.record_payment(
                order_id=o["Order_ID"],
                payment_method=self.method_cb.get(),
                payment_status=self.status_cb.get(),
                total_amount=amount,
                transaction_reference=self.ref_entry.get().strip(),
            )
            self.app.show_toast(f"Payment #{pid} recorded for Order #{o['Order_ID']}.", kind="success")
            self.on_saved()
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))


class PaymentsView(ctk.CTkScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, **scrollable_kwargs())
        self.app = app
        self.status_filter = "All"
        self.search_text = ""
        self.render()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def render(self):
        self.clear()
        c = get_colors()
        try:
            all_payments = repo.fetch_payments()
            payments = repo.fetch_payments(status_filter=self.status_filter, search=self.search_text)
            unpaid_orders = repo.fetch_unpaid_or_underpaid_orders()
            methods = repo.fetch_payment_method_breakdown()
        except Exception as exc:
            messagebox.showerror("Database Error", str(exc))
            return

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text="  Payments & Reconciliation",
            image=get_icon("payments", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            hdr,
            text="Record Payment",
            image=get_icon("plus", size=(15, 15), variant="white"),
            compound="left",
            width=155,
            command=lambda: RecordPaymentModal(self, self.app, on_saved=self.render),
        ).pack(side="right")

        comp_vol = sum(p["Payment_Amount"] for p in all_payments if p["Payment_Status"] == "Completed")
        pending_failed = sum(1 for p in all_payments if p["Payment_Status"] in ("Pending", "Failed"))
        total_due = sum(o["Balance_Due"] for o in unpaid_orders)
        reconciled_cnt = sum(1 for p in all_payments if p["Reconciliation"] == "Reconciled")
        health_pct = (reconciled_cnt / len(all_payments) * 100) if all_payments else 100.0

        create_kpi_row(self, [
            ("Completed Volume", fmt_currency(comp_vol), f"{len(all_payments)} total transactions", c["success"], "dollar"),
            ("Pending / Failed", fmt_int(pending_failed), "Transactions awaiting resolution",
             c["warning"] if pending_failed else c["success"], "alert"),
            ("Unpaid / Underpaid", fmt_int(len(unpaid_orders)), f"Outstanding balance: {fmt_currency(total_due)}",
             c["danger"] if unpaid_orders else c["success"], "payments"),
            ("Reconciliation Health", f"{health_pct:.1f}%", f"{reconciled_cnt} of {len(all_payments)} matched cleanly",
             c["accent"], "check"),
        ]).pack(fill="x", pady=(0, 12))

        mcard = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["card_border"], corner_radius=10)
        mcard.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(
            mcard,
            text="  Completed Volume by Payment Method",
            image=get_icon("payments", size=(16, 16), variant="green"),
            compound="left",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", padx=14, pady=(10, 6))
        max_vol = max((m["Total_Volume"] for m in methods), default=1.0) or 1.0
        for m in methods:
            rf = ctk.CTkFrame(mcard, fg_color="transparent")
            rf.pack(fill="x", padx=14, pady=3)
            top = ctk.CTkFrame(rf, fg_color="transparent")
            top.pack(fill="x")
            ctk.CTkLabel(top, text=f"{m['Payment_Method']} ({m['Txn_Count']} txns)", font=("Segoe UI", 12)).pack(side="left")
            ctk.CTkLabel(top, text=fmt_currency(m["Total_Volume"]), font=("Segoe UI", 12, "bold"), text_color=c["success"]).pack(side="right")
            bar = ctk.CTkProgressBar(rf, height=8, progress_color=c["success"])
            bar.pack(fill="x", pady=(2, 4))
            bar.set(min(1.0, m["Total_Volume"] / max_vol))
        ctk.CTkLabel(mcard, text="", height=4).pack()

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        self.search_entry = ctk.CTkEntry(bar, placeholder_text="Search Payment #, Order #, Customer, Ref...", width=270)
        self.search_entry.insert(0, self.search_text)
        self.search_entry.pack(side="left", padx=(0, 6))
        self.search_entry.bind("<Return>", lambda _e: self._apply_filters())

        self.status_cb = ctk.CTkComboBox(
            bar, values=["All", "Completed", "Pending", "Failed", "Refunded", "Mismatch"],
            width=130, command=lambda _: self._apply_filters()
        )
        self.status_cb.set(self.status_filter)
        self.status_cb.pack(side="left", padx=(0, 6))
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
            text="Mark Completed",
            image=get_icon("check", size=(14, 14), variant="white"),
            compound="left",
            width=145,
            fg_color=c["success"],
            command=self._mark_completed,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="Inspect Order ",
            image=get_icon("arrow_right", size=(14, 14), variant="auto"),
            compound="right",
            width=135,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            command=self._inspect_order,
        ).pack(side="right")

        wrap, self.pay_tree = create_treeview(
            self,
            [
                ("pid", "Payment #", 80, "center"),
                ("oid", "Order #", 75, "center"),
                ("cust", "Customer", 155, "w"),
                ("date", "Payment Date", 145, "center"),
                ("method", "Method", 110, "center"),
                ("status", "Status", 95, "center"),
                ("amt", "Paid Amt", 95, "e"),
                ("ototal", "Order Amt", 95, "e"),
                ("recon", "Reconciliation", 125, "center"),
                ("ref", "Reference", 145, "w"),
            ],
            height=8,
        )
        wrap.pack(fill="x", pady=(0, 14))
        self._pay_by_id = {}
        for idx, p in enumerate(payments):
            self._pay_by_id[p["Payment_ID"]] = p
            dt = str(p["Payment_Date"])[:19] if p["Payment_Date"] else "-"
            tag = "alert" if p["Reconciliation"] != "Reconciled" else ("odd" if idx % 2 else "even")
            self.pay_tree.insert(
                "", "end", iid=str(p["Payment_ID"]),
                values=(
                    f"#{p['Payment_ID']}", f"#{p['Order_ID']}", p["Customer_Name"], dt,
                    p["Payment_Method"], p["Payment_Status"], fmt_currency(p["Payment_Amount"]),
                    fmt_currency(p["Order_Total"]), p["Reconciliation"], p["Transaction_Reference"] or "-",
                ),
                tags=(tag,),
            )

        ucard = ctk.CTkFrame(self, fg_color=c["card"], border_width=1, border_color=c["danger"] if unpaid_orders else c["card_border"], corner_radius=12)
        ucard.pack(fill="x", pady=(0, 10))
        uh = ctk.CTkFrame(ucard, fg_color="transparent")
        uh.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            uh,
            text="  Unpaid & Underpaid Orders Queue",
            image=get_icon("alert", size=(16, 16), variant="red"),
            compound="left",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            uh,
            text="Record Balance Payment ",
            image=get_icon("plus", size=(14, 14), variant="white"),
            compound="left",
            width=195,
            height=28,
            command=self._pay_selected_unpaid,
        ).pack(side="right")

        uw, self.unpaid_tree = create_treeview(
            ucard,
            [
                ("oid", "Order #", 80, "center"),
                ("cust", "Customer", 180, "w"),
                ("status", "Order Status", 110, "center"),
                ("total", "Order Total", 105, "e"),
                ("paid", "Paid Completed", 115, "e"),
                ("due", "Balance Due", 110, "e"),
                ("flag", "Issue", 130, "center"),
            ],
            height=5,
        )
        uw.pack(fill="x", padx=12, pady=(0, 12))
        self._unpaid_map = {}
        for idx, o in enumerate(unpaid_orders):
            self._unpaid_map[o["Order_ID"]] = o
            self.unpaid_tree.insert(
                "", "end", iid=str(o["Order_ID"]),
                values=(
                    f"#{o['Order_ID']}", o["Customer_Name"], o["Order_Status"],
                    fmt_currency(o["Total_Amount"]), fmt_currency(o["Paid_Completed"]),
                    fmt_currency(o["Balance_Due"]), o["Reconciliation"],
                ),
                tags=("alert",),
            )

    def _apply_filters(self):
        self.search_text = self.search_entry.get().strip()
        self.status_filter = self.status_cb.get()
        self.render()

    def _mark_completed(self):
        sel = self.pay_tree.selection()
        if not sel:
            messagebox.showwarning("Select Payment", "Select a payment row first.")
            return
        pid = int(sel[0])
        try:
            repo.update_payment_status(pid, "Completed")
            self.app.show_toast(f"Payment #{pid} updated to Completed.", kind="success")
            self.render()
        except Exception as exc:
            messagebox.showerror("Update Failed", str(exc))

    def _inspect_order(self):
        sel = self.pay_tree.selection()
        if not sel:
            messagebox.showwarning("Select Payment", "Select a payment row first.")
            return
        p = self._pay_by_id.get(int(sel[0]))
        if p:
            self.app.open_order_details(p["Order_ID"])

    def _pay_selected_unpaid(self):
        sel = self.unpaid_tree.selection()
        if not sel:
            messagebox.showwarning("Select Order", "Select an unpaid/underpaid order first.")
            return
        o = self._unpaid_map.get(int(sel[0]))
        if o:
            RecordPaymentModal(
                self, self.app, on_saved=self.render,
                preset_order_id=o["Order_ID"], preset_amount=o["Balance_Due"]
            )
