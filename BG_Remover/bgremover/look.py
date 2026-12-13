"""Video Maker's launcher look (night sky, frosted glass, white text, one yellow call to action), shared by the window.

Everything is drawn with Pillow onto one picture; text and icons stay canvas text so they are sharp.
Taken from Video_Maker/videomaker/launcher.py and theme.py (kept separate so this app runs on its own).
"""
from __future__ import annotations

import ctypes
import random
import sys
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

APP_DIR = Path(__file__).resolve().parent.parent
ICON_DIR = APP_DIR / "icons"
ICON_ICO = ICON_DIR / "bg_remover.ico"
APP_ID = "BGRemover4K.App"

SKY_TOP, SKY_BOTTOM = (22, 18, 64), (58, 40, 128)
GLASS = (255, 255, 255, 24)
GLASS_EDGE = (255, 255, 255, 52)
SIDEBAR = (8, 6, 26, 150)
YELLOW, YELLOW_HI, YELLOW_INK = (255, 225, 74), (255, 236, 128), "#1c1a12"
GOLD = (246, 215, 122)
WHITE, DIM, FAINT = "#ffffff", "#cfc8f2", "#8f88b8"
YELLOW_HEX, GOLD_HEX = "#ffe14a", "#f6d77a"
NIGHT_HEX, GOLD_TITLE = "#0c0d22", "#ecc985"
UI = "Segoe UI"
UI_SEMI = "Segoe UI Semibold"
ICONS = "Segoe Fluent Icons"          # Windows 11 (Segoe MDL2 Assets has the same code points)
IC = {"app": "", "cut": "", "done": "", "add": "", "folder": "", "open": "",
      "close": "", "check": "", "play": "", "left": "", "right": "",
      "pick": "", "warn": "", "photo": "", "refresh": "", "up": "", "down": ""}
SIDE_W = 84
SS = 3                                 # supersampling for smooth edges


def _cached(fn):
    cache = {}

    def wrap(*args):
        key = tuple(tuple(a) if isinstance(a, list) else a for a in args)
        im = cache.get(key)
        if im is None:
            if len(cache) > 400:
                cache.clear()
            im = cache[key] = fn(*args)
        return im
    return wrap


@_cached
def rr_mask(size, r) -> Image.Image:
    w, h = size
    m = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, fill=255)
    return m.resize((w, h), Image.LANCZOS)


@_cached
def rr_outline(size, r, color, width=1) -> Image.Image:
    w, h = size
    m = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, outline=color, width=width * SS)
    return m.resize((w, h), Image.LANCZOS)


def glass(bg: Image.Image, box, r=18, tint=GLASS, edge=GLASS_EDGE, blur=16):
    """Frosted panel: the backdrop under it blurred and lightened, rounded, with a faint rim."""
    x0, y0, x1, y1 = map(int, box)
    size = (x1 - x0, y1 - y0)
    if size[0] <= 2 or size[1] <= 2:
        return
    region = bg.crop((x0, y0, x1, y1))
    f = 4 if min(size) >= 64 else 1
    if f > 1:
        small = region.resize((max(1, size[0] // f), max(1, size[1] // f)), Image.BILINEAR)
        region = small.filter(ImageFilter.GaussianBlur(blur / f)).resize(size, Image.BILINEAR)
    else:
        region = region.filter(ImageFilter.GaussianBlur(blur))
    region = Image.alpha_composite(region, Image.new("RGBA", size, tint))
    bg.paste(region, (x0, y0), rr_mask(size, r))
    bg.alpha_composite(rr_outline(size, r, edge), (x0, y0))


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
def ribbon_band(w, h, fade) -> Image.Image:
    band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for x in range(w):
        a = min(1, x / fade, (w - x) / fade)
        bd.line((x, 0, x, h), fill=(120, 100, 230, int(80 * a)))
        bd.point((x, 0), fill=(255, 255, 255, int(90 * a)))
        bd.point((x, h - 1), fill=(255, 255, 255, int(90 * a)))
    return band


@_cached
def pill(size, color, ink_circle=True) -> Image.Image:
    w, h = size
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), h * SS // 2, fill=color)
    if ink_circle:
        c = h * SS // 2
        rad = int(h * SS * 0.3)
        d.ellipse((c - rad + h * SS * 0.12, c - rad, c + rad + h * SS * 0.12, c + rad), fill=(28, 26, 18, 255))
    return big.resize((w, h), Image.LANCZOS)


@_cached
def circle_img(d, color) -> Image.Image:
    big = Image.new("RGBA", (d * SS, d * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse((0, 0, d * SS - 1, d * SS - 1), fill=color)
    return big.resize((d, d), Image.LANCZOS)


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


def sky(size, seed=7) -> Image.Image:
    w, h = size
    top, bot = SKY_TOP, SKY_BOTTOM
    grad = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        grad.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    img = grad.resize((w, h)).convert("RGBA")
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    rnd = random.Random(seed)
    for _ in range(5):
        cx, cy, rad = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(140, 320)
        gd.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(150, 120, 255, 40))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    return img


def stars(img: Image.Image, seed=11, n=140):
    w, h = img.size
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(seed)
    for _ in range(n):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.choice((0.6, 0.8, 1.0, 1.2, 1.8))
        a = rnd.randint(70, 220)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, a))
        if r >= 1.8:
            d.line((x - 7, y, x + 7, y), fill=(255, 255, 255, 90))
            d.line((x, y - 7, x, y + 7), fill=(255, 255, 255, 90))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(0.4)))
    img.alpha_composite(layer)


def _strength() -> float:
    """How much of the wallpaper shows (Settings, creator.json); 0.72 before Settings existed."""
    try:
        from creator.appearance import strength
        return strength()
    except Exception:
        return 0.55


def backdrop(size, picture: Image.Image | None) -> Image.Image:
    """The wallpaper (icons/background.*, else Video Maker's) washed in violet, darker on the left."""
    w, h = size
    base = sky(size)
    if picture is not None:
        s = max(w / picture.width, h / picture.height)
        p = picture.resize((int(picture.width * s) + 1, int(picture.height * s) + 1), Image.LANCZOS)
        x0 = (p.width - w) // 2
        p = p.crop((x0, 0, x0 + w, h)).convert("RGBA")
        base = Image.blend(base, p.filter(ImageFilter.GaussianBlur(2)), _strength())
    shade = Image.new("L", (w, 1))
    for x in range(w):
        shade.putpixel((x, 0), int(170 * max(0.0, 1 - x / (w * 0.75)) ** 1.4))
    base.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (w, h), v) for v in (14, 10, 40)],
                                              shade.resize((w, h)))))
    stars(base)
    return base


def wall_key() -> tuple:
    """Changes when Settings changes the backdrop (picture or brightness)."""
    try:
        from creator.appearance import wallpaper_key
        return wallpaper_key()
    except Exception:
        return ()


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
