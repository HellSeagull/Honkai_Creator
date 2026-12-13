"""Night sky, violet glow, gold trim: the same palette as the Template Generator's theme.css,
translated to ttk. Edit the colours below to restyle the whole window."""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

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


def apply_theme(root: tk.Tk):
    st = ttk.Style(root)
    st.theme_use("clam")
    root.configure(bg=NIGHT)
    # plain tk widgets: other windows and the combobox drop-down lists
    for pat, val in (("*Toplevel.background", NIGHT), ("*TCombobox*Listbox.background", FIELD),
                     ("*TCombobox*Listbox.foreground", TEXT), ("*TCombobox*Listbox.selectBackground", VIOLET),
                     ("*TCombobox*Listbox.selectForeground", "white"), ("*TCombobox*Listbox.font", FONT)):
        root.option_add(pat, val)

    st.configure(".", background=NIGHT, foreground=TEXT, fieldbackground=FIELD, bordercolor=FIELD_EDGE,
                 lightcolor=NIGHT_2, darkcolor=NIGHT, troughcolor=FIELD, focuscolor=GOLD, arrowcolor=GOLD,
                 selectbackground=VIOLET, selectforeground="white", insertcolor=GOLD, font=FONT)
    st.map(".", foreground=[("disabled", TEXT_DIM)])

    # titled boxes: violet panel, gold title and trim
    st.configure("TLabelframe", background=PANEL, bordercolor=PANEL_EDGE, lightcolor=PANEL, darkcolor=PANEL,
                 relief="solid", borderwidth=1)
    st.configure("TLabelframe.Label", background=PANEL, foreground=GOLD, font=BOLD)
    for s in ("Panel.TFrame", "Panel.TLabel"):
        st.configure(s, background=PANEL)
    st.configure("Panel.TCheckbutton", background=PANEL)
    st.map("Panel.TCheckbutton", background=[("active", PANEL)])
    st.configure("Status.TLabel", foreground=TEXT_DIM)
    st.configure("Total.TLabel", foreground=GOLD, font=("Segoe UI", 11, "bold"))

    # buttons: violet pills; the main action is gold
    st.configure("TButton", background=VIOLET, foreground="white", bordercolor=VIOLET_RIM, lightcolor=VIOLET_HI,
                 darkcolor=VIOLET_DARK, padding=(10, 3), font=("Segoe UI", 9, "bold"), focusthickness=0)
    st.map("TButton",
           background=[("disabled", "#2a2258"), ("pressed", VIOLET_DARK), ("active", "#9268f5")],
           lightcolor=[("disabled", "#2a2258"), ("pressed", VIOLET_DARK), ("active", "#c3a5ff")],
           darkcolor=[("disabled", "#2a2258"), ("active", "#6a40d0")],
           bordercolor=[("disabled", FIELD_EDGE)],
           foreground=[("disabled", TEXT_DIM)])
    st.configure("Accent.TButton", background="#e2bc72", foreground=INK, bordercolor="#fff1cf",
                 lightcolor=GOLD_LIGHT, darkcolor="#d1a04c", padding=(18, 5), font=("Segoe UI", 10, "bold"))
    st.map("Accent.TButton",
           background=[("disabled", "#4a3f3a"), ("pressed", "#d1a04c"), ("active", "#f0cf8c")],
           lightcolor=[("disabled", "#4a3f3a"), ("pressed", "#d1a04c"), ("active", "#ffe8b5")],
           darkcolor=[("disabled", "#4a3f3a"), ("active", "#ddb05e")],
           foreground=[("disabled", TEXT_DIM)])

    # fields
    for s in ("TEntry", "TCombobox"):
        st.configure(s, fieldbackground=FIELD, foreground=TEXT, bordercolor=FIELD_EDGE, lightcolor=FIELD,
                     darkcolor=FIELD, insertcolor=GOLD, padding=(4, 2))
        st.map(s, bordercolor=[("focus", GOLD)], lightcolor=[("focus", GOLD)],
               fieldbackground=[("readonly", FIELD), ("disabled", NIGHT_2)])
    st.configure("TCombobox", background="#2e2566", arrowcolor=GOLD)
    st.map("TCombobox", background=[("active", "#3d3185")], selectbackground=[("readonly", FIELD)],
           selectforeground=[("readonly", TEXT)])
    st.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground=INK, upperbordercolor=FIELD_EDGE,
                 lowerbordercolor=FIELD_EDGE, indicatormargin=(0, 0, 4, 0))
    st.map("TCheckbutton", indicatorbackground=[("selected", GOLD), ("active", NIGHT_2)],
           upperbordercolor=[("active", VIOLET_HI)], lowerbordercolor=[("active", VIOLET_HI)],
           background=[("active", NIGHT)])

    # lists
    st.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT, bordercolor=FIELD_EDGE,
                 lightcolor=FIELD, darkcolor=FIELD, rowheight=22)
    st.map("Treeview", background=[("selected", VIOLET)], foreground=[("selected", "white")])
    st.configure("Treeview.Heading", background=NIGHT_2, foreground=GOLD, font=("Segoe UI", 9, "bold"),
                 bordercolor=PANEL_EDGE, lightcolor=NIGHT_2, darkcolor=NIGHT_2, relief="flat")
    st.map("Treeview.Heading", background=[("active", "#2e2566")])
    for s in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        st.configure(s, background="#4b3a96", troughcolor=FIELD, bordercolor=FIELD, lightcolor="#4b3a96",
                     darkcolor="#4b3a96", arrowcolor=GOLD, gripcount=0)
        st.map(s, background=[("active", "#7d64d0")])
    st.configure("Horizontal.TProgressbar", background=GOLD, troughcolor=FIELD, bordercolor=FIELD_EDGE,
                 lightcolor=GOLD_LIGHT, darkcolor=GOLD_DARK)
    st.configure("TSeparator", background=PANEL_EDGE)


def paint_panels(widget: tk.Misc, inside=False):
    """Frames, labels and check boxes inside a titled box get the panel colour (ttk has no inheritance)."""
    for w in widget.winfo_children():
        cls = w.winfo_class()
        if inside and cls in ("TFrame", "TLabel", "TCheckbutton") and not str(w.cget("style")):
            w.configure(style=f"Panel.{cls}")
        paint_panels(w, inside or cls == "TLabelframe")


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
