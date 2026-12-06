from tkinter import ttk
import customtkinter as ctk
from ui.icons import get_icon


PALETTE = {
    "dark": {
        "bg": "#0f1520",
        "surface": "#161e2b",
        "card": "#1b2433",
        "card_border": "#2a364b",
        "accent": "#2563eb",
        "accent_hover": "#1d4ed8",
        "success": "#10b981",
        "warning": "#f59e0b",
        "danger": "#ef4444",
        "muted": "#94a3b8",
        "text": "#f1f5f9",
        "tree_bg": "#18202e",
        "tree_alt": "#1d2636",
        "tree_head": "#1e3a5f",
        "tree_head_hover": "#254a78",
        "tree_sel": "#2563eb",
        "scroll_track": "#18202e",
        "scroll_thumb": "#334155",
        "scroll_hover": "#475569",
        "badge_bg": "#243044",
    },
    "light": {
        "bg": "#f1f5f9",
        "surface": "#ffffff",
        "card": "#ffffff",
        "card_border": "#cbd5e1",
        "accent": "#2563eb",
        "accent_hover": "#1d4ed8",
        "success": "#059669",
        "warning": "#d97706",
        "danger": "#dc2626",
        "muted": "#64748b",
        "text": "#0f172a",
        "tree_bg": "#ffffff",
        "tree_alt": "#f8fafc",
        "tree_head": "#1e3a5f",
        "tree_head_hover": "#254a78",
        "tree_sel": "#2563eb",
        "scroll_track": "#f8fafc",
        "scroll_thumb": "#cbd5e1",
        "scroll_hover": "#94a3b8",
        "badge_bg": "#eef2ff",
    },
}


def current_mode() -> str:
    return "light" if ctk.get_appearance_mode().lower() == "light" else "dark"


def get_colors() -> dict:
    return PALETTE[current_mode()]


def scrollable_kwargs() -> dict:
    """Consistent sleek scrollbar colors for all CTkScrollableFrame pages."""
    c = get_colors()
    return {
        "fg_color": "transparent",
        "scrollbar_button_color": c["scroll_thumb"],
        "scrollbar_button_hover_color": c["scroll_hover"],
    }


def fmt_currency(val) -> str:
    try:
        return f"${float(val):,.2f}"
    except Exception:
        return "$0.00"


def fmt_int(val) -> str:
    try:
        return f"{int(val):,}"
    except Exception:
        return "0"


def apply_treeview_style() -> None:
    c = get_colors()
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    # Remove the ugly bright white outer border/focus rectangle drawn by clam theme
    style.layout("OMS.Treeview", [("OMS.Treeview.treearea", {"sticky": "nswe"})])

    style.configure(
        "OMS.Treeview",
        background=c["tree_bg"],
        foreground=c["text"],
        fieldbackground=c["tree_bg"],
        rowheight=32,
        borderwidth=0,
        relief="flat",
        font=("Segoe UI", 10),
    )
    style.configure(
        "OMS.Treeview.Heading",
        background=c["tree_head"],
        foreground="#ffffff",
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        borderwidth=0,
        padding=(10, 8),
    )
    style.map(
        "OMS.Treeview",
        background=[("selected", c["tree_sel"])],
        foreground=[("selected", "#ffffff")],
    )
    style.map(
        "OMS.Treeview.Heading",
        background=[("active", c["tree_head_hover"])],
    )


def _make_autohide_setter(scrollbar: ctk.CTkScrollbar):
    """Auto-hides a CTkScrollbar whenever the content fits 100% inside the viewport."""
    def _setter(first: str, last: str):
        try:
            f_val = float(first)
            l_val = float(last)
            if f_val <= 0.001 and l_val >= 0.999:
                scrollbar.grid_remove()
            else:
                scrollbar.grid()
                scrollbar.set(f_val, l_val)
        except Exception:
            scrollbar.set(first, last)
    return _setter


def create_treeview(
    parent,
    columns: list[tuple[str, str, int, str]],
    height: int = 10,
) -> tuple[ctk.CTkFrame, ttk.Treeview]:
    """
    Creates a frameless dark/light-matched Treeview with modern rounded CTkScrollbars
    that automatically hide when all rows/columns fit cleanly inside the table.
    """
    c = get_colors()
    wrap = ctk.CTkFrame(
        parent,
        fg_color=c["tree_bg"],
        border_width=1,
        border_color=c["card_border"],
        corner_radius=10,
    )
    wrap.grid_rowconfigure(0, weight=1)
    wrap.grid_columnconfigure(0, weight=1)

    col_ids = [col[0] for col in columns]
    tree = ttk.Treeview(
        wrap,
        columns=col_ids,
        show="headings",
        height=height,
        style="OMS.Treeview",
    )
    for col_id, heading, width, anchor in columns:
        tree.heading(col_id, text=heading, anchor=anchor)
        tree.column(col_id, width=width, minwidth=max(55, int(width * 0.65)), anchor=anchor, stretch=True)

    # Modern rounded CustomTkinter scrollbars instead of classic gray ttk.Scrollbar
    yscroll = ctk.CTkScrollbar(
        wrap,
        orientation="vertical",
        command=tree.yview,
        width=11,
        corner_radius=6,
        fg_color=c["scroll_track"],
        button_color=c["scroll_thumb"],
        button_hover_color=c["scroll_hover"],
    )
    xscroll = ctk.CTkScrollbar(
        wrap,
        orientation="horizontal",
        command=tree.xview,
        height=11,
        corner_radius=6,
        fg_color=c["scroll_track"],
        button_color=c["scroll_thumb"],
        button_hover_color=c["scroll_hover"],
    )

    tree.configure(
        yscrollcommand=_make_autohide_setter(yscroll),
        xscrollcommand=_make_autohide_setter(xscroll),
    )

    tree.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=(6, 4))
    yscroll.grid(row=0, column=1, sticky="ns", padx=(0, 5), pady=(6, 4))
    xscroll.grid(row=1, column=0, sticky="ew", padx=(6, 4), pady=(0, 5))

    tree.tag_configure("odd", background=c["tree_alt"])
    tree.tag_configure("even", background=c["tree_bg"])
    tree.tag_configure("alert", foreground="#f87171")
    tree.tag_configure("ok", foreground="#34d399")
    return wrap, tree


def _accent_to_icon_variant(accent: str | None) -> str:
    if not accent:
        return "blue"
    low = accent.lower()
    if low in ("#10b981", "#059669"):
        return "green"
    if low in ("#ef4444", "#dc2626"):
        return "red"
    if low in ("#f59e0b", "#d97706"):
        return "amber"
    return "blue"


def create_kpi_row(parent, cards: list[tuple]) -> ctk.CTkFrame:
    """
    cards: list of 4-tuples (title, value, subtitle, accent)
           or 5-tuples (title, value, subtitle, accent, icon_name)
    """
    c = get_colors()
    row = ctk.CTkFrame(parent, fg_color="transparent")
    for idx in range(len(cards)):
        row.grid_columnconfigure(idx, weight=1, uniform="kpi")

    for idx, spec in enumerate(cards):
        title, value, subtitle, accent = spec[:4]
        icon_name = spec[4] if len(spec) > 4 else None

        card = ctk.CTkFrame(
            row,
            fg_color=c["card"],
            border_width=1,
            border_color=c["card_border"],
            corner_radius=12,
        )
        card.grid(
            row=0,
            column=idx,
            sticky="nsew",
            padx=(0 if idx == 0 else 6, 0 if idx == len(cards) - 1 else 6),
        )

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            top,
            text=title.upper(),
            font=("Segoe UI", 10, "bold"),
            text_color=c["muted"],
        ).pack(side="left", anchor="w")

        if icon_name:
            variant = _accent_to_icon_variant(accent)
            ic = get_icon(icon_name, size=(18, 18), variant=variant)
            if ic:
                badge = ctk.CTkFrame(top, fg_color=c["badge_bg"], corner_radius=8, width=30, height=30)
                badge.pack(side="right")
                badge.pack_propagate(False)
                ctk.CTkLabel(badge, text="", image=ic).pack(expand=True)

        ctk.CTkLabel(
            card,
            text=value,
            font=("Segoe UI", 22, "bold"),
            text_color=accent or c["text"],
        ).pack(anchor="w", padx=14, pady=(0, 2))

        ctk.CTkLabel(
            card,
            text=subtitle,
            font=("Segoe UI", 11),
            text_color=c["muted"],
        ).pack(anchor="w", padx=14, pady=(0, 12))
    return row


def copy_to_clipboard(widget, text: str, app, label: str = "SQL") -> None:
    widget.clipboard_clear()
    widget.clipboard_append(text)
    widget.update()
    app.show_toast(f"{label} copied to clipboard.", kind="success")


def show_sql_popup(parent, title: str, ra_expr: str, sql_text: str, app) -> None:
    c = get_colors()
    win = ctk.CTkToplevel(parent)
    win.title(title)
    win.geometry("680x360")
    win.transient(parent)
    win.grab_set()

    hdr = ctk.CTkFrame(win, fg_color="transparent")
    hdr.pack(fill="x", padx=18, pady=(16, 4))
    ctk.CTkLabel(
        hdr,
        text=f"  {title}",
        image=get_icon("code", size=(20, 20), variant="blue"),
        compound="left",
        font=("Segoe UI", 16, "bold"),
    ).pack(side="left")

    if ra_expr:
        ctk.CTkLabel(
            win,
            text=f"Relational Algebra:  {ra_expr}",
            font=("Consolas", 12, "bold"),
            text_color=c["accent"],
        ).pack(anchor="w", padx=18, pady=(0, 8))

    box = ctk.CTkTextbox(win, font=("Consolas", 12), height=190)
    box.pack(fill="both", expand=True, padx=18, pady=6)
    box.insert("1.0", sql_text)
    box.configure(state="disabled")

    btns = ctk.CTkFrame(win, fg_color="transparent")
    btns.pack(fill="x", padx=18, pady=12)
    ctk.CTkButton(
        btns,
        text="Copy SQL",
        image=get_icon("copy", size=(15, 15), variant="white"),
        compound="left",
        command=lambda: copy_to_clipboard(win, sql_text, app),
    ).pack(side="left")
    ctk.CTkButton(btns, text="Close", fg_color="transparent", border_width=1, command=win.destroy).pack(side="right")
