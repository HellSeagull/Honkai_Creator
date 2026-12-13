"""Recordings: the first step of making a video, in a game-launcher look.

Point it at the folder the recorder saves into. Every recording is read (videomaker.identify): team clips
go to their team, fights to their boss with their score, and the best take of each is picked (highest
score, then the newest). Click another take to use it instead, double-click to watch it.
"Make project" writes a .vmproj in the preset folder (intro, outro and music taken from that preset's last
project) and opens it in Video Maker.

Everything is drawn with Pillow onto one canvas (frosted panels, rounded pictures, the yellow button);
text stays as canvas text so it is sharp.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from . import cardstep as cs
from . import identify as idf
from . import cleanup, youtube
from . import description
from .engine import (CODECS, AUDIO_EXT, IMAGE_EXT, VIDEO_EXT, Cancelled, Renderer, output_for, plan)
from .engine import PresetBook, Project, default_rules_path, output_default, probe, scan_folder, videos_dir
from .musicpicker import UserConfig
from .rules import MUSIC_DURING, SECTIONS, during_sections, parse_repeat
from creator.canvaspage import CanvasPage, Slider, hue_track
from creator.switcher import draw_switch

APP_DIR = Path(__file__).resolve().parent.parent
THUMBS = APP_DIR / "study" / "cache" / "thumbs"
RECORDER_CONFIG = APP_DIR / "Recorder" / "config.json"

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
IC_MORE = {"cutout": "\ue8c6", "note": "\ue8d6", "left": "\ue76b", "up": "\ue70e", "down": "\ue70d", "close": "\ue711", "add": "\ue710", "right": "\ue76c", "delete": "\ue74d", "crop": "\ue7a8"}
IC = {"folder": "", "refresh": "", "video": "", "card": "", "clips": "",
      "music": "", "render": "", "check": "", "play": "", "watch": "",
      "app": "", "warn": "", "edit": "", "done": "", "back": ""}

IC.update(IC_MORE)
SIDE_W = 84
SIDE_COL = 380                         # the right column of a page (notices, tools)
YELLOW_HEX = "#ffe14a"
GOLD_HEX = "#f6d77a"
STEPS = [("video", "Recordings"), ("card", "Card"), ("clips", "Clips"), ("music", "Music"), ("render", "Render"), ("done", "Done")]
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
        grad.putpixel((0, yy), int(205 * max(0.0, (yy / 63 - 0.35) / 0.65) ** 1.3))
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
    """How much of the wallpaper shows (Settings, creator.json); 0.72 before Settings existed."""
    try:
        from creator.appearance import strength
        return strength()
    except Exception:
        return 0.55


def _wall_key() -> tuple:
    try:
        from creator.appearance import wallpaper_key
        return wallpaper_key()
    except Exception:
        return ()


def backdrop(size, picture: Image.Image | None, wallpaper=False) -> Image.Image:
    """The wallpaper (icons/background.*) or a recording frame, washed in violet, darker on the left where the text is."""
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


# ================================================================ model

@dataclass
class Rec:
    path: str
    ident: idf.Identity | None = None
    thumb: str = ""
    mtime: float = 0.0


@dataclass
class Slot:
    """One place in the video: a team's presentation clip, or a fight."""
    key: str
    title: str
    kind: str                 # team / fight
    takes: list[Rec] = field(default_factory=list)
    chosen: str = ""          # path


def boss_name(ident) -> str:
    """The fight's boss, as the takes are grouped by it: the card's / boss list's name, else the OCR's, cleaned
    (a stray "•" from the phase dots must not make a second fight of the same boss)."""
    return idf.clean_name(ident.boss or ident.boss_read or "")


def take_rank(r) -> tuple:
    """Best take first: a run that reached its results screen beats any unfinished one (an unfinished
    take's HUD can show a higher number than the final one, e.g. SUPERSTRING's Bonus Pts count down),
    then the score, then the newest."""
    return (bool(r.ident.finished), r.ident.score or 0, r.mtime)


def default_take(slot: Slot) -> str:
    if not slot.takes:
        return ""
    if slot.kind == "fight":
        return max(slot.takes, key=take_rank).path
    return max(slot.takes, key=lambda r: r.mtime).path


GAMES = [("BH3", "Honkai Impact 3rd"), ("StarRail", "Star Rail")]   # recorder sub-folder (game exe), label


def short_path(p) -> str:
    parts = Path(p).parts
    return str(p) if len(parts) <= 4 else "…\\" + "\\".join(parts[-2:])


def recorder_settings() -> dict:
    try:
        return json.loads(RECORDER_CONFIG.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def recorder_base() -> str:
    """The folder the recorder saves clips in (its config.json's output_dir; one sub-folder per game)."""
    return str(Path(recorder_settings().get("output_dir") or Path.home() / "Videos" / "Honkai Recorder"))


def set_recorder_base(folder: str) -> str:
    """Change where the recorder saves clips. A running recorder picks it up at its next save.
    Returns an error message, or ""."""
    if RECORDER_CONFIG.exists():
        try:
            cfg = json.loads(RECORDER_CONFIG.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            return f"Recorder\\config.json can't be read ({e}): fix it first."
        except OSError as e:
            return f"Recorder\\config.json can't be read: {e}"
    else:
        cfg = {}
    cfg["output_dir"] = str(Path(folder))
    try:
        RECORDER_CONFIG.write_text(json.dumps(cfg, indent=4), encoding="utf-8")
    except OSError as e:
        return f"Recorder\\config.json can't be written: {e}"
    return ""


def recorder_folder(exe: str = "BH3") -> str:
    """Where the recorder saves this game's clips: <output_dir>\\<exe> (its config.json)."""
    try:
        cfg = json.loads(RECORDER_CONFIG.read_text(encoding="utf-8-sig"))
        base = Path(cfg.get("output_dir") or Path.home() / "Videos")
        return str(base / exe) if cfg.get("organize_by_app", True) else str(base)
    except Exception:
        return str(Path.home() / "Videos" / exe)


def thumb_for(rec: Rec) -> str:
    """A picture of the recording: fights at 40 %, team screens at 30 %, cached."""
    THUMBS.mkdir(parents=True, exist_ok=True)
    st = Path(rec.path).stat()
    out = THUMBS / (hashlib.md5(f"{rec.path}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:16] + ".jpg")
    if not out.exists():
        dur = rec.ident.duration if rec.ident else 0
        at = dur * (0.3 if rec.ident and rec.ident.kind == "team" else 0.4)
        img = idf.grab(rec.path, at)
        if img is None:
            return ""
        img.resize((640, 360), Image.LANCZOS).save(out, quality=88)
    return str(out)


def fmt_len(sec: float) -> str:
    m, s_ = divmod(max(0.0, sec), 60)
    return f"{int(m)}:{s_:04.1f}"


def clip_thumb(path: str, at: float) -> str:
    """A picture of any video at `at` seconds, cached like the takes' pictures."""
    THUMBS.mkdir(parents=True, exist_ok=True)
    st = Path(path).stat()
    out = THUMBS / (hashlib.md5(f"{path}|{st.st_size}|{int(st.st_mtime)}|clip".encode()).hexdigest()[:16] + ".jpg")
    if not out.exists():
        img = idf.grab(path, at)
        if img is None:
            return ""
        img.resize((640, 360), Image.LANCZOS).save(out, quality=88)
    return str(out)


# ================================================================ window

# the Card step's page (needs the drawing helpers above, so it is imported here)
from .tgpage import PANEL_TINT, TemplatePage   # noqa: E402

PRESET_NAMES = {"MEMORIAL": "Memorial Arena", "SUPERSTRING": "Superstring", "STARWARD": "Starward",
                "ANOMALY": "Anomaly Arbitration"}


class Recordings(TemplatePage, CanvasPage, tk.Frame):
    """Video Maker mode of Honkai Creator (creator.shell): Recordings -> Card -> Clips -> Music -> Render -> Done."""
    def __init__(self, master, folder: str | None = None):
        super().__init__(master, bg="#120e30")
        self.shell = master
        self.keys: list[tuple[str, callable]] = []        # bound on the window while this mode is shown
        self.k = max(1.0, self.winfo_fpixels("1i") / 96)    # screen scaling (1.5 at 150 %)
        self.cfg = UserConfig()
        self.book = PresetBook(default_rules_path())
        self.dj = self.book.description(self.book.names[0])[0].get("descriptions_json")
        self.folder = folder or self.cfg.data.get("inbox_folder") or recorder_folder()
        self.recs: dict[str, Rec] = {}
        self.choices: dict[str, str] = {}         # slot key -> chosen path (user clicks)
        self.queue: queue.Queue = queue.Queue()     # read takes, worker -> window
        self.jobs: queue.Queue = queue.Queue()      # takes to read, window -> worker
        self.gen = 0
        self.pending = 0
        self.message = ""
        self.hits: list[tuple[tuple, callable, callable | None]] = []
        self.hover_key = None
        self._photo = None                          # keep the PhotoImage alive
        self._bg_cache: tuple | None = None
        self._pics: dict[str, Image.Image] = {}
        self.page = "video"                          # "video" (Recordings), "card" or "done"
        self.takes_open = None                       # slot key whose full take list is shown
        self.take_page = 0
        self.calls: queue.Queue = queue.Queue()      # work threads -> window (callables)
        self.draft: cs.Draft | None = None
        self.draft_key = None
        self.widgets: list[tuple[tk.Widget, tuple]] = []   # (widget, box) placed on the canvas this redraw
        self.card_state = "edit"                     # edit | busy | done
        self.card_out = ""                           # the card just made
        self.card_error = ""
        self.project_path = ""                       # the .vmproj made by Make project
        self.done_opts = {"move": True, "used": True, "others": True, "loose": False}
        self.cleaning = False
        self.uploading = ""                          # "Uploading… 42 %" while a YouTube upload runs
        self.up_prog = (0.0, "")                      # (fraction, "120 MB of 451 MB · …")
        self.up_cancel: threading.Event | None = None
        # Clips page: the project file, its media facts (length, picture) read in the background
        self.cproj: Project | None = None
        self.cproj_key = ("", 0.0)
        self.cinfo: dict = {}
        self.cthumb: dict = {}
        self.cbusy = False
        self.clips_scroll = 0.0
        self._fonts: dict = {}
        self.sentries: dict = {}                     # Music / Render pages: number fields of the settings
        self.pk: dict | None = None                  # the music picker, open over the Music page
        self.sheet = None                            # the ✎ rules sheet, over the Clips / Music page
        self.rendering = False
        self.renderer: Renderer | None = None
        self.rprog = (0.0, "")
        self._final_thumbs: dict[str, str] = {}
        self.tg_init()

        self.cv = tk.Canvas(self, highlightthickness=0, bd=0, bg="#120e30")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.redraw_later())
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<MouseWheel>", self.on_wheel)
        self.init_canvas_page()
        self.watch_settings()
        self.keys += [("<F5>", lambda e: self.load(self.folder)),
                      ("<Escape>", lambda e: self.close_sheet() if self.sheet else self.tg_escape() or (self.close_picker() if self.pk
                                                                   else self.close_takes())),
                      ("<Control-o>", lambda e: self.pick_folder())]
        threading.Thread(target=self.worker, daemon=True).start()
        self.after(60, lambda: self.load(self.folder))
        self.after(100, self.poll)
        self.after(self.WATCH_MS, self.watch)

    # ------------------------------------------------------------ settings files: read again when they change
    def watch_settings(self):
        """rules.json, user_settings.json, the recorder's and the Template Generator's settings: a change on disk
        (an editor, the ✎ pop-up) is picked up within a second, no reload button."""
        from creator.watch import watch

        def rules_changed():
            try:
                self.book = PresetBook(default_rules_path())
                self._rules_mt = None
                self.say("rules.json changed: read again.")
            except Exception as e:
                self.say(f"⚠ rules.json can't be read ({e}); the last good rules stay in use.")

        def settings_changed():
            if self.cfg.reload():
                self.say("user_settings.json changed: read again.")

        def tg_changed():
            self._tg_check = (None, None)
            self.redraw_later()

        watch(self, default_rules_path(), rules_changed)
        watch(self, self.cfg.path, settings_changed)
        watch(self, RECORDER_CONFIG, self.redraw_later)
        if self.dj:
            watch(self, self.dj, tg_changed)

    def say(self, message: str):
        self.message = message
        self.redraw_later()

    # ------------------------------------------------------------ loading + watching
    # The folder is watched every 2 s. A take is read once it is complete: the recorder writes
    # "<video>.json" right after the video is finished; a file without one (copied by hand, older
    # recordings) counts as complete when its size hasn't changed for a few seconds.
    WATCH_MS = 2000

    def load(self, folder: str):
        self.gen += 1                       # results of the previous folder are dropped
        self.folder = folder
        self.cfg.data["inbox_folder"] = folder
        self.cfg.save()
        self.recs.clear()
        self.choices.clear()
        self.sizes: dict[str, int] = {}
        self.pending = 0
        self.first_scan = True
        self.scan()
        self.message = (f"Reading {self.pending} recordings…" if self.pending
                        else "No recordings in this folder yet. New takes appear here as you save them.")
        self.redraw()

    def scan(self) -> bool:
        """Pick up new complete takes, drop deleted ones. True if anything changed."""
        folder = Path(self.folder)
        try:
            # newest first: the last take is usually the run that counts, so it is read first
            files = sorted((p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT and p.is_file()),
                           key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            files = []
        names = {str(p) for p in files}
        changed = False
        for gone in [k for k in self.recs if k not in names]:
            del self.recs[gone]
            changed = True
        now = time.time()
        for p in files:
            k = str(p)
            if k in self.recs:
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            sidecar = p.with_suffix(".json").exists()
            steady = self.sizes.get(k) == st.st_size and now - st.st_mtime > 4
            old = self.first_scan and now - st.st_mtime > 30
            self.sizes[k] = st.st_size
            if not (sidecar or steady or old):
                continue                    # still being written
            self.recs[k] = Rec(k, mtime=st.st_mtime)
            self.pending += 1
            self.jobs.put((self.gen, k))
            changed = True
            if not self.first_scan:
                self.message = f"New take: {p.name}, reading it…"
        self.first_scan = False
        return changed

    def watch(self):
        if self.scan():
            self.redraw()
        self.after(self.WATCH_MS, self.watch)

    def worker(self):
        """One reader thread for the whole session (the OCR engine lives in it)."""
        while True:
            gen, p = self.jobs.get()
            if gen != self.gen:
                continue
            try:
                ident = idf.identify(p, None, self.cfg.card_folder, self.dj)
                rec = Rec(p, ident, mtime=Path(p).stat().st_mtime)
                rec.thumb = thumb_for(rec)
            except Exception as e:  # keep going: one bad file must not stop the others
                rec = Rec(p, idf.Identity(p, notes=[f"error: {e}"]), mtime=0)
            self.queue.put((gen, rec))

    def poll(self):
        while True:
            try:
                self.calls.get_nowait()()
            except queue.Empty:
                break
        changed = False
        while True:
            try:
                gen, rec = self.queue.get_nowait()
            except queue.Empty:
                break
            if gen != self.gen or rec.path not in self.recs:
                continue
            self.recs[rec.path] = rec
            self.pending = max(0, self.pending - 1)
            changed = True
        if changed:
            done = len(self.recs) - self.pending
            if self.page == "video":
                self.message = f"Reading recordings… {done}/{len(self.recs)}" if self.pending else self.summary()
            self.redraw()
        self.after(120, self.poll)

    def switch_game(self, exe: str):
        folder = recorder_folder(exe)
        if os.path.normcase(folder) != os.path.normcase(self.folder):
            self.load(folder)

    # ------------------------------------------------------------ grouping
    def card(self) -> idf.Card | None:
        paths = [r.ident.card for r in self.recs.values() if r.ident and r.ident.card]
        return idf.read_card(self._most(paths, lambda r: r.ident.card)) if paths else None

    def _most(self, values: list, of) -> str:
        """The value most recordings have; a tie goes to the newest recording's (always the same pick: a set's
        order changes from one start to the next)."""
        best = max(map(values.count, set(values)))
        tied = {v for v in set(values) if values.count(v) == best}
        newest = sorted((r for r in self.recs.values() if r.ident and of(r) in tied), key=lambda r: (r.mtime, r.path))
        return of(newest[-1]) if newest else sorted(tied)[0]

    def slots(self) -> tuple[list[list[Slot]], list[Rec]]:
        """Columns of slots (one column per team, or per boss) and the recordings that fit nowhere."""
        card = self.card()
        read = [r for r in self.recs.values() if r.ident]
        used, cols = set(), []
        if card and card.teams:
            for t in sorted(card.teams):
                boss = card.fights[t - 1][0] if t - 1 < len(card.fights) else f"Fight {t}"
                team = Slot(f"team{t}", f"Team {t}", "team",
                            [r for r in read if r.ident.kind == "team" and r.ident.team == t])
                fight = Slot(f"fight{t}", boss, "fight",
                             [r for r in read if r.ident.kind == "fight" and r.ident.team == t])
                cols.append([team, fight])
        elif self.preset() == "STARWARD":
            for i, (b, takes) in enumerate(self.boss_runs(read)):
                cols.append([Slot(f"fight:{b}:{i}", b, "fight", takes)])
        else:
            bosses = []
            for r in read:
                if r.ident.kind == "fight" and boss_name(r.ident):
                    b = boss_name(r.ident)
                    if b not in bosses:
                        bosses.append(b)
            bosses.sort(key=self.fight_order)   # recording order, except Anomaly: Knights 1-4 then the King
            for b in bosses:
                cols.append([Slot(f"fight:{b}", b, "fight",
                                  [r for r in read if r.ident.kind == "fight" and boss_name(r.ident) == b])])
        for col in cols:
            for s in col:
                s.chosen = self.choices.get(s.key) if self.choices.get(s.key) in {t.path for t in s.takes} \
                    else default_take(s)
                used.update(t.path for t in s.takes)
        loose = [r for r in self.recs.values() if r.ident and r.path not in used]
        return cols, loose

    @staticmethod
    def boss_runs(read: list) -> list[tuple[str, list]]:
        """Starward: one column per fight, in recording order. The same boss can be fought twice (fight 1 and
        fight 3), so takes are grouped in runs: a boss seen again after another boss starts a new fight.
        More than 3 runs (a misread in the middle) -> back to one column per boss."""
        fights = sorted((r for r in read if r.ident.kind == "fight" and boss_name(r.ident)),
                        key=lambda r: r.mtime)
        runs: list[tuple[str, list]] = []
        for r in fights:
            b = boss_name(r.ident)
            if runs and runs[-1][0] == b:
                runs[-1][1].append(r)
            else:
                runs.append((b, [r]))
        if len(runs) > 3:
            merged: dict[str, list] = {}
            for b, takes in runs:
                merged.setdefault(b, []).extend(takes)
            runs = list(merged.items())
        return runs

    def fight_order(self, boss: str) -> tuple:
        """Anomaly: the rotation's Knights in the order of the preset's "knights" (rules.json), then the King
        (the Template Generator's HSR "king"). Others keep their recording order."""
        first = min((r.mtime for r in self.recs.values() if r.ident and boss_name(r.ident) == boss),
                    default=0)
        if self.preset() != "ANOMALY":
            return (0, first)
        try:
            king = json.loads(Path(self.dj).read_text(encoding="utf-8"))["Values"]["HSR"]["king"]
        except Exception:
            king = ""
        if king and idf.similar(boss, king) >= 0.9:
            return (2, first)
        knights = self.book.description("ANOMALY")[0].get("knights", [])
        knight = next((i for i, k in enumerate(knights) if idf.similar(boss, k) >= 0.9), None)
        return (0, knight, first) if knight is not None else (1, first)

    def summary(self) -> str:
        cols, loose = self.slots()
        missing = [s.title for c in cols for s in c if not s.takes]
        if not cols:
            return "Nothing recognised yet. Is this the recorder's folder?"
        if missing:
            return "Missing: " + ", ".join(missing)
        return "Everything is here. Check the picks, then make the project." + \
            (f"  ({len(loose)} other files ignored)" if loose else "")

    # ------------------------------------------------------------ drawing
    def redraw_later(self):
        if getattr(self, "_job", None):
            self.after_cancel(self._job)
        self._job = self.after(10, self.redraw)

    def picture(self, path: str) -> Image.Image | None:
        if not path:
            return None
        try:
            key = f"{path}|{os.path.getmtime(path)}"
        except OSError:
            return None
        if key not in self._pics:
            try:
                self._pics[key] = Image.open(path).convert("RGB")
            except OSError:
                return None
        return self._pics[key]

    def base(self, W, H) -> Image.Image:
        """Backdrop + sidebar at the real pixel size, rebuilt only when the size or the picture changes."""
        wall = next((str(f) for f in sorted((APP_DIR / "icons").glob("background.*"))
                     if f.suffix.lower() in (".webp", ".png", ".jpg", ".jpeg")), "")
        if wall:
            pic = wall
        else:                                      # no wallpaper: the best fight of the recordings
            fights = [r for r in self.recs.values() if r.ident and r.ident.kind == "fight" and r.thumb]
            pic = max(fights, key=take_rank).thumb if fights else ""
        key = (W, H, pic, _wall_key())
        if not self._bg_cache or self._bg_cache[0] != key:
            img = backdrop((W, H), self.picture(pic), wallpaper=bool(wall))
            sw = round(SIDE_W * self.k)
            img.alpha_composite(Image.new("RGBA", (sw, H), SIDEBAR), (0, 0))
            img.alpha_composite(Image.new("RGBA", (1, H), (255, 255, 255, 30)), (sw, 0))
            self._bg_cache = (key, img)
        return self._bg_cache[1].copy()

    def redraw(self):
        self._job = None
        if self.defer_paint():
            return
        W, H = max(self.cv.winfo_width(), 400), max(self.cv.winfo_height(), 300)
        self.begin_paint()
        p = Paint(self.base(W, H), self.k, self._bg_cache[0] if self._bg_cache else None)
        self.layout(p, W / self.k, H / self.k)
        if self.sheet is not None:
            self.sheet.draw(self, p, W / self.k, H / self.k)
        self.present(p, self._bg_cache[1] if self._bg_cache else None)

    def layout(self, p: "Paint", w: float, h: float):
        """Everything below is in 96-dpi units; Paint scales it to the screen."""
        # sidebar: the mode switcher (Honkai Creator) + the steps
        draw_switch(self, p, "video")
        for i, (ic, name) in enumerate(STEPS):
            cy = 132 + i * 80
            active = ic == self.page
            here = True
            self.hits.append(((0, cy - 34, SIDE_W, cy + 46),
                              (lambda pg=ic: self.show_page(pg)) if here else self.later_steps, f"step:{ic}"))
            if not active and self.hover_key == f"step:{ic}":
                p.circle(SIDE_W / 2, cy, 50, (255, 255, 255, 28))
            if active:
                p.outline((SIDE_W / 2 - 25, cy - 25, SIDE_W / 2 + 25, cy + 25), 25, GOLD + (255,), 2)
                p.rect((0, cy - 16, 3, cy + 16), GOLD + (255,))
            p.icon(SIDE_W / 2, cy, ic, 16, WHITE if active else FAINT)
            p.text(SIDE_W / 2, cy + 31, name, 8, fill=DIM if active else FAINT, anchor="n")

        card = self.card()
        cols, loose = self.slots()
        if self.page == "card":
            self.sync_draft(cols)
        x0 = 128
        # title with a soft violet drop, then the ✦ ribbon on a band that fades out at both ends
        p.text(x0 + 2, 34, self.headline(), 30, "semi", fill="#2a1f66")
        p.text(x0, 32, self.headline(), 30, "semi")
        band_w, band_h, by = 600, 36, 104
        p.paste(ribbon_band(p.K(band_w), p.K(band_h), p.K(90)), x0 - 10, by)
        parts = (self.card_ribbon() if self.page == "card" else self.done_ribbon(cols) if self.page == "done"
                 else self.clips_ribbon(cols) if self.page == "clips" else self.music_ribbon(cols) if self.page == "music"
                 else self.render_ribbon(cols) if self.page == "render"
                 else self.ribbon_parts(card, cols))
        p.text(x0 - 10 + band_w / 2, by + band_h / 2, "    ✦    ".join(parts), 11, "semi", anchor="center")

        # round buttons, top right
        for i, (ic, fn) in enumerate((("folder", self.pick_folder),)):     # (no refresh: the folder is watched)
            cx, cy = w - 46 - i * 58, 44
            hot = self.hover_key == f"top{i}"
            p.circle(cx, cy, 42, (255, 255, 255, 60 if hot else 34))
            p.icon(cx, cy, ic, 13)
            self.hits.append(((cx - 21, cy - 21, cx + 21, cy + 21), fn, f"top{i}"))
        # game switch: two pills, the active one filled
        gx = w - 102                                  # left of the folder button
        for exe, label in reversed(GAMES):
            tw = 26 + p.tw(label, 10, "semi")
            active = os.path.normcase(recorder_folder(exe)) == os.path.normcase(self.folder)
            hot = self.hover_key == f"game:{exe}"
            box = (gx - tw, 28, gx, 60)
            if active:
                p.pill(box, (255, 255, 255, 235))
            else:
                p.glass(box, 16, tint=(255, 255, 255, 46 if hot else 22))
            p.text(gx - tw / 2, 44, label, 10, "semi", fill="#1c1838" if active else WHITE, anchor="center")
            self.hits.append((box, lambda e=exe: self.switch_game(e), f"game:{exe}"))
            gx -= tw + 10
        if not any(os.path.normcase(recorder_folder(e)) == os.path.normcase(self.folder) for e, _ in GAMES):
            p.text(gx - 6, 44, self.short_folder(), 9, fill=FAINT, anchor="e")

        if self.page == "card":
            return self.layout_card(p, w, h)
        if self.page == "done":
            return self.layout_done(p, w, h, cols, loose)
        if self.page == "clips":
            return self.layout_clips(p, w, h, cols)
        if self.page == "music":
            return self.layout_music(p, w, h, cols)
        if self.page == "render":
            return self.layout_render(p, w, h, cols)

        # the takes on the left (down to the bottom), a column on the right for notices (and later tools)
        side = self.side_box(w, h)
        px0, py0, px1, py1 = 120, 160, side[0] - 20, h - 24
        p.glass((px0, py0, px1, py1), 20)
        if cols:
            self.draw_columns(p, card, cols, (px0 + 22, py0 + 18, px1 - 22, py1 - 18))
        else:
            p.text((px0 + px1) / 2, (py0 + py1) / 2, self.message or "…", 13, "semi", fill=DIM, anchor="center",
                   width=px1 - px0 - 80, lines=3)

        # notices: right column
        self.notices(p, w, h, box=side, extra=[
            ("Not used: " + ", ".join(Path(r.path).name for r in loose)) if loose else ""])

        # the yellow button + the round one next to it (card folder)
        ready = bool(cols) and not self.pending and all(s.takes for c in cols for s in c)
        if card or not cols:
            bx, by, bw, bh = self.big_button(p, w, h, "Make project", self.make_project if ready else self.not_ready,
                                             ready)
        else:   # no card for this run yet: the next step is the card
            bx, by, bw, bh = self.big_button(p, w, h, "Next: Card", lambda: self.show_page("card"), ready, "next")
        self.round_button(p, w - 36 - 37, by + bh / 2, "card", self.open_card_folder, "cards")
        slot = next((s for c in cols for s in c if s.key == self.takes_open), None)
        if slot:
            self.draw_take_list(p, w, h, slot)
        else:
            self.takes_open = None

    def side_box(self, w, h) -> tuple:
        """The right column (Recordings): under the top bar, above the yellow button."""
        return (w - 36 - SIDE_COL, 160, w - 36, h - 24 - 74 - 12 - 18)

    def notices(self, p, w, h, text=None, box=None, extra: list[str] = ()):
        """The Notices panel (bottom left, or box). Every line is kept inside it: what doesn't fit ends with …"""
        nx0, ny0, nx1, ny1 = box or (120, h - 122, min(720, w - 470), h - 24)
        p.glass((nx0, ny0, nx1, ny1), 16, tint=(10, 8, 30, 90))
        p.text(nx0 + 22, ny0 + 10, "Notices", 12, "semi")
        p.rect((nx0 + 23, ny0 + 37, nx0 + 41, ny0 + 40), YELLOW + (255,))
        tw, y, bottom = nx1 - nx0 - 44, ny0 + 47, ny1 - 6
        for i, (s, size, fill) in enumerate([(self.message if text is None else text, 10, DIM)]
                                            + [(e, 9, FAINT) for e in extra if e]):
            lh = p.line_h(size)
            room = int((bottom - y) // lh)
            if room < 1 or not s:
                continue
            lines = p.wrap(s, size, "", tw, room)
            p.text(nx0 + 22, y, "\n".join(lines), size, fill=fill)
            y += len(lines) * lh + 6
        return nx0, ny0, nx1, ny1

    def big_button(self, p, w, h, label, fn, ready=True, key="make"):
        """The yellow launcher button, bottom right (left of the round button)."""
        bh = 74
        bw = SIDE_COL - 74 - 18                    # exactly under the right column: never over the main panel
        bx, by = w - 36 - 74 - 18 - bw, h - 24 - bh - 12
        hot = self.hover_key == key
        color = ((YELLOW_HI if hot else YELLOW) + (255,)) if ready else (120, 112, 150, 255)
        p.pill((bx, by, bx + bw, by + bh), color, ink_circle=True)
        p.icon(bx + bh / 2 + bh * 0.12, by + bh / 2, "play", 13, YELLOW_HEX if ready else "#8a84a8")
        size = next((sz for sz in (17, 15, 13, 12) if p.tw(label, sz, "semi") <= bw - bh - 20), 12)
        p.text(bx + bh + (bw - bh) / 2 - 6, by + bh / 2, self.fit(label, size, "semi", bw - bh - 20), size, "semi",
               fill=YELLOW_INK if ready else "#3b3656", anchor="center")
        self.hits.append(((bx, by, bx + bw, by + bh), fn, key))
        return bx, by, bw, bh

    def round_button(self, p, cx, cy, icon, fn, key):
        p.circle(cx, cy, 74, (40, 36, 70, 235 if self.hover_key == key else 200))
        p.icon(cx, cy, icon, 17, WHITE if self.hover_key == key else DIM)
        self.hits.append(((cx - 37, cy - 37, cx + 37, cy + 37), fn, key))

    def draw_columns(self, p, card, cols, box):
        x0, y0, x1, y1 = box
        gap = 22
        n = len(cols)
        cw = min((x1 - x0 - gap * (n - 1)) / n, 760)       # one lone fight doesn't fill the whole panel (left)
        head, space = 28, 16
        rows = max(len(c) for c in cols)
        chips = 60 if any(len(s.takes) > 1 for c in cols for s in c if s.kind == "fight") else 0
        avail = (y1 - y0) - rows * head - (rows - 1) * space - chips
        cap = cw * 9 / 16
        if rows == 2:
            team_h = min(avail * 0.44, cap)
            fight_h = min(avail - team_h, cap)
        else:
            team_h, fight_h = 0, min(avail, cap)
        for ci, col in enumerate(cols):
            cx = x0 + ci * (cw + gap)
            y = y0
            for slot in col:
                is_team = slot.kind == "team"
                p.text(cx + 2, y, slot.title.upper() if is_team else slot.title, 10 if is_team else 12, "semi",
                       fill=GOLD_HEX if is_team else WHITE)
                count = f"{len(slot.takes)} take{'s' if len(slot.takes) != 1 else ''}" if slot.takes else "missing"
                p.text(cx + cw - 2, y + 3, count, 9, fill=FAINT if slot.takes else "#ff9f9f", anchor="ne")
                y += head
                if is_team:
                    names = card.teams.get(int(slot.key[4:]), []) if card else []
                    self.draw_team(p, slot, names, cx, y, cw, team_h)
                    y += team_h + space
                else:
                    self.draw_fights(p, slot, cx, y, cw, fight_h)

    def draw_team(self, p, slot, names, x, y, w, th):
        chosen = next((r for r in slot.takes if r.path == slot.chosen), None)
        box = (x, y, x + w, y + th)
        self.tile(p, chosen, box, selected=bool(chosen))
        if chosen:
            label = ", ".join(names) or ", ".join(chosen.ident.chars[:3]) or "Team screen"
            p.text(x + 14, y + th - 12, label, 10, "semi", anchor="sw", width=w - 28)
            self.hits.append((box, lambda s=slot, r=chosen: self.choose(s, r), ("tile", chosen.path)))
        else:
            p.text(x + w / 2, y + th / 2, "No team clip yet", 10, fill=FAINT, anchor="center")

    def draw_fights(self, p, slot, x, y, w, th):
        takes = sorted(slot.takes, key=take_rank, reverse=True)
        if not takes:
            p.glass((x, y, x + w, y + th), 14, tint=(0, 0, 0, 40))
            p.text(x + w / 2, y + th / 2, "No fight recorded yet", 10, fill=FAINT, anchor="center")
            return
        chosen = next(r for r in takes if r.path == slot.chosen)
        box = (x, y, x + w, y + th)
        self.tile(p, chosen, box, selected=True)
        sc = chosen.ident.score
        big = fmt_score(sc) if sc is not None or chosen.ident.game != "HSR" else chosen.ident.mode
        p.text(x + 14, y + th - 32, big, 20 if sc is not None else 15, "semi", anchor="sw")
        p.text(x + 14, y + th - 12, self.take_line(chosen), 9, fill=DIM, anchor="sw")
        self.hits.append((box, lambda s=slot, r=chosen: self.choose(s, r), ("tile", chosen.path)))
        # the other takes: a row of chips, best score first
        others = [r for r in takes if r is not chosen]
        y += th + 10
        chip_w, chip_h = 88, 50
        per_row = max(1, int((w + 8) // (chip_w + 8)))
        for i, r in enumerate(others[:per_row]):
            bx = x + i * (chip_w + 8)
            if i == per_row - 1 and len(others) > per_row:
                hot = self.hover_key == f"more:{slot.key}"
                p.glass((bx, y, bx + chip_w, y + chip_h), 10, tint=(255, 255, 255, 60 if hot else 30))
                p.text(bx + chip_w / 2, y + chip_h / 2, f"+{len(others) - per_row + 1} more", 9, "semi",
                       fill=WHITE if hot else DIM, anchor="center")
                self.hits.append(((bx, y, bx + chip_w, y + chip_h), lambda k=slot.key: self.open_takes(k),
                                  f"more:{slot.key}"))
                break
            self.tile(p, r, (bx, y, bx + chip_w, y + chip_h), selected=False, r=10,
                      dim=self.hover_key != ("tile", r.path))
            p.text(bx + chip_w / 2, y + chip_h - 5, fmt_score(r.ident.score), 9, "semi", anchor="s")
            self.hits.append(((bx, y, bx + chip_w, y + chip_h), lambda s=slot, rr=r: self.choose(s, rr),
                              ("tile", r.path)))

    def open_takes(self, key):
        self.takes_open, self.take_page = key, 0
        self.redraw()

    def close_takes(self):
        if self.takes_open:
            self.takes_open = None
            self.redraw()

    def draw_take_list(self, p, w, h, slot):
        """Every take of one fight (or team), best score first, over the page. Click one to use it."""
        p.composite(Image.new("RGBA", p.img.size, (6, 4, 20, 150)))
        p.texts.clear()                     # the page's text is canvas text, drawn on top: drop it under the list
        p.icons.clear()
        self.hits.append(((0, 0, w, h), self.close_takes, "shade"))       # click outside: close
        takes = sorted(slot.takes, key=take_rank, reverse=True)
        x0, y0, x1, y1 = 150, 70, w - 60, h - 50
        p.glass((x0, y0, x1, y1), 22, tint=(24, 18, 60, 200))
        self.hits.append(((x0, y0, x1, y1), lambda: None, "takes"))       # clicks inside don't close
        p.text(x0 + 28, y0 + 22, slot.title, 18, "semi")
        p.text(x0 + 28, y0 + 56, f"{len(takes)} takes  ·  best score first  ·  click one to use it, "
               "double-click to watch it", 10, fill=DIM)
        cx, cy = x1 - 34, y0 + 34
        hot = self.hover_key == "close"
        p.circle(cx, cy, 36, (255, 255, 255, 60 if hot else 30))
        p.text(cx, cy, "✕", 11, "semi", anchor="center")
        self.hits.append(((cx - 18, cy - 18, cx + 18, cy + 18), self.close_takes, "close"))
        gx0, gy0, gx1, gy1 = x0 + 28, y0 + 92, x1 - 28, y1 - 24
        gap = 14
        n = len(takes)
        cols_n = max(3, min(6, int((gx1 - gx0 + gap) // 230)))
        tw = (gx1 - gx0 - gap * (cols_n - 1)) / cols_n
        th = tw * 9 / 16
        rows_fit = max(1, int((gy1 - gy0 + gap) // (th + 34 + gap)))
        pages = max(1, -(-n // (cols_n * rows_fit)))
        self.take_page = min(getattr(self, "take_page", 0), pages - 1)
        start = self.take_page * cols_n * rows_fit
        for i, r in enumerate(takes[start:start + cols_n * rows_fit]):
            bx = gx0 + (i % cols_n) * (tw + gap)
            by = gy0 + (i // cols_n) * (th + 34 + gap)
            sel = r.path == slot.chosen
            self.tile(p, r, (bx, by, bx + tw, by + th), selected=sel, r=12,
                      dim=not sel and self.hover_key != ("tile", r.path))
            p.text(bx + 10, by + th - 8, fmt_score(r.ident.score), 14, "semi", anchor="sw")
            when = time.strftime("%H:%M", time.localtime(r.mtime)) if r.mtime else ""
            p.text(bx + 2, by + th + 8, f"#{start + i + 1}  ·  {when}  ·  {self.take_line(r).split('  ·  ', 1)[-1]}",
                   9, fill=DIM, width=tw)
            self.hits.append(((bx, by, bx + tw, by + th),
                              lambda s=slot, rr=r: (self.choose(s, rr), self.close_takes()), ("tile", r.path)))
        if pages > 1:
            for d, label, cx in ((-1, "‹", x1 - 120), (1, "›", x1 - 70)):
                ok = 0 <= self.take_page + d < pages
                key = f"page{d}"
                p.circle(cx, y0 + 64, 34, (255, 255, 255, (60 if self.hover_key == key else 30) if ok else 10))
                p.text(cx, y0 + 64, label, 14, "semi", fill=WHITE if ok else FAINT, anchor="center")
                if ok:
                    self.hits.append(((cx - 17, y0 + 47, cx + 17, y0 + 81),
                                      lambda dd=d: (setattr(self, "take_page", self.take_page + dd), self.redraw()), key))
            p.text(x1 - 145, y0 + 64, f"{self.take_page + 1}/{pages}", 9, fill=DIM, anchor="e")

    def take_line(self, r: Rec) -> str:
        i = r.ident
        bits = [Path(r.path).name, f"{int(i.duration // 60)}:{int(i.duration % 60):02d}"]
        if i.kind == "fight" and i.game == "HI3" and not i.finished:
            bits.append("no results screen: unfinished?")
        elif i.score_from == "hud":
            bits.append("score from HUD: check")
        elif any("check" in n for n in i.notes):
            bits.append("score: check")
        return "  ·  ".join(bits)

    def tile(self, p, rec: Rec | None, box, selected=False, r=14, dim=False):
        x0, y0, x1, y1 = p.B(box)
        size = (max(2, x1 - x0), max(2, y1 - y0))
        R = p.K(r)
        pic = self.picture(rec.thumb) if rec else None
        if pic is None:
            p.glass(box, r, tint=(0, 0, 0, 50))
            return
        p.composite(tile_picture(pic, size, R, dim), x0, y0)
        if selected:
            p.outline(box, r, GOLD + (255,), 2)
            p.circle(box[2] - 21, box[1] + 21, 26, YELLOW + (255,))
            p.icon(box[2] - 21, box[1] + 21, "check", 9, YELLOW_INK)
        else:
            hot = self.hover_key == ("tile", rec.path)
            p.outline(box, r, (255, 255, 255, 150 if hot else 60), 1)

    # ------------------------------------------------------------ card page (the Template Generator: tgpage)
    def show_page(self, page: str):
        if page == self.page:
            return
        self.sheet = None
        order = [s for s, _ in STEPS]
        if page in order and self.page in order:
            self.slide(order.index(page) - order.index(self.page))
        if self.page == "card":
            self.tg_commit()
            self.tg_pick = None
        if self.page in ("music", "render"):
            self.commit_sound()
        self.page = page
        if page in ("card", "done", "clips", "music", "render"):
            self.message = ""
        else:
            self.message = self.summary() if self.recs and not self.pending else self.message
        self.redraw()

    def later_steps(self):
        self.message = "Render is still in Video Maker's window: the Render button on the Music page opens it."
        self.redraw()

    def preset(self) -> str:
        presets = [r.ident.preset for r in self.recs.values() if r.ident and r.ident.preset]
        return self._most(presets, lambda r: r.ident.preset) if presets else ""

    def chosen_fights(self, cols) -> list:
        recs = {r.path: r for r in self.recs.values()}
        return [recs[s.chosen].ident for c in cols for s in c
                if s.kind == "fight" and s.chosen in recs and recs[s.chosen].ident]

    def sync_draft(self, cols):
        """(Re)build the run's card (and Hi3rd's thumbnail) when the chosen takes change; values typed stay
        while they don't."""
        preset = self.preset()
        fights = self.chosen_fights(cols)
        key = (preset, tuple(sorted((i.path, i.score or 0) for i in fights)))
        if key == self.draft_key or self.pending or self.tg_rendering is not None:
            return
        stem = cs.TEMPLATE_OF.get(preset)
        if stem and (self.tg_reading or stem in self.tg_failed):
            return                                   # its layers are being read (or can't be): wait
        self.draft_key = key
        self.draft, self.card_error = None, ""
        if not stem:
            return
        try:
            fs = cs.fights_from(fights)
            self.draft = cs.prefill(preset, fs, self.tg_dir())
        except cs.NoLayers:
            self.draft_key = None
            self.tg_read_layers(stem)
            return
        except Exception as e:
            self.card_error = f"Template Generator: {e}"
            return
        thumb = cs.THUMB_OF.get(preset)
        if thumb:
            try:
                self.tg_drafts[thumb] = cs.prefill_thumb(preset, fs)
            except cs.NoLayers:
                self.tg_drafts.pop(thumb, None)      # read when its tab is opened
            except Exception as e:
                self.tg_failed[thumb] = f"{thumb}: {e}"
        self.card_state, self.card_out = "edit", ""
        self.tg_stem = stem

    def tg_dir(self) -> str:
        # the Template Generator's code lives in the app (Honkai_Creator/Template_Generator); the card folder
        # (Settings › Folders) is only where cards are saved, anywhere the user likes
        d = self.cfg.data.get("template_generator_dir")
        return d if d and (Path(d) / "template_engine.py").exists() else cs.DEFAULT_DIR

    # TemplatePage hooks
    def tg_tabs(self) -> list[str]:
        """The run's card, and its thumbnail for Hi3rd (Star Rail has none); before the recordings say which
        mode it is, every template of the game shown at the top right."""
        try:
            avail = cs.templates(self.tg_dir())
        except Exception:
            return []
        preset = self.preset()
        if preset in cs.TEMPLATE_OF:
            return [t for t in (cs.TEMPLATE_OF[preset], cs.THUMB_OF.get(preset)) if t in avail]
        game = next(({"BH3": "HI3", "StarRail": "HSR"}.get(exe) for exe, _ in GAMES
                     if os.path.normcase(recorder_folder(exe)) == os.path.normcase(self.folder)), "")
        return [t for t in avail if not game or cs.game_of(t) == game]

    def tg_prefilled(self, stem: str):
        return self.draft if self.draft is not None and self.draft.stem == stem else None

    def tg_layers_done(self, stem: str):
        preset = self.preset()
        if self.draft is not None and self.draft.stem == stem:
            try:
                self.draft = cs.reload_draft(self.draft)
            except Exception as e:
                self.card_error = f"Template Generator: {e}"
        elif stem == cs.THUMB_OF.get(preset) and stem not in self.tg_drafts:
            try:
                self.tg_drafts[stem] = cs.prefill_thumb(preset, self.draft.fights if self.draft else [])
            except Exception as e:
                self.tg_failed[stem] = f"{stem}: {e}"
        elif stem == cs.TEMPLATE_OF.get(preset):
            self.draft_key = None                   # first read: fill it from the recordings now

    def tg_changed(self, d):
        if d is self.draft and self.card_state == "done":
            self.card_state = "edit"
        super().tg_changed(d)

    def tg_rendered(self, d, res):
        if d is self.draft and not res.get("warning"):
            self.card_state, self.card_out = "done", d.made
            self.message += " Make project when you're ready."
            self.relink()
        elif d.stem == cs.THUMB_OF.get(self.preset()) and d.made:
            self.set_thumbnail(d.made)

    def run_thumbnail(self) -> str:
        """The YouTube thumbnail made for this run in the Card step ("" for Star Rail, or none made yet)."""
        stem = cs.THUMB_OF.get(self.preset(), "")
        if not stem:
            return ""
        try:
            d = self.tg_drafts.get(stem) or cs.load_draft(stem)     # (not kept: the Card step fills its own)
            return cs.last_output(d) if d is not None else ""
        except Exception:
            return ""

    def set_thumbnail(self, path: str):
        """Write the thumbnail into the run's project (Render shows it, Publish uploads it)."""
        pp = self.project_path
        if not pp or not Path(pp).exists():
            return
        try:
            proj = Project.load(pp)
            if proj.thumbnail != path:
                proj.thumbnail = path.replace("\\", "/")
                proj.save(pp)
                self.cproj_key = ("", 0.0)
        except Exception:
            pass

    def card_ribbon(self) -> list[str]:
        stem, d = self.tg_current()
        if d is None:
            return ["Card", "reading the template…" if self.tg_reading else "not ready"]
        if self.tg_rendering is d:
            state = "generating…"
        elif d is self.draft and self.card_state == "done":
            state = "card made"
        else:
            state = "made" if d.made else "ready to generate"
        name = cs.output_path(d).stem
        return [d.title.title(), name if len(name) <= 44 else name[:42] + "…", state]

    def layout_card(self, p: "Paint", w: float, h: float):
        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20, tint=PANEL_TINT)
        preset = self.preset()
        self.tg_panel(p, (px0, py0, px1, py1), f"for this {PRESET_NAMES[preset]} run" if preset in PRESET_NAMES
                      else "")
        stem, d = self.tg_current()
        self.notices(p, w, h, self.card_error or self.tg_notice(d))
        if self.tg_rendering is not None:
            bx, by, bw, bh = self.big_button(p, w, h, "Generating…", lambda: None, False, "gen")
        elif d is not None and d is self.draft and self.card_state == "done":
            bx, by, bw, bh = self.big_button(p, w, h, "Make project", self.make_project, True, "make")
        else:
            what = "thumbnail" if d is not None and "THUMBNAIL" in d.title.upper() else "card"
            ready = d is not None and not self.tg_reading and not self.sf_missing(d)
            bx, by, bw, bh = self.big_button(p, w, h, f"Generate {what}", self.tg_generate if ready else lambda: None,
                                             ready, "gen")
        self.round_button(p, w - 36 - 37, by + bh / 2, "back", lambda: self.show_page("video"), "back")

    def relink(self):
        """Read every take again (from the cache: instant) so they link to the new card."""
        for k in list(self.recs):
            self.pending += 1
            self.jobs.put((self.gen, k))
        self.draft_key = self.draft_key   # the card stays as typed

    # ------------------------------------------------------------ done page
    # ================================================================ Clips page
    SECTION_NAMES = {"intro": "Intro", "card": "Card", "content": "Content", "characters": "Character cards",
                     "outro": "Outro"}
    SECTION_COLORS = {"intro": (150, 120, 255), "card": (246, 215, 122), "content": (100, 175, 255),
                      "characters": (255, 135, 205), "outro": (150, 120, 255)}

    def clips_project(self, cols) -> Project | None:
        """The project being edited (re-read when its file changed, e.g. saved by Video Maker's window)."""
        path = self.find_project(cols)
        if not path or not Path(path).exists():
            self.cproj = None
            return None
        key = (path, Path(path).stat().st_mtime)
        if key != self.cproj_key:
            try:
                self.cproj = Project.load(path)
            except Exception as e:
                self.cproj, self.message = None, f"⚠ Can't read {Path(path).name}: {e}"
                return None
            self.cproj_key = key
            self.project_path = path
        return self.cproj

    def save_clips(self):
        if self.cproj and self.cproj_key[0]:
            self.cproj.save(self.cproj_key[0])
            self.cproj_key = (self.cproj_key[0], Path(self.cproj_key[0]).stat().st_mtime)

    def clip_rules(self):
        """The preset's rules; rules.json is read again when it changes."""
        path = default_rules_path()
        mt = path.stat().st_mtime if path.exists() else 0
        if getattr(self, "_rules_mt", None) != mt:
            try:
                self.book = PresetBook(path)
            except Exception as e:
                self.message = f"⚠ rules.json: {e}"
            self._rules_mt = mt
        pr = self.cproj.preset if self.cproj else ""
        return self.book.ruleset(pr) if pr in self.book.presets else None

    def clip_media(self, files):
        """Length + picture of each file, read in the background (ffmpeg), then the page is drawn again."""
        missing = [f for f in files if f not in self.cinfo]
        if not missing or self.cbusy:
            return
        self.cbusy = True

        def work():
            for f in missing:
                try:
                    info = probe(f)
                except Exception:
                    info = None
                thumb = ""
                try:
                    if Path(f).suffix.lower() in IMAGE_EXT:
                        thumb = f
                    elif info and info.has_video:
                        thumb = clip_thumb(f, (info.duration or 0) * 0.3)
                except Exception:
                    pass
                self.calls.put(lambda f=f, i=info, t=thumb: (self.cinfo.__setitem__(f, i), self.cthumb.__setitem__(f, t),
                                                             self.redraw_later()))
            self.calls.put(lambda: setattr(self, "cbusy", False))
        threading.Thread(target=work, daemon=True).start()

    def clip_rows(self, rules) -> dict:
        """section -> [(file, info, cut, kept seconds in the video)]"""
        img_dur = float(self.cproj.settings.get("image_duration", 4) or 4)
        out = {}
        for sec in SECTIONS:
            files = getattr(self.cproj, sec)
            cuts = rules.section_cuts(files, sec) if rules else [None] * len(files)
            rows = []
            for f, cut in zip(files, cuts):
                info = self.cinfo.get(f)
                kept = None
                if info and cut:
                    kept = (cut.duration or img_dur) if info.is_image else cut.output_length(info.duration)
                rows.append((f, info, cut, kept))
            out[sec] = rows
        return out

    def clips_ribbon(self, cols) -> list[str]:
        proj = self.clips_project(cols)
        if not proj:
            return ["Clips", "no project yet"]
        rows = self.clip_rows(self.clip_rules())
        n = sum(len(r) for r in rows.values())
        total = sum(k or 0 for r in rows.values() for *_, k in r)
        return [f"{n} clips", f"{fmt_len(total)} of video", Path(self.cproj_key[0]).stem[:40]]

    def fit(self, text: str, size: int, weight: str, width: float) -> str:
        """text cut with … to fit width (96-dpi units), measured with the real font."""
        return fit_text(text, size, weight, width * self.k)

    def folded(self) -> set:
        return set(self.cfg.data.get("folded_sections", []))

    def toggle_section(self, sec: str):
        f = self.folded()
        f.symmetric_difference_update({sec})
        self.cfg.data["folded_sections"] = sorted(f)
        self.cfg.save()
        self.redraw()

    def add_clips(self, sec: str):
        images = sec in ("card", "characters")
        exts = (VIDEO_EXT | IMAGE_EXT) if sec in ("intro", "outro", "card", "characters") else VIDEO_EXT
        types = [("Videos & images" if exts != VIDEO_EXT else "Videos", " ".join(f"*{e}" for e in sorted(exts))),
                 ("All files", "*.*")]
        start = self.cfg.card_folder if images and Path(self.cfg.card_folder).is_dir() else (
            str(APP_DIR / self.cproj.preset) if sec in ("intro", "outro") and (APP_DIR / self.cproj.preset).is_dir()
            else self.folder)
        paths = filedialog.askopenfilenames(parent=self, filetypes=types, initialdir=start or None,
                                            title=f"Add to {self.SECTION_NAMES[sec]}")
        if paths:
            getattr(self.cproj, sec).extend(str(Path(x)).replace("\\", "/") for x in paths)
            self.save_clips()
            self.message = f"{self.SECTION_NAMES[sec]}: added {len(paths)} file(s)"
            self.redraw()

    def remove_clip(self, sec: str, i: int):
        files = getattr(self.cproj, sec)
        if i < len(files):
            name = Path(files.pop(i)).name
            self.save_clips()
            self.message = f"{self.SECTION_NAMES[sec]}: removed {name} (from the project only: the file stays)"
            self.redraw()

    def move_clip(self, sec: str, i: int, d: int):
        files = getattr(self.cproj, sec)
        j = i + d
        if 0 <= i < len(files) and 0 <= j < len(files):
            files[i], files[j] = files[j], files[i]
            self.save_clips()
            self.redraw()

    def open_old_window(self):
        if not self.cproj_key[0]:
            return
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe") if exe.with_name("pythonw.exe").exists() else exe
        subprocess.Popen([str(pyw), str(APP_DIR / "main.py"), "--open", self.cproj_key[0]], cwd=str(APP_DIR))
        self.message = "Opening Video Maker's window to render (it reads this project)…"
        self.redraw()

    def layout_clips(self, p: "Paint", w: float, h: float, cols):
        proj = self.clips_project(cols)
        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20)
        self.notices(p, w, h, self.message or "Double-click a clip to watch it. Click a section's title to fold it.")
        if not proj:
            p.text((px0 + px1) / 2, (py0 + py1) / 2 - 14, "No project yet", 15, "semi", anchor="center")
            p.text((px0 + px1) / 2, (py0 + py1) / 2 + 16, "Pick the takes on Recordings, then Make project.", 11,
                   fill=DIM, anchor="center")
            self.big_button(p, w, h, "Recordings", lambda: self.show_page("video"), True, "next")
            return
        rules = self.clip_rules()
        self.clip_media([f for sec in SECTIONS for f in getattr(proj, sec)])
        rows = self.clip_rows(rules)
        ix0, ix1 = px0 + 24, px1 - 24
        y = py0 + 20

        # the video from start to end, each clip as long as it lasts in the video
        items = [(sec, k or 0) for sec in SECTIONS for *_, k in rows[sec]]
        total = sum(k for _, k in items)
        if total > 0:
            x, tw = ix0, ix1 - ix0
            for sec, k in items:
                seg = tw * k / total
                p.rect((x, y, x + max(1, seg - 2), y + 10), self.SECTION_COLORS[sec] + (210,))
                x += seg
            x = ix0
            for sec in SECTIONS:
                k = sum(kk or 0 for *_, kk in rows[sec])
                if k > 0:
                    seg = tw * k / total
                    label = f"{self.SECTION_NAMES[sec]}  {fmt_len(k)}"
                    if seg > 60:
                        p.text(x, y + 16, self.fit(label, 8, "", seg - 6), 8, fill=FAINT)
                    x += seg
        y += 44

        # sections, in the order they play
        folded = self.folded()
        avail = py1 - 16 - y
        # row height: everything fits when it can (rows shrink down to 38), else the list scrolls
        fixed = len(SECTIONS) * (34 + 6)
        n_rows = sum(len(rows[s]) for s in SECTIONS if s not in folded)
        rh = max(38, min(72, (avail - fixed) / max(1, n_rows) - 6))
        blocks = []                                   # (kind, sec, i, height)
        for sec in SECTIONS:
            blocks.append(("head", sec, -1, 34))          # an empty section is just its title ("0 files", Add)
            if sec not in folded:
                blocks += [("row", sec, i, rh + 6) for i in range(len(rows[sec]))]
            blocks.append(("gap", sec, -1, 6))
        full = sum(b[3] for b in blocks)
        self.clips_scroll = min(self.clips_scroll, max(0.0, full - avail))
        top, bottom = y, y + avail
        cy = y - self.clips_scroll
        for kind, sec, i, bh in blocks:
            if cy >= top - 0.5 and cy + bh <= bottom + 0.5:
                if kind == "head":
                    self.draw_clip_head(p, sec, rows[sec], folded, ix0, ix1, cy)
                elif kind == "row":
                    self.draw_clip_row(p, sec, i, rows[sec], ix0, ix1, cy, rh)
            cy += bh
        if full > avail:                              # scroll bar
            sx = px1 - 12
            p.rect((sx, top, sx + 3, bottom), (255, 255, 255, 25))
            th = max(30, avail * avail / full)
            ty = top + (avail - th) * (self.clips_scroll / (full - avail))
            p.rect((sx, ty, sx + 3, ty + th), (255, 255, 255, 110))

        bx, by, bw, bh = self.big_button(p, w, h, "Next: Music", lambda: self.show_page("music"), True, "next")
        self.round_button(p, w - 36 - 37, by + bh / 2, "edit", self.edit_rules, "rules")

    # ------------------------------------------------------------ ✎: the page's rules in a sheet over it
    def edit_rules(self):
        """Clips: the preset's cut rules. Music: its music rules and music defaults. Saved into rules.json."""
        from creator import sheet as sh
        from .rules import RuleSet
        proj = self.cproj
        preset = proj.preset if proj else self.preset()
        path = default_rules_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            pr = data["presets"][preset]
        except Exception as e:
            self.message = f"⚠ Can't open the rules of {preset or 'this run'}: {e}"
            return self.redraw()
        rules = pr.setdefault("rules", [])
        is_music = lambda r: r.get("section") == "music"
        name = PRESET_NAMES.get(preset, preset.title())

        def write(new_rules, music=None):
            RuleSet(new_rules)                                   # refuses rules the renderer can't use
            pr["rules"] = new_rules
            if music is not None:
                pr["music"] = music
            bak = path.with_suffix(".json.bak")
            if not bak.exists():                                  # the hand-written file, kept once
                bak.write_bytes(path.read_bytes())
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        if self.page == "music":
            rows = []
            for r in rules:
                if is_music(r):
                    m = {k: v for k, v in r.items() if k not in ("play", "during", "start", "duration", "section")}
                    m["_uses"] = copy.deepcopy(r.get("play")) or [{k: r[k] for k in ("during", "start", "duration")
                                                                   if k in r}]
                    m["_play"] = "play" in r
                    rows.append(m)
            music = copy.deepcopy(pr.get("music", {}))
            during = list(MUSIC_DURING)
            groups = [
                sh.Rows("Music rules", rows, [sh.Field("name", "Name", "text", 260), sh.Field("match", "File name", "text", 150),
                                              sh.Field("volume", "Volume", "num", 60), sh.Field("repeat", "Repeat", "text", 60)],
                        new={"name": "New music rule", "match": "*", "volume": 0.5,
                             "_uses": [{"during": "content", "start": "0:00", "duration": 0}]},
                        sub=sh.Sub("_uses", [sh.Field("during", "Plays during", "choice", 150, tuple(during)),
                                             sh.Field("start", "from", "time", 64), sh.Field("duration", "for (s, 0 = all)", "num", 60)],
                                   {"during": "content", "start": "0:00", "duration": 0}, "part"),
                        note="The first rule whose file name matches a track is used (* = any). Repeat: 1, 2, 3… or fill."),
                sh.Form("Music defaults of new projects", music, [
                    sh.Field("volume", "Music volume", "num", 70, hint="0 - 1"),
                    sh.Field("during", "Plays during", "choice", 170, tuple(during)),
                    sh.Field("loop", "Loop the music", "bool"),
                    sh.Field("fade_in", "Fade in", "num", 70, hint="s"),
                    sh.Field("fade_out", "Fade out", "num", 70, hint="s"),
                    sh.Field("duck.threshold_db", "Ducking threshold", "num", 70, hint="dB"),
                    sh.Field("duck.ratio", "Ducking ratio", "num", 70),
                    sh.Field("duck.attack_ms", "Ducking attack", "num", 70, hint="ms"),
                    sh.Field("duck.release_ms", "Ducking release", "num", 70, hint="ms"),
                    sh.Field("loudness_lufs", "Loudness target", "num", 70, hint="LUFS, -14 = YouTube, 0 = off")]),
            ]

            def save():
                out = []
                for m in rows:
                    r = {k: v for k, v in m.items() if not k.startswith("_")}
                    if r.get("repeat") not in (None, ""):
                        parse_repeat(r["repeat"])
                    r["section"] = "music"
                    uses = [u for u in m.get("_uses", []) if u]
                    if len(uses) == 1 and not m.get("_play"):
                        r.update(uses[0])
                    elif uses:
                        r["play"] = uses
                    out.append(r)
                write([r for r in rules if not is_music(r)] + out, music)
            title, sub = f"{name}: music", "Which part of each track plays where, and the preset's sound. Saved in rules.json."
        else:
            rows = [copy.deepcopy(r) for r in rules if not is_music(r)]
            for r in rows:
                r.setdefault("section", "any")
            secs = ("any",) + tuple(SECTIONS)
            groups = [sh.Rows("Cut rules", rows, [
                sh.Field("name", "Name", "text", 250), sh.Field("section", "Part", "choice", 110, secs),
                sh.Field("match", "File name", "text", 110), sh.Field("start", "Start", "time", 60),
                sh.Field("end", "End", "time", 60), sh.Field("duration", "Length", "num", 60),
                sh.Field("speed", "Speed", "num", 52), sh.Field("volume", "Volume", "num", 52),
                sh.Field("mute", "Mute", "bool", 46)],
                new={"name": "New rule", "section": "content", "match": "*"},
                note="Top to bottom, the first rule that matches a file cuts it. End below 0 = seconds before the clip's end.")]

            def save():
                out = []
                for r in rows:
                    r = dict(r)
                    if r.get("section") == "any":
                        r.pop("section")
                    out.append(r)
                write(out + [r for r in rules if is_music(r)])
            title, sub = f"{name}: cuts", "How each clip is cut, per part of the video. Saved in rules.json."
        self.sheet = sh.Sheet(title, sub, groups, save)
        self.redraw()

    def close_sheet(self, saved=False):
        if self.sheet is None:
            return
        self.sheet = None
        self.message = "Rules saved: the page uses them now." if saved else self.message
        self.redraw()

    def draw_clip_head(self, p, sec, rows, folded, ix0, ix1, y):
        is_folded = sec in folded
        hot = self.hover_key == ("chead", sec)
        y -= 1
        p.icon(ix0 + 8, y + 18, "right" if is_folded else "down", 9, WHITE if hot else DIM)
        p.rect((ix0 + 22, y + 11, ix0 + 26, y + 25), self.SECTION_COLORS[sec] + (255,))
        p.text(ix0 + 36, y + 18, self.SECTION_NAMES[sec].upper(), 11, "semi", fill=GOLD_HEX, anchor="w")
        kept = sum(k or 0 for *_, k in rows)
        info = f"{len(rows)} file{'s' if len(rows) != 1 else ''}" + (f"  ·  {fmt_len(kept)}" if kept else "")
        p.text(ix0 + 36 + p.tw(self.SECTION_NAMES[sec].upper(), 11, "semi") + 18, y + 18, info, 10, fill=FAINT, anchor="w")
        self.hits.append(((ix0, y, ix1 - 110, y + 34), lambda: self.toggle_section(sec), ("chead", sec)))
        box = (ix1 - 92, y + 5, ix1, y + 31)
        hot = self.hover_key == ("cadd", sec)
        p.glass(box, 13, tint=(255, 255, 255, 50 if hot else 22))
        p.icon(box[0] + 18, y + 18, "add", 9)
        p.text(box[0] + 32, y + 18, "Add", 10, "semi", anchor="w")
        self.hits.append((box, lambda: self.add_clips(sec), ("cadd", sec)))

    def draw_clip_row(self, p, sec, i, rows, ix0, ix1, y, rh):
        f, info, cut, kept = rows[i]
        key = ("clip", sec, i)
        hot = self.hover_key == key or (isinstance(self.hover_key, tuple) and self.hover_key[1:] == (sec, i))
        box = (ix0, y, ix1, y + rh)
        p.glass(box, 12, tint=(255, 255, 255, 34 if hot else 14))
        self.hits.append((box, None, key))
        # picture
        th = rh - 12
        tw = th * 16 / 9
        pic = self.picture(self.cthumb.get(f, ""))
        if pic is not None:
            x0, y0, x1, y1 = p.B((ix0 + 6, y + 6, ix0 + 6 + tw, y + 6 + th))
            p.composite(rounded_picture(pic, (x1 - x0, y1 - y0), p.K(8)), x0, y0)
        else:
            p.glass((ix0 + 6, y + 6, ix0 + 6 + tw, y + 6 + th), 8, tint=(0, 0, 0, 60))
            if not Path(f).exists():
                p.icon(ix0 + 6 + tw / 2, y + rh / 2, "warn", 12, "#ff9f9f")
        # actions (right), kept part (middle right), name (left)
        acts = [("cdel", "close", lambda: self.remove_clip(sec, i), True),
                ("cdown", "down", lambda: self.move_clip(sec, i, 1), i < len(rows) - 1),
                ("cup", "up", lambda: self.move_clip(sec, i, -1), i > 0)]
        ax = ix1 - 24
        for k, ic, fn, ok in acts:
            hk = (k, sec, i)
            if ok:
                p.circle(ax, y + rh / 2, 30, (255, 255, 255, (70 if self.hover_key == hk else 28) if hot else 14))
                p.icon(ax, y + rh / 2, ic, 9, WHITE if hot else FAINT)
                self.hits.append(((ax - 15, y + rh / 2 - 15, ax + 15, y + rh / 2 + 15), fn, hk))
            ax -= 36
        bx1 = ax - 4
        bx0 = bx1 - min(300, (ix1 - ix0) * 0.28)
        cyc = y + rh / 2
        if not Path(f).exists():
            p.text(bx1, cyc, "file not found", 10, fill="#ff9f9f", anchor="e")
        elif info is None:
            p.text(bx1, cyc, "reading…", 10, fill=FAINT, anchor="e")
        elif info.is_image:
            p.text(bx1, cyc, f"still picture  ·  {fmt_len(kept or 0)}", 10, fill=DIM, anchor="e")
        elif cut and info.duration:
            start, length = cut.window(info.duration)
            end = info.duration if length is None else start + length
            extra = ([f"x{cut.speed:g}"] if cut.speed != 1 else []) + (["muted"] if cut.mute else [])
            p.text(bx0, cyc - 7, "  ·  ".join([f"{start:.1f} s → {end:.1f} s"] + extra), 9, fill=FAINT, anchor="sw")
            p.text(bx1, cyc - 6, f"{kept:.1f} s" if kept else "?", 11, "semi", anchor="se")
            p.rect((bx0, cyc, bx1, cyc + 5), (255, 255, 255, 40))
            k0 = bx0 + (bx1 - bx0) * start / info.duration
            k1 = bx0 + (bx1 - bx0) * min(1.0, end / info.duration)
            p.rect((k0, cyc, max(k0 + 2, k1), cyc + 5), self.SECTION_COLORS[sec] + (255,))
        tx = ix0 + 6 + tw + 16
        room = bx0 - 24 - tx
        p.text(tx, cyc - 3, self.fit(Path(f).name, 11, "semi", room), 11, "semi", anchor="sw")
        sub = [fmt_len(info.duration) if info and info.duration else ""]
        if cut:
            sub.append(cut.rule_name)
        p.text(tx, cyc + 3, self.fit("  ·  ".join(x for x in sub if x), 9, "", room), 9, fill=FAINT, anchor="nw")


    # ================================================================ Music page
    TRACK_COLORS = [(255, 180, 90), (120, 220, 170), (255, 130, 200), (150, 170, 255), (240, 230, 120)]
    SOUND = [  # group, [(key, label, kind, hint)]
        ("VOLUME", [("music_volume", "Music volume", "num", "0 - 1"), ("clip_volume", "Clip sound", "num", "0 - 1")]),
        ("MUSIC", [("music_during", "Plays during", "during", ""), ("music_loop", "Loop the music", "bool", ""),
                   ("music_fade_in", "Fade in", "num", "s"), ("music_fade_out", "Fade out", "num", "s")]),
        ("DUCKING  (music dips under the clips' sound)",
         [("duck", "Duck under clips", "bool", ""), ("duck_threshold_db", "Threshold", "num", "dB"),
          ("duck_ratio", "Ratio", "num", ""), ("duck_release_ms", "Release", "num", "ms")]),
        ("LOUDNESS", [("loudness_lufs", "Target", "num", "LUFS, 0 = off")]),
    ]

    def music_tracks(self, rules) -> list[dict]:
        """Every use of every music file: its cut, length, part of the video, repeat."""
        proj = self.cproj
        out = []
        for i, f in enumerate(proj.music):
            info = self.cinfo.get(f)
            cuts = rules.music_cuts(f) if rules else []
            for cut in cuts:
                if proj.music_repeat.get(f) not in (None, ""):
                    cut.repeat = parse_repeat(proj.music_repeat[f])
                length = None
                if info and info.duration:
                    start, length = cut.window(info.duration)
                out.append({"file": f, "i": i, "info": info, "cut": cut, "len": length,
                            "during": cut.during or proj.settings.get("music_during", "all")})
        return out

    def music_lanes(self, seq, tracks) -> list[dict]:
        """Where each part's music plays in the video, track by track (as the renderer does it)."""
        loop = bool(self.cproj.settings.get("music_loop", True))
        lanes = {}
        for t in tracks:
            lanes.setdefault(t["during"], []).append(t)
        out = []
        for during, ts in lanes.items():
            lane = {"during": during, "range": None, "segs": [], "error": ""}
            out.append(lane)
            try:
                wanted = during_sections(during)
            except ValueError:
                lane["error"] = f"unknown part “{during}”"
                continue
            t0, m0, m1 = 0.0, None, None
            for sec, k in seq:
                if sec in wanted:
                    m0 = t0 if m0 is None else m0
                    m1 = t0 + k
                t0 += k
            if m0 is None or any(t["len"] is None for t in ts):
                continue
            lane["range"] = (m0, m1)
            span = m1 - m0
            fixed = sum(t["len"] * (t["cut"].repeat if isinstance(t["cut"].repeat, int) else 1)
                        for t in ts if t["cut"].repeat != "fill")
            fills = [t for t in ts if t["cut"].repeat == "fill"]
            slot = max(0.0, span - fixed) / len(fills) if fills else 0.0
            order = []
            for t in ts:
                n = slot if t["cut"].repeat == "fill" else t["len"] * (
                    t["cut"].repeat if isinstance(t["cut"].repeat, int) else 1)
                if n > 0.05:
                    order.append((t, n))
            x, first = 0.0, True
            while order and x < span - 0.05:
                for t, n in order:
                    if x >= span - 0.05:
                        break
                    lane["segs"].append((m0 + x, m0 + min(span, x + n), t, first))
                    x += n
                first = False
                if fills or not loop:
                    break
        return out

    def music_ribbon(self, cols) -> list[str]:
        proj = self.clips_project(cols)
        if not proj:
            return ["Music", "no project yet"]
        rules = self.clip_rules()
        tracks = self.music_tracks(rules)
        total = sum(t["len"] or 0 for t in tracks)
        return [f"{len(proj.music)} track{'s' if len(proj.music) != 1 else ''}", f"{fmt_len(total)} of music",
                "plays during " + proj.settings.get("music_during", "all")]

    def layout_music(self, p: "Paint", w: float, h: float, cols):
        proj = self.clips_project(cols)
        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20)
        self.notices(p, w, h, self.message or "The bars show where each track plays in the video. "
                                                "Pick… chooses from your music library.")
        if not proj:
            p.text((px0 + px1) / 2, (py0 + py1) / 2 - 14, "No project yet", 15, "semi", anchor="center")
            p.text((px0 + px1) / 2, (py0 + py1) / 2 + 16, "Pick the takes on Recordings, then Make project.", 11,
                   fill=DIM, anchor="center")
            self.big_button(p, w, h, "Recordings", lambda: self.show_page("video"), True, "next")
            return
        rules = self.clip_rules()
        self.clip_media([f for sec in SECTIONS for f in getattr(proj, sec)] + list(proj.music))
        rows = self.clip_rows(rules)
        seq = [(sec, k) for sec in SECTIONS for *_, k in rows[sec]]
        tracks = self.music_tracks(rules)
        ix0, ix1 = px0 + 24, px1 - 24

        # ---- timeline: the video, then one lane per part the music plays over
        y = py0 + 20
        gut = 120
        tx0, tx1 = ix0 + gut, ix1
        known = all(k is not None for _, k in seq)
        total = sum(k or 0 for _, k in seq)
        X = lambda t: tx0 + (tx1 - tx0) * t / total if total else tx0
        p.text(ix0, y + 5, "VIDEO", 9, "semi", fill=FAINT, anchor="w")
        if total and known:
            t = 0.0
            for sec, k in seq:
                p.rect((X(t), y, max(X(t) + 1, X(t + k) - 2), y + 10), self.SECTION_COLORS[sec] + (210,))
                t += k
            p.text(tx0, y + 16, "0:00", 8, fill=FAINT)
            p.text(tx1, y + 16, fmt_len(total), 8, fill=FAINT, anchor="ne")
        else:
            p.text(tx0, y + 5, "reading the clips…", 9, fill=FAINT, anchor="w")
        y += 36
        lanes = self.music_lanes(seq, tracks) if known and total else []
        colors = {f: self.TRACK_COLORS[i % len(self.TRACK_COLORS)] for i, f in enumerate(proj.music)}
        for lane in lanes:
            p.text(ix0, y + 9, self.fit(lane["during"].upper(), 9, "semi", gut - 10), 9, "semi", fill=FAINT,
                   anchor="w")
            if lane["error"]:
                p.text(tx0, y + 9, "⚠ " + lane["error"], 9, fill="#ff9f9f", anchor="w")
            elif lane["range"]:
                m0, m1 = lane["range"]
                p.rect((X(m0), y + 2, X(m1), y + 16), (255, 255, 255, 18))
                for a, b, t, first in lane["segs"]:
                    p.rect((X(a), y + 2, max(X(a) + 1, X(b) - 1), y + 16), colors[t["file"]] + (200 if first else 90,))
                    if X(b) - X(a) > 70:
                        p.text(X(a) + 5, y + 9, self.fit(Path(t["file"]).stem, 8, "", X(b) - X(a) - 10), 8,
                               fill="#1c1838", anchor="w")
                covered = sum(b - a for a, b, *_ in lane["segs"])
                if covered < (m1 - m0) - 0.5:
                    p.text(X(m1), y + 9, f"silent {fmt_len((m1 - m0) - covered)}  ", 8, fill="#ffb27a", anchor="e")
            else:
                p.text(tx0, y + 9, "that part of the video is empty: this music doesn't play", 9, fill=FAINT,
                       anchor="w")
            y += 24
        if not proj.music:
            p.text(tx0, y + 9, "No music.", 9, fill=FAINT, anchor="w")
            y += 24
        y += 14

        # ---- tracks (left) and sound settings (right)
        sx = ix0 + (ix1 - ix0) * 0.58
        self.draw_tracks(p, tracks, colors, ix0, sx - 24, y, py1 - 16)
        self.draw_sound(p, sx, ix1, y, py1 - 16)

        bx, by, bw, bh = self.big_button(p, w, h, "Next: Render", lambda: self.show_page("render"), True, "next")
        self.round_button(p, w - 36 - 37, by + bh / 2, "edit", self.edit_rules, "rules")
        if self.pk:
            self.draw_picker(p, w, h)

    def draw_tracks(self, p, tracks, colors, x0, x1, y, y1):
        proj = self.cproj
        p.text(x0, y + 16, "TRACKS", 11, "semi", fill=GOLD_HEX, anchor="w")
        p.text(x0 + 80, y + 16, f"{len(proj.music)} file{'s' if len(proj.music) != 1 else ''}", 10, fill=FAINT,
               anchor="w")
        for j, (label, ic, fn, key) in enumerate((("Add", "add", self.add_music, "madd"),
                                                  ("Pick…", "note", self.pick_music, "mpick"))):
            bx1 = x1 - j * 100
            box = (bx1 - 92, y + 3, bx1, y + 29)
            p.glass(box, 13, tint=(255, 255, 255, 50 if self.hover_key == key else 22))
            p.icon(box[0] + 18, y + 16, ic, 9)
            p.text(box[0] + 32, y + 16, label, 10, "semi", anchor="w")
            self.hits.append((box, fn, key))
        y += 40
        by_file = {}
        for t in tracks:
            by_file.setdefault(t["i"], []).append(t)
        rh = 58
        room = int((y1 - y) // (rh + 6))
        n = len(proj.music)
        first = min(int(self.clips_scroll // (rh + 6)), max(0, n - room))
        if not n:
            p.text(x0 + 6, y + 14, "No music yet: Pick… chooses from your library.", 10, fill=FAINT, anchor="w")
        for i in range(first, min(n, first + room)):
            f = proj.music[i]
            uses = by_file.get(i, [])
            info = self.cinfo.get(f)
            key = ("mtrack", i)
            hot = isinstance(self.hover_key, tuple) and self.hover_key[-1:] == (i,) and self.hover_key[0][0] == "m"
            box = (x0, y, x1, y + rh)
            p.glass(box, 12, tint=(255, 255, 255, 34 if hot else 14))
            self.hits.append((box, None, key))
            col = colors.get(f, (200, 200, 200))
            p.circle(x0 + 26, y + rh / 2, 32, col + (230,))
            p.icon(x0 + 26, y + rh / 2, "note", 10, "#1c1838")
            # actions
            ax = x1 - 22
            for k, ic, fn, ok in (("mdel", "close", lambda i=i: self.remove_music(i), True),
                                  ("mdown", "down", lambda i=i: self.move_music(i, 1), i < n - 1),
                                  ("mup", "up", lambda i=i: self.move_music(i, -1), i > 0)):
                if ok:
                    hk = (k, i)
                    p.circle(ax, y + rh / 2, 28, (255, 255, 255, (70 if self.hover_key == hk else 28) if hot else 14))
                    p.icon(ax, y + rh / 2, ic, 9, WHITE if hot else FAINT)
                    self.hits.append(((ax - 14, y + rh / 2 - 14, ax + 14, y + rh / 2 + 14), fn, hk))
                ax -= 32
            # repeat chip: rule's choice, or 1x 2x 3x 4x fill
            rep = proj.music_repeat.get(f)
            eff = uses[0]["cut"].repeat if uses else None
            label = ("fills the time" if eff == "fill" else f"plays {eff}×" if isinstance(eff, int) and eff > 1
                     else "plays once")
            cw = 104
            cbox = (ax - cw + 12, y + rh / 2 - 13, ax + 12, y + rh / 2 + 13)
            hk = ("mrep", i)
            p.glass(cbox, 13, tint=(255, 225, 74, 70 if self.hover_key == hk else 40) if rep
                    else (255, 255, 255, 46 if self.hover_key == hk else 18))
            p.text((cbox[0] + cbox[2]) / 2, y + rh / 2, label, 9, "semi", anchor="center")
            self.hits.append((cbox, lambda f=f: self.cycle_repeat(f), hk))
            # name + what is used
            tx = x0 + 52
            room_w = cbox[0] - 14 - tx
            p.text(tx, y + rh / 2 - 3, self.fit(Path(f).stem, 11, "semi", room_w), 11, "semi", anchor="sw")
            if not Path(f).exists():
                sub = "file not found"
            elif info is None:
                sub = "reading…"
            else:
                parts = [fmt_len(info.duration or 0)]
                for u in uses[:2]:
                    c = u["cut"]
                    st, ln = c.window(info.duration)
                    seg = f"{st:.0f}-{st + ln:.0f} s" if ln and (st > 0.05 or ln < (info.duration or 0) - 0.1) \
                        else "whole track"
                    parts.append(f"{seg} · during {u['during']}" + (f" · vol {c.volume:g}" if c.volume != 1 else ""))
                if len(uses) > 2:
                    parts.append(f"+{len(uses) - 2} more uses")
                parts.append(uses[0]["cut"].rule_name if uses else "")
                sub = "  ·  ".join(x for x in parts if x)
            p.text(tx, y + rh / 2 + 3, self.fit(sub, 9, "", room_w), 9,
                   fill="#ff9f9f" if not Path(f).exists() else FAINT, anchor="nw")
            y += rh + 6
        if n > room:
            p.text(x1, y1 - 2, f"{first + 1}-{min(n, first + room)} of {n}  ·  scroll for more", 8, fill=FAINT,
                   anchor="se")

    def draw_sound(self, p, x0, x1, y, y1):
        s = self.cproj.settings
        p.glass((x0, y, x1, y1), 16, tint=(10, 8, 30, 70))
        y += 16
        # fields where the longest hint (and the ‹ during › box, 180 wide) still fit inside the panel
        hint_w = max((p.tw(it[3], 8) for _, items in self.SOUND for it in items if it[3]), default=0)
        fx = x1 - 20 - max(110, 72 + hint_w)
        for group, items in self.SOUND:
            p.text(x0 + 20, y + 8, group, 9, "semi", fill=GOLD_HEX, anchor="w")
            y += 24
            for key, label, kind, hint in items:
                p.text(x0 + 28, y + 14, self.fit(label, 10, "", fx - (70 if kind == "during" else 0) - x0 - 36), 10,
                       fill=DIM, anchor="w")
                if kind == "num":
                    e = self.sound_entry(key, s.get(key, ""))
                    self.widgets.append((e.frame, (fx, y, fx + 64, y + 28)))
                    if hint:
                        p.text(fx + 72, y + 14, self.fit(hint, 8, "", x1 - 12 - fx - 72), 8, fill=FAINT, anchor="w")
                elif kind == "bool":
                    on = bool(s.get(key))
                    hk = ("sbool", key)
                    box = (fx, y + 3, fx + 46, y + 25)
                    p.pill(box, (YELLOW if on else (90, 84, 130)) + (255,))
                    kx = box[2] - 11 if on else box[0] + 11
                    p.circle(kx, y + 14, 16, (28, 26, 18, 255) if on else (220, 215, 240, 255))
                    p.text(fx + 54, y + 14, "on" if on else "off", 9, fill=WHITE if on else FAINT, anchor="w")
                    self.hits.append((box, lambda k=key: self.toggle_setting(k), hk))
                else:   # during: ‹ value ›
                    cur = s.get(key, "all")
                    box = (fx - 70, y + 1, fx + 110, y + 27)
                    p.glass(box, 13, tint=(255, 255, 255, 30))
                    p.text((box[0] + box[2]) / 2, y + 14, cur, 10, "semi", anchor="center")
                    for d, ic, bx in ((-1, "left", box[0] + 14), (1, "right", box[2] - 14)):
                        hk = ("sdur", d)
                        p.icon(bx, y + 14, ic, 8, WHITE if self.hover_key == hk else DIM)
                        self.hits.append(((bx - 13, box[1], bx + 13, box[3]), lambda d=d: self.cycle_during(d), hk))
                y += 34
            y += 8
            if y > y1 - 30:
                break

    # -- music edits
    def remember_music(self):
        """Save the project, and the playlist for this preset (as Video Maker's window does)."""
        proj = self.cproj
        self.save_clips()
        own = str(APP_DIR / proj.preset).replace("\\", "/").lower()
        mine = [f for f in proj.music if not f.replace("\\", "/").lower().startswith(own + "/")]
        self.cfg.set_playlist(proj.preset, mine, proj.music_repeat)

    # -- music picker (a panel over the Music page)
    REPEATS = ("1", "2", "3", "4", "fill")
    REPEAT_LABELS = {"1": "1×", "2": "2×", "3": "3×", "4": "4×", "fill": "fill"}

    def own_music(self) -> set:
        """Music that comes with the preset's folder (e.g. the intro/outro theme): not part of the remembered picks."""
        own = str(APP_DIR / self.cproj.preset).replace("\\", "/").lower() + "/"
        return {f for f in self.cproj.music if f.replace("\\", "/").lower().startswith(own)}

    def pick_music(self):
        proj = self.cproj
        self.commit_sound()
        self.pk = {"playlist": list(proj.music), "repeats": {f: str(v) for f, v in proj.music_repeat.items()},
                   "own": self.own_music(), "lib": [], "lib_scroll": 0, "pl_scroll": 0, "split": 0, "busy": False}
        self.load_library()
        self.redraw()

    def load_library(self):
        root = self.cfg.data.get("music_library") or ""
        files = []
        if root and Path(root).is_dir():
            files = sorted((str(p).replace("\\", "/") for p in Path(root).rglob("*") if p.suffix.lower() in AUDIO_EXT),
                           key=str.lower)
        self.pk["lib"], self.pk["lib_scroll"] = files, 0
        todo = [f for f in files + self.pk["playlist"] if f not in self.cinfo]
        if todo and not self.pk["busy"]:
            self.pk["busy"] = True

            def work():
                got = {}
                for n, f in enumerate(todo, 1):
                    try:
                        got[f] = probe(f)
                    except Exception:
                        got[f] = None
                    if n % 25 == 0 or n == len(todo):
                        batch, got = got, {}
                        self.calls.put(lambda b=batch: (self.cinfo.update(b), self.redraw_later()))
                self.calls.put(lambda: self.pk and self.pk.__setitem__("busy", False))
            threading.Thread(target=work, daemon=True).start()

    def choose_library(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.cfg.data.get("music_library") or None,
                                    title="Music library folder (subfolders included)")
        if d:
            self.cfg.data["music_library"] = d
            self.cfg.save()
            self.load_library()
            self.redraw()

    def close_picker(self, keep=False):
        pk, self.pk = self.pk, None
        if pk and keep:
            proj = self.cproj
            proj.music = list(pk["playlist"])
            proj.music_repeat = {f: v for f, v in pk["repeats"].items() if v != "1" and f in proj.music}
            self.remember_music()
            self.message = f"{len(proj.music)} track(s): remembered for {proj.preset}"
        self.redraw()

    def pk_label(self, f) -> str:
        if f in self.pk["own"]:
            return Path(f).name + "   (preset folder)"
        root = (self.cfg.data.get("music_library") or "").replace("\\", "/").rstrip("/")
        g = f.replace("\\", "/")
        return g[len(root) + 1:] if root and g.lower().startswith(root.lower() + "/") else Path(f).name

    def pk_len(self, f) -> float | None:
        i = self.cinfo.get(f)
        return i.duration if i else None

    def pk_search_entry(self):
        e = getattr(self, "_pk_search", None)
        if e is None:
            box = tk.Frame(self.cv, bg="#1b1640", highlightthickness=1, highlightbackground="#4b4385",
                           highlightcolor=YELLOW_HEX)
            var = tk.StringVar()
            e = tk.Entry(box, textvariable=var, bg="#1b1640", fg=WHITE, insertbackground=WHITE, relief="flat", bd=0,
                         font=(UI, 11), highlightthickness=0, selectbackground="#5b4fc0", selectforeground=WHITE)
            e.pack(fill="both", expand=True, padx=round(8 * self.k), pady=round(2 * self.k))
            e.frame, e.var = box, var
            var.trace_add("write", lambda *a: (self.pk and self.pk.__setitem__("lib_scroll", 0), self.redraw_later()))
            e.bind("<Return>", lambda ev: self.pk_add_first())
            self._pk_search = e
        return e

    def pk_matches(self) -> list[str]:
        q = self.pk_search_entry().var.get().lower().split()
        return [f for f in self.pk["lib"] if all(w in self.pk_label(f).lower() for w in q)]

    def pk_add(self, f):
        self.pk["playlist"].append(f)
        self.pk["pl_scroll"] = max(0, len(self.pk["playlist"]) - 6)
        self.redraw()

    def pk_add_first(self):
        m = self.pk_matches() if self.pk else []
        if m:
            self.pk_add(m[0])

    def pk_move(self, i, d):
        pl = self.pk["playlist"]
        if 0 <= i + d < len(pl):
            pl[i], pl[i + d] = pl[i + d], pl[i]
            self.redraw()

    def pk_remove(self, i):
        f = self.pk["playlist"].pop(i)
        if f not in self.pk["playlist"]:
            self.pk["repeats"].pop(f, None)
        self.redraw()

    def pk_cycle(self, f):
        cur = self.pk["repeats"].get(f, "1")
        self.pk["repeats"][f] = self.REPEATS[(self.REPEATS.index(cur) + 1) % len(self.REPEATS)] if cur in self.REPEATS else "1"
        self.redraw()

    def listen(self, f):
        if Path(f).exists():
            os.startfile(f)                       # the default music player

    def draw_picker(self, p, w, h):
        pk = self.pk
        p.composite(Image.new("RGBA", p.img.size, (6, 4, 20, 170)))
        p.texts.clear()
        p.icons.clear()
        self.hits.append(((0, 0, w, h), lambda: None, "pkshade"))
        self.widgets = []                          # the page's fields go under the panel
        x0, y0, x1, y1 = 150, 70, w - 70, h - 40
        p.glass((x0, y0, x1, y1), 22, tint=(24, 18, 60, 215))
        p.text(x0 + 32, y0 + 26, "Pick music", 20, "semi")
        p.text(x0 + 32, y0 + 64, f"for {self.headline()}  ·  plays in the order of the playlist", 10, fill=FAINT)
        hk = "pkclose"
        p.circle(x1 - 40, y0 + 40, 40, (255, 255, 255, 60 if self.hover_key == hk else 30))
        p.icon(x1 - 40, y0 + 40, "close", 12)
        self.hits.append(((x1 - 60, y0 + 20, x1 - 20, y0 + 60), lambda: self.close_picker(), hk))

        split = x0 + (x1 - x0) * 0.52
        pk["split"] = split
        lx0, lx1, rx0, rx1 = x0 + 32, split - 16, split + 16, x1 - 32
        top = y0 + 100
        # ---- library (left)
        root = self.cfg.data.get("music_library") or ""
        p.text(lx0, top + 12, "LIBRARY", 11, "semi", fill=GOLD_HEX, anchor="w")
        p.text(lx0 + 84, top + 12, self.fit(root or "no folder chosen", 9, "", lx1 - lx0 - 84 - 150), 9, fill=FAINT,
               anchor="w")
        box = (lx1 - 140, top, lx1, top + 26)
        p.glass(box, 13, tint=(255, 255, 255, 50 if self.hover_key == "pklib" else 22))
        p.icon(box[0] + 18, top + 13, "folder", 9)
        p.text(box[0] + 32, top + 13, "Choose folder…", 10, "semi", anchor="w")
        self.hits.append((box, self.choose_library, "pklib"))
        e = self.pk_search_entry()
        sy = top + 40
        self.widgets.append((e.frame, (lx0, sy, lx1, sy + 32)))
        matches = self.pk_matches()
        ly = sy + 46
        rh = 34
        room = max(1, int((y1 - 90 - ly) // rh))
        pk["lib_scroll"] = min(pk["lib_scroll"], max(0, len(matches) - room))
        in_pl = {g.replace("\\", "/").lower() for g in pk["playlist"]}   # the project may hold "\\" paths
        for n, f in enumerate(matches[pk["lib_scroll"]:pk["lib_scroll"] + room]):
            y = ly + n * rh
            key = ("pkl", f)
            hot = self.hover_key == key or self.hover_key == ("pklisten", f)
            used = f.lower() in in_pl
            if hot:
                p.rect((lx0, y, lx1, y + rh - 2), (255, 255, 255, 26))
            self.hits.append(((lx0, y, lx1, y + rh - 2), lambda f=f: self.pk_add(f), key))
            lk = ("pklisten", f)
            p.circle(lx0 + 14, y + rh / 2 - 1, 24, (255, 255, 255, 70 if self.hover_key == lk else 22))
            p.icon(lx0 + 15, y + rh / 2 - 1, "play", 8, WHITE if self.hover_key == lk else DIM)
            self.hits.append(((lx0 + 2, y + 4, lx0 + 26, y + rh - 6), lambda f=f: self.listen(f), lk))
            ln = self.pk_len(f)
            p.text(lx1 - 8, y + rh / 2 - 1, fmt_len(ln)[:-2] if ln else "…", 9, fill=FAINT, anchor="e")
            p.text(lx0 + 36, y + rh / 2 - 1, self.fit(self.pk_label(f), 10, "", lx1 - lx0 - 36 - 110),
                   10, fill=DIM if used else WHITE, anchor="w")
            if used:
                p.icon(lx1 - 62, y + rh / 2 - 1, "check", 9, GOLD_HEX)
            elif hot:
                p.icon(lx1 - 62, y + rh / 2 - 1, "add", 9, WHITE)
        if not matches:
            p.text(lx0 + 6, ly + 14, "Choose your music library folder (subfolders included)." if not root
                   else "Nothing matches the search." if pk["lib"] else "No audio files in this folder.", 10,
                   fill=FAINT, anchor="w")
        elif len(matches) > room:
            p.text(lx1, y1 - 74, f"{pk['lib_scroll'] + 1}-{min(len(matches), pk['lib_scroll'] + room)} of "
                                 f"{len(matches)}  ·  scroll for more", 8, fill=FAINT, anchor="e")
        p.text(lx0, y1 - 74, "Click a track to add it  ·  ▶ to listen  ·  Enter adds the first match", 8, fill=FAINT)

        # ---- playlist (right)
        pl = pk["playlist"]
        p.text(rx0, top + 12, "PLAYLIST", 11, "semi", fill=GOLD_HEX, anchor="w")
        p.text(rx0 + 92, top + 12, f"{len(pl)} track{'s' if len(pl) != 1 else ''}", 9, fill=FAINT, anchor="w")
        if pl:
            box = (rx1 - 80, top, rx1, top + 26)
            p.glass(box, 13, tint=(255, 255, 255, 50 if self.hover_key == "pkclear" else 22))
            p.text((box[0] + box[2]) / 2, top + 13, "Clear", 10, "semi", anchor="center")
            self.hits.append((box, lambda: (pl.clear(), self.redraw()), "pkclear"))
        py_ = sy
        rh2 = 46
        room2 = max(1, int((y1 - 120 - py_) // (rh2 + 4)))
        pk["pl_scroll"] = min(pk["pl_scroll"], max(0, len(pl) - room2))
        for n in range(pk["pl_scroll"], min(len(pl), pk["pl_scroll"] + room2)):
            f = pl[n]
            y = py_ + (n - pk["pl_scroll"]) * (rh2 + 4)
            key = ("pkp", n)
            hot = isinstance(self.hover_key, tuple) and self.hover_key[0].startswith("pkp") and self.hover_key[1] == n
            p.glass((rx0, y, rx1, y + rh2), 12, tint=(255, 255, 255, 34 if hot else 14))
            self.hits.append(((rx0, y, rx1, y + rh2), None, key))
            col = self.TRACK_COLORS[n % len(self.TRACK_COLORS)]
            p.circle(rx0 + 22, y + rh2 / 2, 26, col + (230,))
            p.text(rx0 + 22, y + rh2 / 2, str(n + 1), 9, "semi", fill="#1c1838", anchor="center")
            ax = rx1 - 20
            for k, ic, fn, ok in (("pkpdel", "close", lambda n=n: self.pk_remove(n), True),
                                  ("pkpdown", "down", lambda n=n: self.pk_move(n, 1), n < len(pl) - 1),
                                  ("pkpup", "up", lambda n=n: self.pk_move(n, -1), n > 0),
                                  ("pkplay", "play", lambda f=f: self.listen(f), True)):
                if ok:
                    hk = (k, n)
                    p.circle(ax, y + rh2 / 2, 26, (255, 255, 255, (70 if self.hover_key == hk else 28) if hot else 12))
                    p.icon(ax, y + rh2 / 2, ic, 8, WHITE if hot else FAINT)
                    self.hits.append(((ax - 13, y + rh2 / 2 - 13, ax + 13, y + rh2 / 2 + 13), fn, hk))
                ax -= 30
            r = pk["repeats"].get(f, "1")
            cbox = (ax - 46, y + rh2 / 2 - 12, ax + 10, y + rh2 / 2 + 12)
            hk = ("pkprep", n)
            p.glass(cbox, 12, tint=(255, 225, 74, 70 if self.hover_key == hk else 40) if r != "1"
                    else (255, 255, 255, 46 if self.hover_key == hk else 18))
            p.text((cbox[0] + cbox[2]) / 2, y + rh2 / 2, self.REPEAT_LABELS.get(r, r), 9, "semi", anchor="center")
            self.hits.append((cbox, lambda f=f: self.pk_cycle(f), hk))
            ln = self.pk_len(f)
            room_w = cbox[0] - 12 - (rx0 + 44)
            p.text(rx0 + 44, y + rh2 / 2 - 2, self.fit(Path(f).stem, 10, "semi", room_w), 10, "semi", anchor="sw")
            p.text(rx0 + 44, y + rh2 / 2 + 2, (fmt_len(ln)[:-2] if ln else "…")
                   + ("   ·   preset folder" if f in pk["own"] else ""), 8, fill=FAINT, anchor="nw")
        if not pl:
            p.text(rx0 + 6, py_ + 14, "Empty: click tracks on the left to add them.", 10, fill=FAINT, anchor="w")
        elif len(pl) > room2:
            p.text(rx1, y1 - 100, f"scroll for more ({len(pl)})", 8, fill=FAINT, anchor="e")

        # ---- time check + buttons
        rows = self.clip_rows(self.clip_rules())
        content = sum(k or 0 for *_, k in rows["content"])
        picks = [f for f in pl if f not in pk["own"]]
        fill = any(pk["repeats"].get(f) == "fill" for f in picks)
        total = sum((self.pk_len(f) or 0) * int(pk["repeats"].get(f, "1")) for f in picks
                    if pk["repeats"].get(f, "1") != "fill")
        msg = f"Picked music {fmt_len(total)[:-2]}{' + fill' if fill else ''}   ·   content to cover {fmt_len(content)[:-2]}"
        if fill:
            msg += "   →  covered" if total < content else "   →  already longer: the fill track won't play"
        elif picks and total < content:
            msg += ("   →  shorter: the playlist starts again (Loop is on)" if self.cproj.settings.get("music_loop", True)
                    else "   →  shorter: silence at the end (Loop is off)")
        elif picks:
            msg += "   →  covered"
        p.text(rx0, y1 - 74, msg, 9, fill=DIM, width=rx1 - rx0)
        by = y1 - 52
        for label, fn, key, yellow, bw in (("Use this playlist", lambda: self.close_picker(True), "pkok", True, 190),
                                           ("Cancel", lambda: self.close_picker(), "pkcancel", False, 100)):
            box = (rx1 - bw, by, rx1, by + 38)
            if yellow:
                p.pill(box, ((YELLOW_HI if self.hover_key == key else YELLOW) + (255,)))
                p.text((box[0] + box[2]) / 2, by + 19, label, 11, "semi", fill=YELLOW_INK, anchor="center")
            else:
                p.glass(box, 19, tint=(255, 255, 255, 50 if self.hover_key == key else 22))
                p.text((box[0] + box[2]) / 2, by + 19, label, 11, "semi", anchor="center")
            self.hits.append((box, fn, key))
            rx1 -= bw + 12

    def add_music(self):
        types = [("Audio", " ".join(f"*{e}" for e in sorted(AUDIO_EXT))), ("All files", "*.*")]
        lib = self.cfg.data.get("music_library") or None
        paths = filedialog.askopenfilenames(parent=self, filetypes=types, initialdir=lib, title="Add music")
        if paths:
            self.cproj.music.extend(str(Path(x)).replace("\\", "/") for x in paths)
            self.remember_music()
            self.message = f"Music: added {len(paths)} track(s)"
            self.redraw()

    def remove_music(self, i):
        proj = self.cproj
        if i < len(proj.music):
            f = proj.music.pop(i)
            if f not in proj.music:
                proj.music_repeat.pop(f, None)
            self.remember_music()
            self.message = f"Music: removed {Path(f).name} (from the project only: the file stays)"
            self.redraw()

    def move_music(self, i, d):
        m = self.cproj.music
        j = i + d
        if 0 <= i < len(m) and 0 <= j < len(m):
            m[i], m[j] = m[j], m[i]
            self.remember_music()
            self.redraw()

    def cycle_repeat(self, f):
        """The rule's choice → 2× → 3× → 4× → fill → back to the rule."""
        order = [None, "2", "3", "4", "fill"]
        cur = self.cproj.music_repeat.get(f)
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else None
        if nxt is None:
            self.cproj.music_repeat.pop(f, None)
        else:
            self.cproj.music_repeat[f] = nxt
        self.remember_music()
        self.message = (f"{Path(f).stem}: " + ("as the rule says" if nxt is None else "fills the time left" if nxt == "fill"
                                               else f"plays {nxt}×"))
        self.redraw()

    def toggle_setting(self, key):
        self.commit_sound()
        self.cproj.settings[key] = not bool(self.cproj.settings.get(key))
        self.save_clips()
        self.redraw()

    def cycle_during(self, d):
        self.commit_sound()
        cur = self.cproj.settings.get("music_during", "all")
        opts = list(MUSIC_DURING)
        i = opts.index(cur) if cur in opts else 0
        self.cproj.settings["music_during"] = opts[(i + d) % len(opts)]
        self.save_clips()
        self.redraw()

    def sound_entry(self, key, value):
        e = self.sentries.get(key)
        if e is None:
            box = tk.Frame(self.cv, bg="#1b1640", highlightthickness=1, highlightbackground="#4b4385",
                           highlightcolor=YELLOW_HEX)
            e = tk.Entry(box, bg="#1b1640", fg=WHITE, insertbackground=WHITE, relief="flat", bd=0, justify="right",
                         font=(UI, 10), highlightthickness=0, selectbackground="#5b4fc0", selectforeground=WHITE)
            e.pack(fill="both", expand=True, padx=round(6 * self.k), pady=round(2 * self.k))
            e.bind("<FocusIn>", lambda ev, b=box: b.configure(highlightbackground=YELLOW_HEX))
            e.bind("<FocusOut>", lambda ev, b=box: b.configure(highlightbackground="#4b4385"), add="+")
            e.bind("<Return>", lambda ev: (self.commit_sound(), self.redraw()))
            e.bind("<FocusOut>", lambda ev: self.commit_sound() and self.redraw_later(), add="+")
            e.frame, e.shown = box, None
            self.sentries[key] = e
        if e.shown != (self.cproj_key[0], value) and self.focus_get() is not e:
            e.delete(0, "end")
            e.insert(0, f"{value:g}" if isinstance(value, float) else str(value))
            e.shown = (self.cproj_key[0], value)
        return e

    def commit_sound(self) -> bool:
        """Typed sound settings -> the project (saved). True if something changed."""
        if not self.cproj:
            return False
        changed, bad = False, []
        for key, e in self.sentries.items():
            txt = e.get().strip().replace(",", ".")
            try:
                v = float(txt)
                v = int(v) if v == int(v) and "." not in txt else v
            except ValueError:
                bad.append(key)
                continue
            if self.cproj.settings.get(key) != v:
                self.cproj.settings[key] = v
                changed = True
            shown = f"{v:g}" if isinstance(v, float) else str(v)
            if txt != shown or e.get() != shown:          # "0,6" -> "0.6": show what was saved
                e.delete(0, "end")
                e.insert(0, shown)
            e.shown = (self.cproj_key[0], v)
        if changed:
            self.save_clips()
        if bad:
            self.message = "⚠ Not a number: " + ", ".join(bad) + " (kept the old value)"
            for key in bad:
                self.sentries[key].shown = None
        return changed


    # ================================================================ Render page
    RESOLUTIONS = ["2560x1440", "1920x1080", "1280x720", "3840x2160", "1080x1920"]
    CODEC_HINTS = {"av1-gpu": "NVIDIA AV1: about half the size of x264, as fast (RTX 40+; else x264 is used)",
                   "x264": "plays everywhere, the biggest file", "x265": "15-20 % smaller than x264, about 8× slower"}

    def render_ribbon(self, cols) -> list[str]:
        proj = self.clips_project(cols)
        if not proj:
            return ["Render", "no project yet"]
        s = proj.settings
        return [f"{s.get('width')}×{s.get('height')}  {s.get('fps')} fps", str(s.get("codec")),
                Path(output_default(proj)).name]

    def layout_render(self, p: "Paint", w: float, h: float, cols):
        proj = self.clips_project(cols)
        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20)
        if not proj:
            self.notices(p, w, h)
            p.text((px0 + px1) / 2, (py0 + py1) / 2 - 14, "No project yet", 15, "semi", anchor="center")
            p.text((px0 + px1) / 2, (py0 + py1) / 2 + 16, "Pick the takes on Recordings, then Make project.", 11,
                   fill=DIM, anchor="center")
            self.big_button(p, w, h, "Recordings", lambda: self.show_page("video"), True, "next")
            return
        s = proj.settings
        rules = self.clip_rules()
        self.clip_media([f for sec in SECTIONS for f in getattr(proj, sec)] + list(proj.music))
        rows = self.clip_rows(rules)
        total = sum(k or 0 for r in rows.values() for *_, k in r)
        n_clips = sum(len(r) for r in rows.values())
        out = output_default(proj)
        self.notices(p, w, h, self.message or "Check the settings, then Render video. The description (.txt) is "
                                              "written next to the video at the end.")

        # ---- left: what will be made
        ix0, ix1 = px0 + 28, px1 - 28
        lx1 = ix0 + (ix1 - ix0) * 0.42
        y = py0 + 24
        if not proj.thumbnail and self.run_thumbnail():          # made after Make project
            self.set_thumbnail(self.run_thumbnail())
            proj.thumbnail = self.run_thumbnail()
        cover = proj.cover()
        pic = self.picture(cover) if cover else None
        cw = lx1 - ix0
        ch = cw * 9 / 16
        if pic is not None:
            x0, y0, x1, y1 = p.B((ix0, y, ix0 + cw, y + ch))
            p.composite(rounded_picture(pic, (x1 - x0, y1 - y0), p.K(14)), x0, y0)
            is_thumb = cover == proj.thumbnail
            tag = "THUMBNAIL" if is_thumb else "CARD  ·  no thumbnail yet" if cs.THUMB_OF.get(proj.preset) else "CARD"
            tb = (ix0 + 10, y + 10, ix0 + 26 + p.tw(tag, 8, "semi"), y + 32)
            p.glass(tb, 11, tint=(10, 8, 30, 150))
            p.text(tb[0] + 8, y + 21, tag, 8, "semi", fill=GOLD_HEX, anchor="w")
        else:
            p.glass((ix0, y, ix0 + cw, y + ch), 14, tint=(0, 0, 0, 60))
            p.text(ix0 + cw / 2, y + ch / 2, "no thumbnail or card", 11, fill=FAINT, anchor="center")
        y += ch + 18
        p.text(ix0, y, fmt_len(total), 26, "semi")
        p.text(ix0 + 150, y + 10, f"{n_clips} clips  ·  {len(proj.music)} music track{'s' if len(proj.music) != 1 else ''}",
               11, fill=DIM)
        y += 52
        p.text(ix0, y, "OUTPUT", 9, "semi", fill=GOLD_HEX)
        y += 20
        p.text(ix0, y, self.fit(out, 10, "", cw), 10, fill=WHITE)
        y += 26
        txt = Path(out).with_suffix(".txt")
        chips = [("Change…", "folder", self.pick_output, "rout"),
                 ("Open folder", "folder", lambda: self.open_output(out), "ropen"),
                 ("Write description", "edit", self.write_description, "rdesc"),
                 ("Copy tags", "check", self.copy_tags, "rtags")]
        cx = ix0
        for label, ic, fn, key in chips:
            bw = 46 + p.tw(label, 10, "semi")
            if cx + bw > lx1 + 4:
                cx, y = ix0, y + 38
            box = (cx, y, cx + bw, y + 30)
            p.glass(box, 15, tint=(255, 255, 255, 50 if self.hover_key == key else 22))
            p.icon(cx + 18, y + 15, ic, 9)
            p.text(cx + 32, y + 15, label, 10, "semi", anchor="w")
            self.hits.append((box, fn, key))
            cx += bw + 10
        y += 44
        if Path(out).exists():
            st = Path(out).stat()
            p.text(ix0, y, f"Already rendered {time.strftime('%d/%m %H:%M', time.localtime(st.st_mtime))}, "
                           f"{cleanup.fmt_size(st.st_size)}: rendering again replaces it"
                   + (" (and its description)." if txt.exists() else "."), 9, fill=FAINT, width=cw, lines=2)

        # ---- right: video settings
        rx0 = lx1 + 40
        p.glass((rx0, py0 + 24, ix1, py1 - 24), 16, tint=(10, 8, 30, 70))
        y = py0 + 40
        rows_v = (("Resolution", "res", "cycle", ""), ("Frames per second", "fps", "num", "fps"),
                  ("Codec", "codec", "cycle", ""), ("Quality", "crf", "num", "lower = better, bigger (23 = good)"),
                  ("Fade between clips", "fade", "num", "s, 0 = hard cut"),
                  ("Still pictures last", "image_duration", "num", "s (when the rule doesn't say)"))
        # the fields' column starts where the longest hint still fits inside the panel
        fx = ix1 - 20 - max(230, 80 + max(p.tw(r[3], 8) for r in rows_v))
        fx = max(fx, rx0 + 28 + max(p.tw(r[0], 10) for r in rows_v) + 16)
        p.text(rx0 + 20, y + 8, "VIDEO", 9, "semi", fill=GOLD_HEX, anchor="w")
        y += 30
        res = f"{s.get('width')}x{s.get('height')}"
        for label, key, kind, hint in rows_v:
            p.text(rx0 + 28, y + 14, label, 10, fill=DIM, anchor="w")
            if kind == "num":
                e = self.sound_entry(key, s.get(key, ""))
                self.widgets.append((e.frame, (fx, y, fx + 70, y + 28)))
                p.text(fx + 80, y + 14, self.fit(hint, 8, "", ix1 - 12 - fx - 80), 8, fill=FAINT, anchor="w")
            else:
                cur = res if key == "res" else str(s.get(key))
                box = (fx, y + 1, fx + 230, y + 27)
                p.glass(box, 13, tint=(255, 255, 255, 30))
                p.text((box[0] + box[2]) / 2, y + 14, cur, 10, "semi", anchor="center")
                for d, ic, bx in ((-1, "left", box[0] + 14), (1, "right", box[2] - 14)):
                    hk = ("rcyc", key, d)
                    p.icon(bx, y + 14, ic, 8, WHITE if self.hover_key == hk else DIM)
                    self.hits.append(((bx - 13, box[1], bx + 13, box[3]), lambda k=key, d=d: self.cycle_video(k, d), hk))
                if key == "codec":
                    y += 30
                    p.text(fx + 230, y + 8, self.fit(self.CODEC_HINTS.get(cur, ""), 8, "", fx + 230 - rx0 - 28), 8,
                           fill=FAINT, anchor="e")
            y += 38

        # ---- progress
        f, msg = self.rprog
        if self.rendering or msg:
            by0 = py1 - 90
            p.rect((rx0 + 28, by0, ix1 - 28, by0 + 8), (255, 255, 255, 30))
            p.rect((rx0 + 28, by0, rx0 + 28 + (ix1 - rx0 - 56) * max(0.0, min(1.0, f)), by0 + 8), YELLOW + (255,))
            p.text(rx0 + 28, by0 + 18, self.fit(f"{f * 100:4.1f} %   {msg}", 10, "", ix1 - rx0 - 56), 10, fill=DIM)

        if self.rendering:
            bx, by, bw, bh = self.big_button(p, w, h, f"Rendering… {self.rprog[0] * 100:.0f} %", lambda: None, False,
                                             "render")
            self.round_button(p, w - 36 - 37, by + bh / 2, "close", self.cancel_render, "rcancel")
        else:
            bx, by, bw, bh = self.big_button(p, w, h, "Render video", self.start_render, True, "render")
            self.round_button(p, w - 36 - 37, by + bh / 2, "folder", lambda: self.open_output(out), "rfolder")

    def cycle_video(self, key, d):
        self.commit_sound()
        s = self.cproj.settings
        if key == "res":
            cur = f"{s.get('width')}x{s.get('height')}"
            opts = self.RESOLUTIONS if cur in self.RESOLUTIONS else [cur] + self.RESOLUTIONS
            wv, hv = opts[(opts.index(cur) + d) % len(opts)].split("x")
            s["width"], s["height"] = int(wv), int(hv)
        else:
            opts = list(CODECS)
            cur = s.get("codec")
            s["codec"] = opts[((opts.index(cur) if cur in opts else 0) + d) % len(opts)]
        self.save_clips()
        self.redraw()

    def pick_output(self):
        proj = self.cproj
        cur = output_default(proj)
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".mp4", filetypes=[("MP4", "*.mp4")],
                                         initialdir=str(Path(cur).parent), initialfile=Path(cur).name)
        if f:
            proj.settings["output"] = str(Path(f)).replace("\\", "/")
            self.save_clips()
            self.redraw()

    def open_output(self, out):
        out = Path(out)
        if out.exists():
            subprocess.Popen(f'explorer /select,"{out}"')
        elif out.parent.is_dir():
            os.startfile(out.parent)

    def render_inputs(self):
        """(project, rules, output) ready to use, or None with the reason in the notices."""
        self.commit_sound()
        proj, rules = self.cproj, self.clip_rules()
        if rules is None:
            self.message = "⚠ No rules for this preset: fix rules.json (✎ on the Clips page)."
        elif not any(getattr(proj, sec) for sec in SECTIONS):
            self.message = "Add some clips first (Clips page)."
        elif missing := [f for sec in SECTIONS for f in getattr(proj, sec) if not Path(f).exists()]:
            self.message = f"⚠ File not found: {Path(missing[0]).name}" + (f" (+{len(missing) - 1})" if len(missing) > 1 else "")
        else:
            return proj, rules, output_default(proj)     # the automatic name isn't saved: it follows the folder
        self.redraw()
        return None

    def description_text(self, proj, rules) -> str:
        cfg, values = self.book.description(proj.preset)
        return description.build(plan(proj, rules), proj.card[0] if proj.card else None, cfg, values, proj.music,
                                 preset=proj.preset)

    def start_render(self):
        if self.rendering:
            return
        got = self.render_inputs()
        if not got:
            return
        proj, rules, out = got
        self.remember_music()
        import copy
        proj = copy.deepcopy(proj)                 # edits made while it renders don't change this render
        self.rendering, self.rprog = True, (0.0, "Starting…")
        self.message = f"Rendering {Path(out).name}…"
        self.renderer = Renderer(proj, rules, lambda f, m: self.calls.put(
            lambda f=f, m=m: (setattr(self, "rprog", (f, m)), self.redraw_later())))

        def work():
            try:
                self.renderer.render(out)
                left = 0
                try:
                    self.calls.put(lambda: (setattr(self, "rprog", (1.0, "Writing the description (looking up the "
                                                                         "songs on YouTube)…")), self.redraw_later()))
                    text = self.description_text(proj, rules)
                    description.write(out, text)
                    left = text.count("?:??")
                except Exception:                  # never fail a render over the description
                    pass
                self.calls.put(lambda: self.render_done(out, left))
            except Cancelled:
                self.calls.put(lambda: self.render_end("Render cancelled.", (0.0, "")))
            except Exception as e:
                msg = str(e)
                self.calls.put(lambda: self.render_end(f"⚠ Render failed: {msg[:300]}", (0.0, "")))
        threading.Thread(target=work, daemon=True).start()
        self.redraw()

    def render_end(self, message, prog):
        self.rendering, self.renderer, self.rprog = False, None, prog
        self.message = message
        self.redraw()

    def render_done(self, out, left):
        self._final_thumbs.pop(out, None)
        self.render_end(f"Done: {Path(out).name} (+ its description)"
                        + (f". {left} chapter time(s) left as ?:??" if left else ""), (1.0, "Done"))
        if self.page == "render":
            self.show_page("done")
            self.message = f"Rendered {Path(out).name}. Publish it, or clean up."
            self.redraw()

    def cancel_render(self):
        if self.renderer:
            self.renderer.cancel()
            self.rprog = (self.rprog[0], "Cancelling…")
            self.redraw()

    def write_description(self, project_file: str = "", why: str = ""):
        """Write (again) the video's .txt: the open project's, or project_file's (the Done page's)."""
        if project_file:
            try:
                proj = Project.load(project_file)
                self.clip_rules()
                rules = self.book.ruleset(proj.preset)
                out = output_default(proj)
            except Exception as e:
                self.message = f"⚠ Description failed: {e}"
                return self.redraw()
        else:
            got = self.render_inputs()
            if not got:
                return
            proj, rules, out = got
        self.message = (why + " " if why else "") + "Writing the description (looking up the songs on YouTube)…"
        self.redraw()

        def work():
            try:
                text = self.description_text(proj, rules)
                path = description.write(out, text)
                n = text.count("?:??")
                msg = (why + " " if why else "") + f"Description written: {Path(path).name}" + (
                    f" ({n} chapter time(s) left as ?:??: they are filled in by the render)" if n else "")
            except Exception as e:
                msg = f"⚠ Description failed: {e}"
            self.calls.put(lambda: (setattr(self, "message", msg), self.redraw()))
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def phases_saved_at(take: str, preset: str) -> float:
        """When the take's phases were last saved in Study (0: not in the library)."""
        try:
            from .phases import Library, video_id
            f = Library(preset).dir / f"{video_id(take)}.json"
            return f.stat().st_mtime if f.exists() else 0.0
        except Exception:
            return 0.0

    def copy_tags(self):
        got = self.render_inputs()
        if not got:
            return
        proj, rules, out = got
        cfg, values = self.book.description(proj.preset)

        def work():
            try:
                tags = description.tags_text(plan(proj, rules), proj.card[0] if proj.card else None, cfg, values,
                                             preset=proj.preset)
            except Exception as e:
                tags = None
                err = str(e)

            def ui():
                if tags:
                    self.clipboard_clear()
                    self.clipboard_append(tags)
                    self.update()
                    self.message = (f"Tags copied: {tags.count(',') + 1} tags, "
                                    f"{description.yt_len(tags.split(','))}/{description.TAGS_LIMIT} characters")
                elif tags is None:
                    self.message = f"⚠ Tags failed: {err}"
                else:
                    self.message = "No tags for this preset (\"tags\" in rules.json)"
                self.redraw()
            self.calls.put(ui)
        threading.Thread(target=work, daemon=True).start()


    def find_project(self, cols) -> str:
        """The project of these takes: the one Make project just wrote, else the newest .vmproj of the preset
        that uses one of the chosen takes."""
        if self.project_path and Path(self.project_path).exists():
            return self.project_path
        chosen = {os.path.normcase(os.path.normpath(s.chosen)) for c in cols for s in c if s.chosen}
        best = ("", 0.0)
        for f in (APP_DIR / self.preset()).glob("*.vmproj") if self.preset() else []:
            try:
                content = json.loads(f.read_text(encoding="utf-8")).get("content", [])
            except Exception:
                continue
            if chosen & {os.path.normcase(os.path.normpath(c)) for c in content} and f.stat().st_mtime > best[1]:
                best = (str(f), f.stat().st_mtime)
        return best[0]

    def final_video(self, cols) -> tuple[str, str]:
        """(project, rendered video) — the video may not exist yet."""
        pp = self.find_project(cols)
        if not pp:
            return "", ""
        try:
            return pp, output_default(Project.load(pp))
        except Exception:
            return pp, ""

    def take_sets(self, cols, loose) -> dict[str, list[str]]:
        used = [s.chosen for c in cols for s in c if s.chosen]
        others = [t.path for c in cols for s in c for t in s.takes if t.path != s.chosen]
        return {"used": used, "others": others, "loose": [r.path for r in loose]}

    def final_thumb(self, video: str) -> str:
        """A frame of the finished video (made in the background, then redrawn)."""
        try:
            key = f"{video}|{os.path.getmtime(video)}"
        except OSError:
            return ""
        if key not in self._final_thumbs:
            self._final_thumbs[key] = ""
            out = THUMBS / (hashlib.md5(key.encode()).hexdigest()[:16] + "_final.jpg")

            def work():
                try:
                    if not out.exists():
                        THUMBS.mkdir(parents=True, exist_ok=True)
                        img = idf.grab(video, probe(video).duration * 0.35)
                        img.resize((640, 360), Image.LANCZOS).save(out, quality=88)
                    self.calls.put(lambda: (self._final_thumbs.__setitem__(key, str(out)), self.redraw()))
                except Exception:
                    pass
            threading.Thread(target=work, daemon=True).start()
        return self._final_thumbs[key]

    def done_ribbon(self, cols) -> list[str]:
        pp, video = self.final_video(cols)
        if not pp:
            return ["Done?", "no project yet"]
        if not video or not Path(video).exists():
            return ["Done?", Path(pp).stem[:40], "not rendered yet"]
        title = cleanup.title_of(video)
        return ["Finished video", title if len(title) <= 46 else title[:44] + "…"]

    def layout_done(self, p: "Paint", w: float, h: float, cols, loose):
        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20)
        pp, video = self.final_video(cols)
        rendered = bool(video) and Path(video).exists()
        # left: the finished video
        vx0, vy0 = px0 + 26, py0 + 24
        vw = min((px1 - px0) * 0.5, (py1 - py0 - 110) * 16 / 9)
        vh = vw * 9 / 16
        if rendered:
            pic = self.picture(self.final_thumb(video))
            if pic is not None:
                x0, y0, x1, y1 = p.B((vx0, vy0, vx0 + vw, vy0 + vh))
                p.composite(rounded_picture(pic, (x1 - x0, y1 - y0), p.K(14)), x0, y0)
            else:
                p.glass((vx0, vy0, vx0 + vw, vy0 + vh), 14, tint=(0, 0, 0, 60))
            hot = self.hover_key == "watch"
            p.outline((vx0, vy0, vx0 + vw, vy0 + vh), 14, (255, 255, 255, 150 if hot else 70), 1)
            p.circle(vx0 + vw / 2, vy0 + vh / 2, 64, (20, 16, 40, 210 if hot else 170))
            p.icon(vx0 + vw / 2 + 2, vy0 + vh / 2, "play", 18, YELLOW_HEX)
            self.hits.append(((vx0, vy0, vx0 + vw, vy0 + vh), lambda v=video: os.startfile(v), "watch"))
            try:
                info = probe(video)
                dur = f"{int(info.duration // 60)}:{int(info.duration % 60):02d}"
            except Exception:
                dur = "?"
            stamp = time.strftime("%d/%m %H:%M", time.localtime(os.path.getmtime(video)))
            has_txt = Path(video).with_suffix(".txt").exists()
            title, room = cleanup.title_of(video), int(vw / 7.6)
            p.text(vx0, vy0 + vh + 14, title if len(title) <= room else title[:room - 1] + "…", 11, "semi")
            p.text(vx0, vy0 + vh + 40, f"{Path(video).name}  ·  {dur}  ·  {cleanup.fmt_size(cleanup.size_of([video]))}"
                   f"  ·  rendered {stamp}  ·  {'description ✓' if has_txt else 'no description'}", 9, fill=FAINT, width=vw)
            # Publish on YouTube
            py = vy0 + vh + 72
            done = youtube.published(video)
            if done:
                label = f"On YouTube ({done.get('privacy', '')}) · open in Studio"
                fn = lambda u=done.get("studio") or done.get("url"): os.startfile(u)
            elif self.uploading:
                self.draw_upload(p, vx0, py, vw)
                label = None
            else:
                label, fn = "Publish on YouTube", (lambda v=video, pj=pp: self.open_publish(v, pj))
            if label:
                box = (vx0, py, vx0 + 56 + p.tw(label, 10, "semi"), py + 38)
                p.glass(box, 19, tint=(255, 60, 60, 90 if self.hover_key == "yt" else 60) if not done
                        else (255, 255, 255, 50 if self.hover_key == "yt" else 26))
                p.icon(vx0 + 20, py + 19, "check" if done else "play", 10)
                p.text(vx0 + 38, py + 19, label, 10, "semi", anchor="w")
                self.hits.append((box, fn, "yt"))
        else:
            p.glass((vx0, vy0, vx0 + vw, vy0 + vh), 14, tint=(0, 0, 0, 60))
            lines = (("No project yet", "Recordings → Make project, render it in Video Maker, then come back here.")
                     if not pp else
                     ("Not rendered yet", f"Render {Path(pp).stem} in Video Maker: it shows up here when it's written."))
            p.text(vx0 + vw / 2, vy0 + vh / 2 - 14, lines[0], 14, "semi", fill=DIM, anchor="center")
            p.text(vx0 + vw / 2, vy0 + vh / 2 + 14, lines[1], 10, fill=FAINT, anchor="center", width=vw - 40)

        # right: what happens on confirm
        sets = self.take_sets(cols, loose)
        dest = self.cfg.data.get("finished_folder") or str(videos_dir())
        rx0, rx1 = vx0 + vw + 40, px1 - 26
        y = py0 + 24
        p.text(rx0, y, "WHEN YOU CONFIRM", 10, "semi", fill=GOLD_HEX)
        y += 32
        rows = [("move", "Move the video and its description", f"to {short_path(dest)}, named after its title", rendered)]
        for key, label in (("used", "Takes used in the video"), ("others", "Other takes of this run"),
                           ("loose", "Files not recognised")):
            files = cleanup.with_sidecars(sets[key])
            if sets[key]:
                rows.append((key, f"{label}  ({len(sets[key])})",
                             f"to the Recycle Bin  ·  {cleanup.fmt_size(cleanup.size_of(files))}", True))
        for key, label, detail, possible in rows:
            on = self.done_opts[key] and possible
            box = (rx0, y - 4, rx1, y + 44)
            hot = self.hover_key == f"opt:{key}"
            if hot:
                p.glass(box, 12, tint=(255, 255, 255, 22))
            if on:
                p.circle(rx0 + 18, y + 14, 24, YELLOW + (255,))
                p.icon(rx0 + 18, y + 14, "check", 8, YELLOW_INK)
            else:
                p.outline((rx0 + 6, y + 2, rx0 + 30, y + 26), 12, (255, 255, 255, 120), 1)
            p.text(rx0 + 42, y + 2, label, 11, "semi", fill=WHITE if possible else FAINT)
            p.text(rx0 + 42, y + 24, detail, 9, fill=DIM if possible else FAINT, width=rx1 - rx0 - 50)
            if possible:
                self.hits.append((box, lambda k=key: self.toggle_opt(k), f"opt:{key}"))
            y += 58
        y += 6
        p.text(rx0, y, "ALWAYS KEPT", 10, "semi", fill=GOLD_HEX)
        y += 26
        for line in ("The card and its description (Template Generator output)",
                     "The project file (.vmproj) and the preset folders, Output included",
                     "Nothing is deleted for good: the Recycle Bin can restore every take"):
            p.text(rx0, y, line, 9, fill=DIM, width=rx1 - rx0)
            y += 20
        study = self.preset() == "SUPERSTRING" and sets["used"]
        if study:
            y += 12
            box = (rx0, y, rx0 + 330, y + 36)
            p.glass(box, 18, tint=(255, 255, 255, 50 if self.hover_key == "study" else 26))
            p.icon(rx0 + 22, y + 18, "edit", 11)
            p.text(rx0 + 42, y + 18, "Label the fight in Study first (phase library)", 10, "semi", anchor="w")
            self.hits.append((box, lambda v=sets["used"][0]: self.open_study(v), "study"))
        if rendered and pp:
            # the description is older than what it is made of: the phases (Study) or the card's .txt (Week…)
            txt = Path(video).with_suffix(".txt")
            why = ""
            if txt.exists():
                made = txt.stat().st_mtime
                if study and self.phases_saved_at(sets["used"][0], "SUPERSTRING") > made:
                    why = "phases changed"
                else:
                    try:
                        card = Project.load(pp).card
                        ctxt = Path(card[0]).with_suffix(".txt") if card else None
                        if ctxt and ctxt.exists() and ctxt.stat().st_mtime > made:
                            why = "card changed"
                    except Exception:
                        pass
            stale = bool(why)
            label = "Rewrite description" + (f"  ·  {why}" if why else "")
            y += 46 if study else 12
            label = self.fit(label, 10, "semi", rx1 - rx0 - 60)
            box = (rx0, y, rx0 + max(330, 60 + p.tw(label, 10, "semi")), y + 36)
            p.glass(box, 18, tint=(255, 214, 64, 110 if self.hover_key == "redesc" else 80) if stale
                    else (255, 255, 255, 50 if self.hover_key == "redesc" else 26))
            p.icon(rx0 + 22, y + 18, "edit", 11)
            p.text(rx0 + 42, y + 18, label, 10, "semi", anchor="w")
            self.hits.append((box, lambda pj=pp: self.write_description(pj), "redesc"))

        self.notices(p, w, h, self.message or ("Watch it once more, then confirm: it's done." if rendered else
                                               "This step tidies up once the video is rendered and OK."))
        ready = rendered and not self.cleaning and not self.pending and not self.uploading and not self.rendering
        bx, by, bw, bh = self.big_button(p, w, h, "Cleaning up…" if self.cleaning else "It's done · Clean up",
                                         self.clean_up if ready else self.not_done, ready, "clean")
        self.round_button(p, w - 36 - 37, by + bh / 2, "back", lambda: self.show_page("video"), "back")

    # ------------------------------------------------------------ publish on YouTube
    def open_publish(self, video: str, project: str):
        if youtube.published(video):
            return
        PublishDialog(self, video, project)

    def start_upload(self, post: "youtube.Post", playlist_title: str):
        self.uploading = "Uploading… 0 %"
        self.up_prog = (0.0, "Signing in…")
        self.up_cancel = cancel = threading.Event()
        self.message = f"Uploading “{post.title}” ({post.privacy})…"
        self.redraw()

        def progress(frac, msg):
            self.calls.put(lambda: (setattr(self, "uploading", f"Uploading… {frac * 100:.0f} %"),
                                    setattr(self, "up_prog", (frac, msg)), self.redraw_later()))

        def work():
            try:
                yt = youtube.service(interactive=False)
                res = youtube.upload(yt, post, progress, cancel)
                msg = (f"On YouTube: {res['url']}  ({res['privacy']}"
                       + (f", goes public {post.publish_at[:16].replace('T', ' ')} UTC" if post.publish_at else "") + ")"
                       + (f"  ·  playlist {playlist_title}" if playlist_title and not res["warnings"] else "")
                       + ("  ·  ⚠ " + "; ".join(res["warnings"]) if res["warnings"] else ""))
            except youtube.Cancelled as c:
                if c.removed:
                    msg = "Upload cancelled, and the unfinished video was deleted from your channel."
                else:
                    msg = ("Upload cancelled. ⚠ The unfinished video couldn't be found to delete: check YouTube Studio "
                           "→ Content and delete it there.")
            except Exception as e:
                msg = f"⚠ Upload failed: {youtube._reason(e) if hasattr(e, 'content') else e}"
            self.calls.put(lambda: (setattr(self, "uploading", ""), setattr(self, "up_cancel", None),
                                    setattr(self, "up_prog", (0.0, "")), setattr(self, "message", msg), self.redraw()))
        threading.Thread(target=work, daemon=True).start()

    def draw_upload(self, p, x0, y, w):
        """The upload's bar under the video: percentage, MB sent, speed, time left, and Cancel."""
        frac, msg = self.up_prog
        stopping = self.up_cancel is not None and self.up_cancel.is_set()
        bx1 = x0 + w - 130
        p.text(x0, y + 4, "Cancelling…" if stopping else f"Uploading to YouTube  {frac * 100:.0f} %", 11, "semi")
        p.rect((x0, y + 28, bx1, y + 36), (255, 255, 255, 30))
        p.rect((x0, y + 28, x0 + (bx1 - x0) * max(0.0, min(1.0, frac)), y + 36), (255, 70, 70, 255))
        p.text(x0, y + 44, self.fit(msg, 9, "", bx1 - x0), 9, fill=FAINT)
        if not stopping:
            box = (x0 + w - 110, y + 6, x0 + w, y + 40)
            p.glass(box, 17, tint=(255, 255, 255, 56 if self.hover_key == "upcancel" else 24))
            p.icon(box[0] + 20, y + 23, "close", 9)
            p.text(box[0] + 36, y + 23, "Cancel", 10, "semi", anchor="w")
            self.hits.append((box, self.cancel_upload, "upcancel"))

    def cancel_upload(self):
        if self.up_cancel is not None and not self.up_cancel.is_set():
            self.up_cancel.set()
            self.message = "Stopping the upload after the piece being sent…"
            self.redraw()

    def toggle_opt(self, key: str):
        self.done_opts[key] = not self.done_opts[key]
        self.redraw()

    def not_done(self):
        if not self.cleaning:
            self.message = "Render the video in Video Maker first: this step needs the finished file."
            self.redraw()

    def open_study(self, video: str):
        """The Phase Study page on the fight; back here, the description is rewritten if phases were saved."""
        self._study_wait = (video, self.phases_saved_at(video, "SUPERSTRING"))
        self.message = "Back from Phase Study: the description is rewritten if you saved the phases."
        self.shell.switch("study", video=video, preset="SUPERSTRING", back=True)

    def on_show(self):
        wait = getattr(self, "_study_wait", None)
        if wait and self.phases_saved_at(wait[0], "SUPERSTRING") > wait[1]:
            self._study_wait = None
            pp, _ = self.final_video(self.slots()[0])
            if pp:
                self.write_description(pp, "Phases saved in Study.")

    def clean_up(self):
        cols, loose = self.slots()
        pp, video = self.final_video(cols)
        if not video or not Path(video).exists() or self.cleaning:
            return
        sets = self.take_sets(cols, loose)
        dest = self.cfg.data.get("finished_folder") or str(videos_dir())
        trash = [f for k in ("used", "others", "loose") if self.done_opts[k] for f in cleanup.with_sidecars(sets[k])]
        lines = []
        if self.done_opts["move"]:
            lines.append(f"• Move {Path(video).name} (+ .txt) to {dest}, as “{cleanup.file_name(cleanup.title_of(video))}”")
        if trash:
            lines.append(f"• Send {len([f for f in trash if f.suffix.lower() in VIDEO_EXT])} takes "
                         f"({cleanup.fmt_size(cleanup.size_of(trash))}) to the Recycle Bin")
        if not lines:
            self.message = "Nothing ticked: nothing to do."
            return self.redraw()
        msg = "The video is OK and finished?" + chr(10) * 2 + chr(10).join(lines) + chr(10) * 2 + \
            "The Recycle Bin can restore the takes."
        if not messagebox.askyesno("It's done?", msg, parent=self):
            return
        self.cleaning = True
        self.message = "Cleaning up…"
        self.redraw()
        move = self.done_opts["move"]

        def work():
            report = []
            try:
                if move:
                    moved = cleanup.move_final(video, dest)
                    report.append(f"Video moved to {short_path(moved[0].parent)}")
                done, failed = cleanup.recycle(trash)
                if done:
                    report.append(f"{len(done)} files in the Recycle Bin")
                if failed:
                    report.append(f"⚠ {len(failed)} could not be moved (open in a player?): "
                                  + ", ".join(f.name for f in failed[:3]))
            except Exception as e:
                report.append(f"⚠ {e}")
            self.calls.put(lambda: self.cleaned("  ·  ".join(report)))
        threading.Thread(target=work, daemon=True).start()

    def cleaned(self, report: str):
        self.cleaning = False
        self.project_path, self.card_out, self.draft_key = "", "", None
        self.choices.clear()
        self.scan()
        self.message = report or "Done."
        self.redraw()

    def headline(self) -> str:
        p = self.preset()
        return {"MEMORIAL": "Memorial Arena", "SUPERSTRING": "Superstring", "STARWARD": "Starward",
                "ANOMALY": "Anomaly"}.get(p, "Recordings")

    def ribbon_parts(self, card, cols) -> list[str]:
        n = len(self.recs)
        parts = [f"{n} recording{'s' if n != 1 else ''}"]
        if card:
            title = card.title
            for word in ("Honkai Impact 3rd", "Exalted", "Memorial Arena"):
                title = title.replace(word, "")
            parts.append(title.strip() or Path(card.path).stem)
        else:
            parts.append("no card yet")
        if self.pending:
            parts.append("reading…")
        else:
            ok = sum(1 for c in cols for s in c if s.takes)
            parts.append(f"{ok}/{sum(len(c) for c in cols)} ready" if cols else "nothing found")
        return parts

    def short_folder(self) -> str:
        p = Path(self.folder)
        return "…\\" + "\\".join(p.parts[-2:]) if len(p.parts) > 2 else str(p)

    # ------------------------------------------------------------ events
    def hit(self, e):
        ex, ey = e.x / self.k, e.y / self.k
        for (x0, y0, x1, y1), fn, key in reversed(self.hits):
            if x0 <= ex <= x1 and y0 <= ey <= y1:
                return fn, key, (x0, y0, x1, y1)
        return None, None, None

    def on_click(self, e):
        if self.page == "card":
            self.cv.focus_set()                       # leaving a text field keeps what was typed
        fn, _, _ = self.hit(e)
        if fn:
            fn()

    def on_double(self, e):
        """Double-click watches a take or a clip; anywhere else it counts as a second click (False)."""
        _, key, _ = self.hit(e)
        if isinstance(key, tuple) and key[0] == "tile":
            os.startfile(key[1])   # watch it in the default player
        elif isinstance(key, tuple) and key[0] == "clip" and self.cproj:
            files = getattr(self.cproj, key[1])
            if key[2] < len(files) and Path(files[key[2]]).exists():
                os.startfile(files[key[2]])
        else:
            return False

    def on_wheel(self, e):
        if self.sheet is not None:
            return self.sheet.wheel(e.delta)
        if self.page == "card" and self.tg_wheel(e):
            return
        if self.pk and self.page == "music":
            side = "lib_scroll" if e.x / self.k < self.pk["split"] else "pl_scroll"
            self.pk[side] = max(0, self.pk[side] - int(e.delta / 120) * 3)
            self.redraw_later()
        elif self.page in ("clips", "music"):
            self.clips_scroll = max(0.0, self.clips_scroll - e.delta / 120 * 60)
            self.redraw_later()

    def on_motion(self, e):
        fn, key, box = self.hit(e)
        cursor = "hand2" if fn else ""
        if self.cv.cget("cursor") != cursor:
            self.cv.configure(cursor=cursor)
        self.set_hover(key if fn else None, box)      # an overlay: moving the mouse never repaints the page

    def choose(self, slot: Slot, rec: Rec):
        self.choices[slot.key] = rec.path
        self.message = f"{slot.title}: using {Path(rec.path).name}"
        self.redraw()

    def pick_folder(self):
        f = filedialog.askdirectory(parent=self, initialdir=self.folder, title="Recordings folder")
        if f:
            self.load(f)

    def open_card_folder(self):
        if Path(self.cfg.card_folder).is_dir():
            os.startfile(self.cfg.card_folder)

    def not_ready(self):
        self.message = "Still reading…" if self.pending else self.summary()
        self.redraw()

    # ------------------------------------------------------------ result
    def make_project(self):
        cols, _ = self.slots()
        content = [s.chosen for c in cols for s in c if s.chosen]
        preset = self.preset()
        if preset not in self.book.presets:
            self.message = "Can't tell which preset this is (no results screen read)."
            return self.redraw()
        pdir = APP_DIR / preset
        last = pdir / f"{preset}.vmproj"
        proj = Project.load(last) if last.exists() else scan_folder(pdir)
        proj.preset = preset
        proj.content = content
        card = self.card()
        png = None
        if self.card_out and Path(self.card_out).exists():       # the card just made in the Card step
            png = Path(self.card_out)
        elif card:
            png = next((Path(card.path).with_suffix(e) for e in (".png", ".jpg")
                        if Path(card.path).with_suffix(e).exists()), None)
        if png:
            proj.card = [str(png).replace("\\", "/")]
        thumb = self.run_thumbnail()
        if thumb:
            proj.thumbnail = thumb.replace("\\", "/")
        proj.rules_file = str(default_rules_path())
        name = png.stem if png else Path(card.path).stem if card else preset
        out = pdir / f"{name}.vmproj"
        proj.save(out)
        self.project_path = str(out)
        self.cproj_key = ("", 0.0)              # read it again
        self.show_page("clips")
        self.message = f"Project saved: {out.name}. Check the clips, then Music & Render."
        self.redraw()


class PublishDialog(tk.Toplevel):
    """What goes to YouTube, from the video's .txt, editable; Upload starts it in the background."""
    BG, FIELD, LINE = "#16123a", "#221c52", "#4b4385"

    def __init__(self, app: Recordings, video: str, project: str):
        super().__init__(app)
        self.app, self.video = app, video
        self.title("Publish on YouTube")
        self.configure(bg=self.BG)
        self.transient(app.winfo_toplevel())
        k = app.k
        self.geometry(f"{int(760 * k)}x{int(720 * k)}+{app.winfo_rootx() + int(200 * k)}+{app.winfo_rooty() + int(40 * k)}")
        self.post = youtube.read_post(video)
        try:
            self.post.thumbnail = Project.load(project).cover() if project else ""
        except Exception:
            self.post.thumbnail = ""
        self.preset = app.preset()
        self.lists: list[tuple[str, str]] = []
        pad = dict(padx=int(18 * k), pady=(int(10 * k), 0))
        f = (UI, 10)

        def label(text):
            tk.Label(self, text=text, bg=self.BG, fg=GOLD_HEX, font=(UI_SEMI, 9), anchor="w").pack(fill="x", **pad)

        def entry(value):
            e = tk.Entry(self, bg=self.FIELD, fg=WHITE, insertbackground=WHITE, relief="flat", font=f,
                         highlightthickness=1, highlightbackground=self.LINE, highlightcolor=YELLOW_HEX)
            e.insert(0, value)
            e.pack(fill="x", padx=int(18 * k), pady=(int(4 * k), 0), ipady=int(4 * k))
            return e

        self.account = tk.Label(self, bg=self.BG, fg=DIM, font=f, anchor="w")
        self.account.pack(fill="x", padx=int(18 * k), pady=(int(14 * k), 0))
        label("TITLE")
        self.e_title = entry(self.post.title)
        row = tk.Frame(self, bg=self.BG)
        row.pack(fill="x", **pad)
        for i, (lab, attr) in enumerate((("VISIBILITY", "vis"), ("GOES PUBLIC AT (optional, your time: 2026-12-12 18:00)", "when"))):
            col = tk.Frame(row, bg=self.BG)
            col.pack(side="left", fill="x", expand=i == 1, padx=(0 if i == 0 else int(14 * k), 0))
            tk.Label(col, text=lab, bg=self.BG, fg=GOLD_HEX, font=(UI_SEMI, 9), anchor="w").pack(fill="x")
            if attr == "vis":
                self.vis = ttk.Combobox(col, values=["private", "unlisted", "public"], state="readonly", width=12)
                self.vis.set("private")
                self.vis.pack(anchor="w", pady=(int(4 * k), 0))
            else:
                self.when = tk.Entry(col, bg=self.FIELD, fg=WHITE, insertbackground=WHITE, relief="flat", font=f,
                                     highlightthickness=1, highlightbackground=self.LINE, highlightcolor=YELLOW_HEX)
                self.when.pack(fill="x", pady=(int(4 * k), 0), ipady=int(3 * k))
        label("PLAYLIST")
        self.pl = ttk.Combobox(self, values=["(none)"], state="readonly")
        self.pl.set("(none)")
        self.pl.pack(fill="x", padx=int(18 * k), pady=(int(4 * k), 0))
        label("THUMBNAIL")
        trow = tk.Frame(self, bg=self.BG)
        trow.pack(fill="x", padx=int(18 * k), pady=(int(4 * k), 0))
        self.thumb_lbl = tk.Label(trow, text=Path(self.post.thumbnail).name or "(none: YouTube picks a frame)",
                                  bg=self.BG, fg=DIM, font=f, anchor="w")
        self.thumb_lbl.pack(side="left", fill="x", expand=True)
        tk.Button(trow, text="Change…", command=self.pick_thumb, bg=self.FIELD, fg=WHITE, relief="flat",
                  activebackground=self.LINE, activeforeground=WHITE, font=f).pack(side="right")
        label(f"TAGS ({len(self.post.tags)})")
        self.e_tags = entry(", ".join(self.post.tags))
        label("DESCRIPTION")
        self.desc = tk.Text(self, bg=self.FIELD, fg=WHITE, insertbackground=WHITE, relief="flat", font=(UI, 9),
                            height=9, wrap="word", highlightthickness=1, highlightbackground=self.LINE)
        self.desc.insert("1.0", self.post.description)
        self.desc.pack(fill="both", expand=True, padx=int(18 * k), pady=(int(4 * k), 0))
        self.note = tk.Label(self, bg=self.BG, fg=FAINT, font=(UI, 9), anchor="w", justify="left",
                             wraplength=int(720 * k))
        self.note.pack(fill="x", padx=int(18 * k), pady=(int(8 * k), 0))
        bar = tk.Frame(self, bg=self.BG)
        bar.pack(fill="x", padx=int(18 * k), pady=int(14 * k))
        self.go = tk.Button(bar, text="  Upload  ", command=self.upload, bg=YELLOW_HEX, fg=YELLOW_INK, relief="flat",
                            activebackground="#ffec80", font=(UI_SEMI, 11), state="disabled")
        self.go.pack(side="right")
        tk.Button(bar, text="Cancel", command=self.destroy, bg=self.FIELD, fg=WHITE, relief="flat",
                  activebackground=self.LINE, activeforeground=WHITE, font=f).pack(side="right", padx=int(10 * k))
        self.bind("<Escape>", lambda e: self.destroy())
        self.connect()

    # -- account
    def connect(self):
        if not youtube.ready():
            self.account.configure(text="⚠ Not set up yet: put client_secret.json in the youtube folder "
                                        "(README → Publish on YouTube), then open this again.", fg="#ff9f9f")
            self.note.configure(text=f"Folder: {youtube.YT_DIR}")
            youtube.YT_DIR.mkdir(parents=True, exist_ok=True)
            return
        self.account.configure(text="Signing in to YouTube… (a browser tab opens the first time)" if not youtube.signed_in()
                               else "Connecting to YouTube…")
        q = self.app.calls

        def work():
            try:
                yt = youtube.service(interactive=True)
                name, lists = youtube.channel(yt), youtube.playlists(yt)
                q.put(lambda: self.connected(name, lists))
            except Exception as e:
                q.put(lambda: self.account.configure(text=f"⚠ Sign-in failed: {e}", fg="#ff9f9f"))
        threading.Thread(target=work, daemon=True).start()

    def connected(self, name, lists):
        if not self.winfo_exists():
            return
        self.lists = lists
        self.account.configure(text=f"Posting on: {name}", fg=WHITE)
        self.pl.configure(values=["(none)"] + [t for _, t in lists])
        want = self.app.cfg.data.get("youtube_playlists", {}).get(self.preset)
        self.pl.set(next((t for i, t in lists if i == want), "(none)"))
        self.note.configure(text="Uploads from your own Google project stay private until you switch them in "
                                 "YouTube Studio (or schedule them there), unless the project has been audited by Google.")
        self.go.configure(state="normal")

    def pick_thumb(self):
        f = filedialog.askopenfilename(parent=self, title="Thumbnail", filetypes=[("Pictures", "*.png *.jpg *.jpeg")],
                                       initialdir=str(Path(self.app.cfg.card_folder)))
        if f:
            self.post.thumbnail = f
            self.thumb_lbl.configure(text=Path(f).name)

    def upload(self):
        from datetime import datetime, timezone
        p = self.post
        p.title = youtube.clean_title(self.e_title.get())
        p.description = youtube.clean_description(self.desc.get("1.0", "end").strip())
        p.tags = youtube.fit_tags([t.strip() for t in self.e_tags.get().split(",") if t.strip()])
        p.privacy = self.vis.get()
        when = self.when.get().strip()
        if when:
            try:
                local = datetime.strptime(when, "%Y-%m-%d %H:%M").astimezone()
                p.publish_at = local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except ValueError:
                self.note.configure(text="⚠ Time: write it like 2026-12-12 18:00", fg="#ff9f9f")
                return
        title = self.pl.get()
        p.playlist = next((i for i, t in self.lists if t == title), "")
        if p.playlist:
            self.app.cfg.data.setdefault("youtube_playlists", {})[self.preset] = p.playlist
            self.app.cfg.save()
        if not messagebox.askyesno("Publish on YouTube", f"Upload “{p.title}” to YouTube as {p.privacy}"
                                   + (f", going public {when}" if when else "") + "?", parent=self):
            return
        self.destroy()
        self.app.start_upload(p, "" if title == "(none)" else title)


def main(folder: str | None = None):
    """Honkai Creator's window, in Video Maker mode."""
    from creator.shell import run
    run("video", folder=folder)
