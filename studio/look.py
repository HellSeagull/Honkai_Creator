"""The launcher look shared by every page of Honkai Studio: a launcher at night (violet sky, frosted glass,
white text, one yellow call to action).

Everything is drawn with Pillow onto one picture (Paint); text and icons stay canvas text so they are sharp.
"""
from __future__ import annotations

import random
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter


# ---- look: a launcher at night (violet sky, frosted glass, white text, one yellow call to action)
SKY_TOP, SKY_BOTTOM = (22, 18, 64), (58, 40, 128)
GLASS = (255, 255, 255, 24)
GLASS_EDGE = (255, 255, 255, 52)
SIDEBAR = (8, 6, 26, 150)
YELLOW, YELLOW_HI, YELLOW_INK = (255, 225, 74), (255, 236, 128), "#1c1a12"
GOLD = (246, 215, 122)
WHITE, DIM, FAINT = "#ffffff", "#cfc8f2", "#8f88b8"
UI = "Segoe UI"
UI_SEMI = "Segoe UI Semibold"
ICONS = "Segoe Fluent Icons"          # Windows 11 (Segoe MDL2 Assets has the same code points)
IC_MORE = {"cutout": "\ue8c6", "note": "\ue8d6", "left": "\ue76b", "up": "\ue70e", "down": "\ue70d", "close": "\ue711", "add": "\ue710", "right": "\ue76c", "delete": "\ue74d", "crop": "\ue7a8", "search": "\ue721", "clock": "\ue823"}
IC = {"folder": "", "refresh": "", "video": "", "card": "", "clips": "",
      "music": "", "render": "", "check": "", "play": "", "watch": "",
      "app": "", "warn": "", "edit": "", "done": "", "back": ""}

IC.update(IC_MORE)
SIDE_W = 84
YELLOW_HEX = "#ffe14a"
GOLD_HEX = "#f6d77a"
SS = 3                                 # supersampling for smooth edges


# ================================================================ drawing helpers

def _cached(fn):
    """Shapes depend only on their arguments: build each once (the returned image is never modified)."""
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


def _rr_mask_ss(size, r) -> Image.Image:
    w, h = size
    m = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def _rr_outline_ss(size, r, color, width=1) -> Image.Image:
    w, h = size
    m = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, outline=color, width=width * SS)
    return m.resize((w, h), Image.LANCZOS)


def _corners(full: Image.Image, w, h, c):
    """full: a small finished shape (2c × 2c); its four c × c corners and where they go in a w × h one."""
    return [(full.crop((0, 0, c, c)), (0, 0)), (full.crop((c, 0, 2 * c, c)), (w - c, 0)),
            (full.crop((0, c, c, 2 * c)), (0, h - c)), (full.crop((c, c, 2 * c, 2 * c)), (w - c, h - c))]


# A big panel's shape drawn 3× bigger took most of a page's first paint: only the corners need the smooth edge, so a
# small shape is drawn that way and its corners (and edges) are spread to the full size (the same pixels).
@_cached
def rr_mask(size, r) -> Image.Image:
    w, h = size
    c = r + 3                                      # the rounded part, plus the filter's reach
    if r <= 0 or 2 * c >= min(w, h):
        return _rr_mask_ss(size, r)
    m = Image.new("L", (w, h), 255)
    for im, at in _corners(_rr_mask_ss((2 * c, 2 * c), r), w, h, c):
        m.paste(im, at)
    return m


@_cached
def rr_outline(size, r, color, width=1) -> Image.Image:
    w, h = size
    c = r + width + 3
    if r <= 0 or 2 * c >= min(w, h):
        return _rr_outline_ss(size, r, color, width)
    full = _rr_outline_ss((2 * c, 2 * c), r, color, width)
    m = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    m.paste(full.crop((c, 0, c + 1, c)).resize((w - 2 * c, c)), (c, 0))             # top and bottom edges
    m.paste(full.crop((c, c, c + 1, 2 * c)).resize((w - 2 * c, c)), (c, h - c))
    m.paste(full.crop((0, c, c, c + 1)).resize((c, h - 2 * c)), (0, c))             # left and right edges
    m.paste(full.crop((c, c, 2 * c, c + 1)).resize((c, h - 2 * c)), (w - c, c))
    for im, at in _corners(full, w, h, c):
        m.paste(im, at)
    return m


def glass(bg: Image.Image, box, r=18, tint=GLASS, edge=GLASS_EDGE, blur=16):
    """Frosted panel: the backdrop under it blurred and lightened, rounded, with a faint rim."""
    x0, y0, x1, y1 = map(int, box)
    size = (x1 - x0, y1 - y0)
    if size[0] <= 2 or size[1] <= 2:
        return
    region = bg.crop((x0, y0, x1, y1))
    f = 4 if min(size) >= 64 else 1     # blur a quarter-size copy (looks the same behind frosted glass)
    if f > 1:
        small = region.resize((max(1, size[0] // f), max(1, size[1] // f)), Image.BILINEAR)
        region = small.filter(ImageFilter.GaussianBlur(blur / f)).resize(size, Image.BILINEAR)
    else:
        region = region.filter(ImageFilter.GaussianBlur(blur))
    region = Image.alpha_composite(region, Image.new("RGBA", size, tint))
    bg.paste(region, (x0, y0), rr_mask(size, r))
    bg.alpha_composite(rr_outline(size, r, edge), (x0, y0))


_rounded: dict = {}


def rounded_picture(img: Image.Image, size, r=12) -> Image.Image:
    """Cover-fit into size, rounded corners (kept: the same picture at the same size is reused)."""
    key = (id(img), tuple(size), r)
    hit = _rounded.get(key)
    if hit is not None and hit[0] is img:
        return hit[1]
    if len(_rounded) > 200:
        _rounded.clear()
    out = _rounded_picture(img, size, r)
    _rounded[key] = (img, out)
    return out


def _rounded_picture(img: Image.Image, size, r=12) -> Image.Image:
    w, h = size
    s = max(w / img.width, h / img.height)
    im = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
    im = im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(im.convert("RGBA"), (0, 0), rr_mask(size, r))
    return out


_tiles: dict = {}
_panels: dict = {}          # frosted panels already drawn (see Paint.glass)


def tile_picture(pic: Image.Image, size, R, dim=False) -> Image.Image:
    """A take's picture: rounded, darker at the bottom so the text reads (dimmed if not picked). Kept per size."""
    key = (id(pic), tuple(size), R, dim)
    hit = _tiles.get(key)
    if hit is not None and hit[0] is pic:
        return hit[1]
    t = _rounded_picture(pic, size, R)
    mask = rr_mask(size, R)
    clear = Image.new("RGBA", size, (0, 0, 0, 0))
    grad = Image.new("L", (1, 64))
    for yy in range(64):
        grad.putpixel((0, yy), int(235 * max(0.0, (yy / 63 - 0.35) / 0.65) ** 1.1))
    shade = Image.new("RGBA", size, (8, 6, 24, 0))
    shade.putalpha(grad.resize(size))
    t.alpha_composite(Image.composite(shade, clear, mask))
    if dim:
        t.alpha_composite(Image.composite(Image.new("RGBA", size, (10, 8, 30, 120)), clear, mask))
    if len(_tiles) > 200:
        _tiles.clear()
    _tiles[key] = (pic, t)
    return t


@_cached
def ribbon_band(w, h, fade) -> Image.Image:
    """The violet band under the title ribbon, fading out at both ends."""
    w, h = max(1, w), max(1, h)                      # a transient tiny window must not raise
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
    if ink_circle:   # the dark round "play" badge on the left, like a launcher's start button
        c = h * SS // 2
        rad = int(h * SS * 0.3)
        d.ellipse((c - rad + h * SS * 0.12, c - rad, c + rad + h * SS * 0.12, c + rad), fill=(28, 26, 18, 255))
    return big.resize((w, h), Image.LANCZOS)


def sky(size, seed=7) -> Image.Image:
    """Night gradient with stars and a few soft glows (used when no recording picture is ready)."""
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
        if r >= 1.8:    # a few four-point sparkles
            d.line((x - 7, y, x + 7, y), fill=(255, 255, 255, 90))
            d.line((x, y - 7, x, y + 7), fill=(255, 255, 255, 90))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(0.4)))
    img.alpha_composite(layer)


def _strength() -> float:
    """How much of the wallpaper shows (Settings, studio.json); 0.72 before Settings existed."""
    try:
        from studio.appearance import strength
        return strength()
    except Exception:
        return 0.55


def _wall_key() -> tuple:
    try:
        from studio.appearance import wallpaper_key
        return wallpaper_key()
    except Exception:
        return ()


_backdrops: dict = {}


def backdrop(size, picture: Image.Image | None, wallpaper=False) -> Image.Image:
    """The wallpaper (icons/background.*) or a recording frame, washed in violet, darker on the left where the text is.
    The last few are kept: every mode paints the same one, and making it is most of a page's first paint."""
    pic = None if picture is None else (picture.size, picture.mode, picture.resize((16, 9), Image.BOX).tobytes())
    key = (tuple(size), bool(wallpaper), _strength() if picture is not None and wallpaper else None, pic)
    got = _backdrops.get(key)
    if got is None:
        got = _make_backdrop(size, picture, wallpaper)
        if len(_backdrops) >= 3:
            _backdrops.pop(next(iter(_backdrops)), None)
        _backdrops[key] = got
    return got.copy()


def _make_backdrop(size, picture: Image.Image | None, wallpaper=False) -> Image.Image:
    w, h = size
    base = sky(size)
    if picture is not None:
        s = max(w / picture.width, h / picture.height)
        p = picture.resize((int(picture.width * s) + 1, int(picture.height * s) + 1), Image.LANCZOS)
        x0 = (p.width - w) // 2 if wallpaper else p.width - w    # a wallpaper stays centred
        p = p.crop((x0, 0, x0 + w, h)).convert("RGBA")
        if wallpaper:
            base = Image.blend(base, p.filter(ImageFilter.GaussianBlur(2)), _strength())
        else:
            base = Image.blend(base, p.filter(ImageFilter.GaussianBlur(6)), 0.42)
    shade = Image.new("L", (w, 1))
    for x in range(w):
        shade.putpixel((x, 0), int(170 * max(0.0, 1 - x / (w * 0.75)) ** 1.4))
    base.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (w, h), v) for v in (14, 10, 40)],
                                              shade.resize((w, h)))))
    stars(base)
    return base


@_cached
def circle_img(d, color) -> Image.Image:
    big = Image.new("RGBA", (d * SS, d * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse((0, 0, d * SS - 1, d * SS - 1), fill=color)
    return big.resize((d, d), Image.LANCZOS)


def fmt_score(v) -> str:
    return f"{v:,}".replace(",", " ") if v is not None else "?"


_FONTS: dict = {}


def font_of(size, weight=""):
    """The Tk font of canvas text (kept: measuring is called a lot)."""
    import tkinter.font as tkfont
    key = (size, weight == "semi")
    if key not in _FONTS:
        _FONTS[key] = tkfont.Font(family=UI_SEMI if weight == "semi" else UI, size=size)
    return _FONTS[key]


def fit_text(text: str, size, weight, px: float) -> str:
    """text cut with … to fit px screen pixels."""
    f = font_of(size, weight)
    if f.measure(text) <= px:
        return text
    base = text[:-2] if text.endswith(" …") else text
    lo, hi = 0, len(base)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if f.measure(base[:mid] + "…") <= px:
            lo = mid
        else:
            hi = mid - 1
    return base[:lo].rstrip() + "…"


class Paint:
    """Layout in 96-dpi units, drawn on a picture k times bigger (k = screen scaling, 1.5 at 150 %).
    Text and icons are canvas text (sharp), placed after the picture by flush()."""

    def __init__(self, img: Image.Image, k: float, base_key=None):
        self.img, self.k = img, k
        self.texts, self.icons = [], []
        self.ops: list = []                    # extra canvas items (sliders' knobs…): fn(canvas), after the text
        self.glass_boxes: list[tuple] = []     # every frosted panel, in pixels (a page slides its outer ones)
        # Frosted panels are the slow part. One whose area holds only the backdrop and earlier panels looks the
        # same as last time: its finished pixels are reused. Anything else drawn marks its area "dirty".
        self.base_key = base_key
        self.dirty: list[tuple] = []
        self.panels: list[tuple] = []          # (box, key) of the panels drawn so far

    def mark(self, x0, y0, x1, y1):
        self.dirty.append((x0, y0, x1, y1))

    def composite(self, im: Image.Image, x0=0, y0=0):
        """alpha_composite at pixel coordinates (marks the area)."""
        self.img.alpha_composite(im, (x0, y0))
        self.mark(x0, y0, x0 + im.width, y0 + im.height)

    def K(self, v) -> int:
        return int(round(v * self.k))

    def B(self, box) -> tuple:
        return tuple(self.K(v) for v in box)

    def glass(self, box, r=18, **kw):
        b = self.B(box)
        self.glass_boxes.append(b)
        over = lambda o: o[0] < b[2] and b[0] < o[2] and o[1] < b[3] and b[1] < o[3]
        if self.base_key is None or any(over(d) for d in self.dirty):
            glass(self.img, b, self.K(r), blur=self.K(16), **kw)
            self.mark(*b)
            return
        key = (self.base_key, b, self.K(r), tuple(sorted(kw.items())), tuple(k for o, k in self.panels if over(o)))
        hit = _panels.get(key)
        if hit is None:
            glass(self.img, b, self.K(r), blur=self.K(16), **kw)
            if len(_panels) > 120:
                _panels.clear()
            hit = _panels[key] = self.img.crop(b)
        else:
            self.img.paste(hit, b[:2])
        self.panels.append((b, key))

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

    # -- measuring (96-dpi units), so text never runs out of its box
    def tw(self, s: str, size=11, weight="") -> float:
        """Width of s in layout units, measured with the real font."""
        return font_of(size, weight).measure(s) / self.k

    def line_h(self, size=11, weight="") -> float:
        return font_of(size, weight).metrics("linespace") / self.k

    def wrap(self, s: str, size, weight, width, lines=0) -> list[str]:
        """s broken into lines no wider than width (words kept whole when they fit); with lines, at most that
        many, the last one cut with …"""
        out: list[str] = []
        for para in str(s).split("\n"):
            cur = ""
            for word in para.split(" "):
                trial = f"{cur} {word}" if cur else word
                if not cur or self.tw(trial, size, weight) <= width:
                    cur = trial
                else:
                    out.append(cur)
                    cur = word
            out.append(cur)
        out = [fit_text(l, size, weight, width * self.k) for l in out]
        if lines and len(out) > lines:
            out = out[:lines]
            out[-1] = fit_text(out[-1] + " …", size, weight, width * self.k)
        return out

    def text_h(self, s: str, size, weight, width, lines=0) -> float:
        return len(self.wrap(s, size, weight, width, lines)) * self.line_h(size, weight)

    def text(self, x, y, s, size=11, weight="", fill=WHITE, anchor="nw", width=0, lines=0):
        """Canvas text. width: wrap to it; lines: at most that many lines (the rest cut with …)."""
        if width and lines:
            s, width = "\n".join(self.wrap(s, size, weight, width, lines)), 0
        self.texts.append((self.K(x), self.K(y), s, (UI_SEMI if weight == "semi" else UI, size), fill, anchor,
                           self.K(width)))

    def icon(self, x, y, code, size=16, fill=WHITE):
        self.icons.append((self.K(x), self.K(y), IC.get(code, code), size, fill))

    def flush(self, cv: tk.Canvas):
        for x, y, s, font, fill, anchor, width in self.texts:
            cv.create_text(x, y, text=s, font=font, fill=fill, anchor=anchor, width=width or 0, tags=("t",))
        for x, y, code, size, fill in self.icons:
            cv.create_text(x, y, text=code, font=(ICONS, size), fill=fill, anchor="center", tags=("t",))
        for op in self.ops:
            op(cv)
