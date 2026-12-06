import customtkinter as ctk
from tkinter import messagebox
import pyodbc

from config import load_config, save_config
from db.connection import detect_sql_server_driver, test_connection, initialize_database_from_sql
from ui.icons import get_icon
from ui.theme import get_colors, apply_treeview_style
from ui.dashboard_view import DashboardView
from ui.orders_view import OrdersView
from ui.new_order_view import NewOrderView
from ui.warehouses_view import WarehousesView
from ui.products_view import ProductsView
from ui.customers_view import CustomersView
from ui.payments_view import PaymentsView

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class DBSettingsModal(ctk.CTkToplevel):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.title("SQL Server Settings")
        self.geometry("510x520")
        self.transient(parent)
        self.grab_set()

        cfg = load_config()
        installed_drivers = pyodbc.drivers()
        detected = detect_sql_server_driver(cfg.get("driver", ""))
        driver_opts = [f"Auto ({detected})"] + installed_drivers

        ctk.CTkLabel(
            self,
            text="  SQL Server Connection",
            image=get_icon("database", size=(20, 20), variant="blue"),
            compound="left",
            font=("Segoe UI", 18, "bold"),
        ).pack(anchor="w", padx=20, pady=(16, 8))

        ctk.CTkLabel(self, text="ODBC Driver:").pack(anchor="w", padx=20, pady=(4, 2))
        self.driver_cb = ctk.CTkComboBox(self, values=driver_opts)
        self.driver_cb.set(cfg["driver"] if cfg.get("driver") in installed_drivers else driver_opts[0])
        self.driver_cb.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text=r"Server Instance (e.g., localhost, .\SQLEXPRESS):").pack(anchor="w", padx=20, pady=(4, 2))
        self.server_entry = ctk.CTkEntry(self)
        self.server_entry.insert(0, cfg.get("server", "localhost"))
        self.server_entry.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(self, text="Database Name:").pack(anchor="w", padx=20, pady=(4, 2))
        self.db_entry = ctk.CTkEntry(self)
        self.db_entry.insert(0, cfg.get("database", "OMS_DB"))
        self.db_entry.pack(fill="x", padx=20, pady=(0, 8))

        self.trusted_var = ctk.BooleanVar(value=cfg.get("trusted_connection", True))
        ctk.CTkCheckBox(
            self,
            text="Windows Integrated Authentication (Trusted_Connection)",
            variable=self.trusted_var,
            command=self._toggle_auth,
        ).pack(anchor="w", padx=20, pady=(6, 6))

        auth_f = ctk.CTkFrame(self, fg_color="transparent")
        auth_f.pack(fill="x", padx=20, pady=(0, 8))
        auth_f.grid_columnconfigure(0, weight=1)
        auth_f.grid_columnconfigure(1, weight=1)

        self.user_entry = ctk.CTkEntry(auth_f, placeholder_text="SQL Username (e.g., sa)")
        self.user_entry.insert(0, cfg.get("username", ""))
        self.user_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.pass_entry = ctk.CTkEntry(auth_f, placeholder_text="SQL Password", show="*")
        self.pass_entry.insert(0, cfg.get("password", ""))
        self.pass_entry.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.cert_var = ctk.BooleanVar(value=cfg.get("trust_server_certificate", True))
        ctk.CTkCheckBox(
            self,
            text="TrustServerCertificate=yes (recommended for local SQL Server)",
            variable=self.cert_var,
        ).pack(anchor="w", padx=20, pady=(4, 12))

        self._toggle_auth()

        r1 = ctk.CTkFrame(self, fg_color="transparent")
        r1.pack(fill="x", padx=20, pady=(4, 6))
        ctk.CTkButton(
            r1,
            text="Test Connection",
            image=get_icon("check", size=(15, 15), variant="white"),
            compound="left",
            width=155,
            command=self._test,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            r1,
            text="Initialize & Seed DB",
            image=get_icon("database", size=(15, 15), variant="white"),
            compound="left",
            width=180,
            fg_color="#059669",
            hover_color="#047857",
            command=self._init_db,
        ).pack(side="left")

        r2 = ctk.CTkFrame(self, fg_color="transparent")
        r2.pack(fill="x", padx=20, pady=(8, 14))
        ctk.CTkButton(
            r2,
            text="Save & Reconnect",
            image=get_icon("refresh", size=(15, 15), variant="white"),
            compound="left",
            command=self._save,
        ).pack(side="left")
        ctk.CTkButton(r2, text="Close", fg_color="transparent", border_width=1, command=self.destroy).pack(side="right")

    def _toggle_auth(self):
        st = "disabled" if self.trusted_var.get() else "normal"
        self.user_entry.configure(state=st)
        self.pass_entry.configure(state=st)

    def _collect_cfg(self) -> dict:
        drv = self.driver_cb.get()
        if drv.startswith("Auto ("):
            drv = ""
        return {
            "driver": drv,
            "server": self.server_entry.get().strip() or "localhost",
            "database": self.db_entry.get().strip() or "OMS_DB",
            "trusted_connection": self.trusted_var.get(),
            "username": self.user_entry.get().strip(),
            "password": self.pass_entry.get(),
            "trust_server_certificate": self.cert_var.get(),
        }

    def _test(self):
        ok, msg = test_connection(self._collect_cfg())
        if ok:
            messagebox.showinfo("Connection Successful", msg)
        else:
            messagebox.showerror("Connection Failed", msg)

    def _init_db(self):
        cfg = self._collect_cfg()
        if not messagebox.askyesno(
            "Initialize Database",
            f"This will create/reset database '{cfg['database']}' on '{cfg['server']}' using sql/schema.sql and load demo seed data.\n\nProceed?",
        ):
            return
        save_config(cfg)
        ok, msg = initialize_database_from_sql(cfg)
        if ok:
            messagebox.showinfo("Database Ready", msg)
            self.app.refresh_current_view()
            self.destroy()
        else:
            messagebox.showerror("Initialization Error", msg)

    def _save(self):
        save_config(self._collect_cfg())
        self.app.show_toast("Database configuration saved.", kind="success")
        self.app.refresh_current_view()
        self.destroy()


class OMSApp(ctk.CTk):
    NAV_ITEMS = [
        ("dashboard",  "Dashboard"),
        ("orders",     "Orders"),
        ("new_order",  "New Order"),
        ("warehouses", "Warehouses"),
        ("products",   "Products"),
        ("customers",  "Customers"),
        ("payments",   "Payments"),
    ]

    def __init__(self):
        super().__init__()
        self.title("OMS Control — Order & Warehouse Management System")
        self.geometry("1280x780")
        self.minsize(1060, 660)

        self.current_route = "dashboard"
        self.current_kwargs = {}
        self._nav_buttons = {}
        self._toast_after = None

        apply_treeview_style()
        self._build_shell()
        self.navigate("dashboard")

    def _build_shell(self):
        c = get_colors()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(self, width=228, corner_radius=0, fg_color=c["surface"])
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(10, weight=1)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=18, pady=(20, 18))
        ctk.CTkLabel(
            brand,
            text="  OMS Control",
            image=get_icon("brand", size=(24, 24), variant="blue"),
            compound="left",
            font=("Segoe UI", 20, "bold"),
            text_color=c["accent"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand,
            text="Inventory Mangment System",
            font=("Segoe UI", 11),
            text_color=c["muted"],
        ).pack(anchor="w", padx=(34, 0), pady=(2, 0))

        for idx, (route, label) in enumerate(self.NAV_ITEMS, start=1):
            btn = ctk.CTkButton(
                self.sidebar,
                text=f"  {label}",
                image=get_icon(route, size=(18, 18), variant="auto"),
                compound="left",
                anchor="w",
                height=40,
                corner_radius=8,
                font=("Segoe UI", 13, "bold"),
                fg_color="transparent",
                hover_color=c["card"],
                text_color=c["text"],
                command=lambda r=route: self.navigate(r),
            )
            btn.grid(row=idx, column=0, padx=14, pady=3, sticky="ew")
            self._nav_buttons[route] = btn

        # Footer controls
        footer = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        footer.grid(row=11, column=0, sticky="ew", padx=14, pady=16)

        self.db_btn = ctk.CTkButton(
            footer,
            text="  DB Settings",
            image=get_icon("database", size=(16, 16), variant="auto"),
            compound="left",
            height=36,
            fg_color="transparent",
            border_width=1,
            border_color=c["card_border"],
            text_color=c["text"],
            hover_color=c["card"],
            command=self.open_db_settings,
        )
        self.db_btn.pack(fill="x", pady=(0, 10))

        theme_row = ctk.CTkFrame(footer, fg_color="transparent")
        theme_row.pack(fill="x", padx=2)
        self.theme_icon_lbl = ctk.CTkLabel(
            theme_row, text="", image=get_icon("moon", size=(16, 16), variant="auto")
        )
        self.theme_icon_lbl.pack(side="left", padx=(2, 8))
        self.theme_switch = ctk.CTkSwitch(theme_row, text="Light Mode", command=self.toggle_theme)
        self.theme_switch.pack(side="left")

        # Main Area
        self.main_wrap = ctk.CTkFrame(self, fg_color=c["bg"], corner_radius=0)
        self.main_wrap.grid(row=0, column=1, sticky="nsew")
        self.main_wrap.grid_rowconfigure(0, weight=1)
        self.main_wrap.grid_columnconfigure(0, weight=1)

        self.content = ctk.CTkFrame(self.main_wrap, fg_color="transparent")
        self.content.grid(row=0, column=0, sticky="nsew", padx=20, pady=(16, 10))

        self.toast_lbl = ctk.CTkLabel(
            self.main_wrap,
            text="",
            height=28,
            corner_radius=6,
            font=("Segoe UI", 12, "bold"),
            fg_color="transparent",
        )
        self.toast_lbl.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))

    def _update_nav_highlight(self):
        c = get_colors()
        for route, btn in self._nav_buttons.items():
            if route == self.current_route:
                btn.configure(
                    fg_color=c["accent"],
                    hover_color=c["accent_hover"],
                    text_color="#ffffff",
                    image=get_icon(route, size=(18, 18), variant="white"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=c["card"],
                    text_color=c["text"],
                    image=get_icon(route, size=(18, 18), variant="auto"),
                )

    def navigate(self, route: str, **kwargs):
        self.current_route = route
        self.current_kwargs = kwargs
        self._update_nav_highlight()

        for w in self.content.winfo_children():
            w.destroy()

        view_map = {
            "dashboard":  lambda: DashboardView(self.content, self),
            "orders":     lambda: OrdersView(
                self.content, self,
                selected_order_id=kwargs.get("selected_order_id"),
                customer_filter_id=kwargs.get("customer_filter_id"),
            ),
            "new_order":  lambda: NewOrderView(
                self.content, self,
                preset_customer_id=kwargs.get("preset_customer_id"),
                preset_product_id=kwargs.get("preset_product_id"),
            ),
            "warehouses": lambda: WarehousesView(
                self.content, self,
                focus_warehouse_id=kwargs.get("focus_warehouse_id"),
            ),
            "products":   lambda: ProductsView(
                self.content, self,
                warehouse_filter_id=kwargs.get("warehouse_filter_id"),
                focus_product_id=kwargs.get("focus_product_id"),
            ),
            "customers":  lambda: CustomersView(self.content, self),
            "payments":   lambda: PaymentsView(self.content, self),
        }
        factory = view_map.get(route, view_map["dashboard"])
        view = factory()
        view.pack(fill="both", expand=True)

    def open_order_details(self, order_id: int):
        self.navigate("orders", selected_order_id=order_id)

    def refresh_current_view(self):
        self.navigate(self.current_route, **self.current_kwargs)

    def open_db_settings(self):
        DBSettingsModal(self, self)

    def toggle_theme(self):
        is_light = self.theme_switch.get() == 1
        mode = "light" if is_light else "dark"
        ctk.set_appearance_mode(mode)
        c = get_colors()
        self.sidebar.configure(fg_color=c["surface"])
        self.main_wrap.configure(fg_color=c["bg"])
        self.db_btn.configure(
            border_color=c["card_border"],
            text_color=c["text"],
            hover_color=c["card"],
            image=get_icon("database", size=(16, 16), variant="auto"),
        )
        self.theme_icon_lbl.configure(
            image=get_icon("sun" if is_light else "moon", size=(16, 16), variant="auto")
        )
        apply_treeview_style()
        self.refresh_current_view()

    def show_toast(self, message: str, kind: str = "info"):
        c = get_colors()
        bg = c["success"] if kind == "success" else (c["danger"] if kind == "error" else c["accent"])
        self.toast_lbl.configure(text=f"  {message}", fg_color=bg, text_color="#ffffff")
        if self._toast_after is not None:
            self.after_cancel(self._toast_after)
        self._toast_after = self.after(3500, lambda: self.toast_lbl.configure(text="", fg_color="transparent"))


if __name__ == "__main__":
    app = OMSApp()
    app.mainloop()
