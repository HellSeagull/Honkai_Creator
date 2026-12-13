"""Video Maker's launcher look (night sky, frosted glass, white text, one yellow call to action), shared by the window.

Everything is drawn with Pillow onto one picture; text and icons stay canvas text so they are sharp.
The shared pieces come from creator.look (Honkai Creator); what is only BG Remover's (and Card Maker's) is here:
its icons, contain-fit pictures, the checkerboard, its own simpler Paint, the window icon and title bar.
"""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from creator.look import (  # noqa: F401  (the shared look, re-exported for app.py and Card Maker)
    SKY_TOP, SKY_BOTTOM, GLASS, GLASS_EDGE, SIDEBAR, YELLOW, YELLOW_HI, YELLOW_INK, GOLD, WHITE, DIM, FAINT,
    YELLOW_HEX, GOLD_HEX, UI, UI_SEMI, ICONS, SIDE_W, SS, _cached, rr_mask, rr_outline, glass, ribbon_band, pill,
    circle_img, sky, stars, _strength)
from creator.look import _wall_key as wall_key  # noqa: F401  (changes when Settings changes the backdrop)
from creator.look import backdrop as _backdrop

APP_DIR = Path(__file__).resolve().parent.parent
ICON_DIR = APP_DIR / "icons"
ICON_ICO = ICON_DIR / "bg_remover.ico"
APP_ID = "BGRemover4K.App"

NIGHT_HEX, GOLD_TITLE = "#0c0d22", "#ecc985"
# its own icon names (not creator.look.IC: "app" is a different glyph here)
IC = {"app": "", "cut": "", "done": "", "add": "", "folder": "", "open": "",
      "close": "", "check": "", "play": "", "left": "", "right": "",
      "pick": "", "warn": "", "photo": "", "refresh": "", "up": "", "down": ""}


def fit_picture(img: Image.Image, size, r=12, cover=True) -> Image.Image:
    """Cover- (or contain-) fit into size, rounded corners."""
    w, h = size
    s = (max if cover else min)(w / img.width, h / img.height)
    im = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS).convert("RGBA")
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    if cover:
        im = im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))
        out.paste(im, (0, 0), rr_mask(size, r))
    else:
        out.alpha_composite(im, ((w - im.width) // 2, (h - im.height) // 2))
    return out


@_cached
def checker(size, cell, a=(58, 54, 84), b=(44, 40, 66)) -> Image.Image:
    w, h = size
    small = Image.new("RGB", ((w + cell - 1) // cell, (h + cell - 1) // cell), a)
    px = small.load()
    for y in range(small.height):
        for x in range(small.width):
            if (x + y) % 2:
                px[x, y] = b
    return small.resize((small.width * cell, small.height * cell), Image.NEAREST).crop((0, 0, w, h)).convert("RGBA")


def backdrop(size, picture: Image.Image | None) -> Image.Image:
    """The wallpaper (icons/background.*, else Video Maker's) washed in violet, darker on the left
    (creator.look.backdrop, always as a wallpaper: centred)."""
    return _backdrop(size, picture, wallpaper=True)


def wallpaper() -> Image.Image | None:
    for folder in (ICON_DIR, APP_DIR.parent / "icons"):
        for f in sorted(folder.glob("background.*")) if folder.is_dir() else []:
            if f.suffix.lower() in (".webp", ".png", ".jpg", ".jpeg"):
                try:
                    return Image.open(f).convert("RGB")
                except OSError:
                    pass
    return None


class Paint:
    """Layout in 96-dpi units, drawn on a picture k times bigger (k = screen scaling, 1.5 at 150 %).
    Text and icons are canvas text (sharp), placed after the picture by flush()."""

    def __init__(self, img: Image.Image, k: float):
        self.img, self.k = img, k
        self.texts, self.icons = [], []

    def K(self, v) -> int:
        return int(round(v * self.k))

    def B(self, box) -> tuple:
        return tuple(self.K(v) for v in box)

    def composite(self, im: Image.Image, x0=0, y0=0):
        self.img.alpha_composite(im, (x0, y0))

    def glass(self, box, r=18, **kw):
        glass(self.img, self.B(box), self.K(r), blur=self.K(16), **kw)

    def rect(self, box, color):
        x0, y0, x1, y1 = self.B(box)
        self.composite(Image.new("RGBA", (max(1, x1 - x0), max(1, y1 - y0)), color), x0, y0)

    def outline(self, box, r, color, width=1):
        x0, y0, x1, y1 = self.B(box)
        self.composite(rr_outline((x1 - x0, y1 - y0), self.K(r), color, max(1, self.K(width))), x0, y0)

    def circle(self, cx, cy, d, color):
        D = self.K(d)
        self.composite(circle_img(D, color), self.K(cx) - D // 2, self.K(cy) - D // 2)

    def pill(self, box, color, ink_circle=False):
        x0, y0, x1, y1 = self.B(box)
        self.composite(pill((x1 - x0, y1 - y0), color, ink_circle), x0, y0)

    def paste(self, im, x, y):
        self.composite(im, self.K(x), self.K(y))

    def text(self, x, y, s, size=11, weight="", fill=WHITE, anchor="nw", width=0):
        self.texts.append((self.K(x), self.K(y), s, (UI_SEMI if weight == "semi" else UI, size), fill, anchor,
                           self.K(width)))

    def icon(self, x, y, code, size=16, fill=WHITE):
        self.icons.append((self.K(x), self.K(y), IC.get(code, code), size, fill))

    def flush(self, cv: tk.Canvas):
        for x, y, s, font, fill, anchor, width in self.texts:
            cv.create_text(x, y, text=s, font=font, fill=fill, anchor=anchor, width=width or 0)
        for x, y, code, size, fill in self.icons:
            cv.create_text(x, y, text=code, font=(ICONS, size), fill=fill, anchor="center")


# ------------------------------------------------------------------ window chrome

def set_app_id():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def make_icon():
    """icons/bg_remover.ico: a violet round badge, a gold cut-out silhouette on a checkerboard."""
    if ICON_ICO.exists():
        return
    ICON_DIR.mkdir(exist_ok=True)
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 40, S - 40, S - 40), 220, fill=(58, 40, 128, 255))
    cb = checker((S - 240, S - 240), 96, (92, 78, 170), (70, 56, 140))
    m = Image.new("L", cb.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, cb.width - 1, cb.height - 1), 140, fill=255)
    img.paste(cb, (120, 120), m)
    sil = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sil)
    sd.ellipse((392, 210, 632, 450), fill=255)                       # head
    sd.rounded_rectangle((300, 470, 724, 900), 180, fill=255)        # shoulders / body
    glow = Image.new("RGBA", (S, S), (255, 225, 74, 0))
    glow.putalpha(sil.filter(ImageFilter.GaussianBlur(28)).point(lambda v: v // 2))
    img.alpha_composite(glow)
    body = Image.new("RGBA", (S, S), (255, 225, 74, 255))
    img.paste(body, (0, 0), sil)
    d.rounded_rectangle((40, 40, S - 40, S - 40), 220, outline=(246, 215, 122, 255), width=22)
    img.save(ICON_ICO, sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128),
                              (256, 256)])
    img.resize((256, 256), Image.LANCZOS).save(ICON_DIR / "bg_remover.png")


def style_window(win: tk.Misc):
    """Window icon + dark title bar in the theme colours (Windows 11)."""
    try:
        make_icon()
        if ICON_ICO.exists():
            win.iconbitmap(default=str(ICON_ICO))
    except (tk.TclError, OSError):
        pass
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute

        def colorref(h):
            return int(h[5:7] + h[3:5] + h[1:3], 16)

        for attr, value in ((20, 1), (35, colorref(NIGHT_HEX)), (36, colorref(GOLD_TITLE)), (34, colorref("#59488d"))):
            v = ctypes.c_int(value)
            dwm(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass
