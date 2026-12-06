from __future__ import annotations

import os
import customtkinter as ctk

try:
    from PIL import Image
except ImportError:
    Image = None

ICONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets",
    "icons",
)

_ICON_CACHE: dict[tuple[str, tuple[int, int], str], ctk.CTkImage | None] = {}


def _open_png(filename: str):
    if Image is None:
        return None
    path = os.path.join(ICONS_DIR, filename)
    if not os.path.exists(path):
        return None
    return Image.open(path)


def get_icon(name: str, size: tuple[int, int] = (18, 18), variant: str = "auto") -> ctk.CTkImage | None:
    """
    Returns a cached CTkImage for the requested icon.
      - variant='auto'  : automatically switches between dark-mode light icon and light-mode dark icon
      - variant='white' : crisp white icon for primary/colored buttons and active sidebar tabs
      - variant='blue' | 'green' | 'amber' | 'red' : accent icons for KPI cards & analytics headers
    """
    key = (name, size, variant)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    if Image is None:
        _ICON_CACHE[key] = None
        return None

    if variant == "auto":
        light_img = _open_png(f"{name}_light.png")
        dark_img = _open_png(f"{name}_dark.png")
        if light_img is None or dark_img is None:
            _ICON_CACHE[key] = None
            return None
        icon = ctk.CTkImage(light_image=light_img, dark_image=dark_img, size=size)
    else:
        img = _open_png(f"{name}_{variant}.png")
        if img is None:
            _ICON_CACHE[key] = None
            return None
        icon = ctk.CTkImage(light_image=img, dark_image=img, size=size)

    _ICON_CACHE[key] = icon
    return icon
