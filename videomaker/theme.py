"""The app id and the window's icon + dark title bar (night / gold, like the Template Generator's theme.css)."""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path

NIGHT = "#0c0d22"        # window background
NIGHT_2 = "#17153a"
PANEL = "#1b183c"        # inside the titled boxes
PANEL_EDGE = "#6a5b58"   # gold, faded into the panel
FIELD = "#121130"        # entries, lists
FIELD_EDGE = "#59488d"
VIOLET = "#7b4fe0"
VIOLET_HI = "#a87dff"
VIOLET_DARK = "#5a33b8"
VIOLET_RIM = "#dcc6ff"
GOLD = "#ecc985"
GOLD_LIGHT = "#f8dc9a"
GOLD_DARK = "#b8873c"
INK = "#2a1a3e"          # text on gold
TEXT = "#ece8ff"
TEXT_DIM = "#a9a2cf"
FONT = ("Segoe UI", 10)
BOLD = ("Segoe UI", 10, "bold")

ICON_DIR = Path(__file__).resolve().parent.parent / "icons"
ICON_ICO = ICON_DIR / "video_maker.ico"   # built by tools/make_icon.py
APP_ID = "HonkaiCreator.App"   # Windows taskbar groups the app under this ID (and shows its icon)


def set_app_id():
    """Call before the first window: the taskbar then shows our icon instead of Python's."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def style_window(win: tk.Misc):
    """Window icon + dark title bar in the theme colours (Windows 11; older Windows keeps its own)."""
    # Only the .ico (it holds 16-256 px): adding iconphoto on top makes Windows fall back to a blank icon.
    try:
        if ICON_ICO.exists():
            if isinstance(win, tk.Tk):
                win.iconbitmap(default=str(ICON_ICO))   # default: every later window too
            else:
                win.iconbitmap(str(ICON_ICO))
    except tk.TclError:
        pass
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute

        def colorref(h):   # "#rrggbb" -> 0x00bbggrr
            return int(h[5:7] + h[3:5] + h[1:3], 16)

        for attr, value in ((20, 1), (35, colorref(NIGHT)), (36, colorref(GOLD)), (34, colorref(FIELD_EDGE))):
            v = ctypes.c_int(value)   # 20 dark mode, 35 caption, 36 caption text, 34 border
            dwm(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass
