"""GIMP text layers drawn with Pillow: GIMP's markup (Pango spans: font, size, letter_spacing, foreground, rise) laid
out like Pango (lines, justification, line height = font ascent + descent), then placed with a per-layer calibration
against the letters GIMP drew in the kit (kit glyph/<n>.png), so small Pango / FreeType differences don't move it.
"""
from __future__ import annotations

import html.parser
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
             Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
             Path.home() / ".fonts", Path("/usr/share/fonts"), Path.home() / "Library" / "Fonts"]


@lru_cache(maxsize=1)
def _font_index() -> dict:
    """{"family style" (lower case): font file} of the installed fonts."""
    idx = {}
    for d in FONT_DIRS:
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            try:
                fam, style = ImageFont.truetype(str(f), 12).getname()
            except Exception:
                continue
            idx.setdefault(f"{fam} {style}".lower(), str(f))
            idx.setdefault(fam.lower(), str(f))
    return idx


def font_file(name: str) -> str | None:
    """The file of a font named as GIMP names it ("Impact Regular", "DejaVu Sans Book")."""
    idx = _font_index()
    n = (name or "").lower().strip()
    for key in (n, re.sub(r"\s+(regular|book|normal)$", "", n), n.replace(" regular", "")):
        if key in idx:
            return idx[key]
    return None


@lru_cache(maxsize=256)
def _font(path: str, px: float):
    return ImageFont.truetype(path, max(1, round(px)))


class _Spans(html.parser.HTMLParser):
    """Markup -> [(text, attrs)] with the attributes of every enclosing span merged."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.runs = [{}], []

    def handle_starttag(self, tag, attrs):
        a = dict(self.stack[-1])
        if tag == "span":
            a.update({k: v for k, v in attrs if v is not None})
        self.stack.append(a)

    def handle_endtag(self, tag):
        if len(self.stack) > 1:
            self.stack.pop()

    def handle_data(self, data):
        if data:
            self.runs.append((data, dict(self.stack[-1])))


def parse(markup: str | None, text: str) -> list:
    if not markup:
        return [(text, {})]
    p = _Spans()
    p.feed(markup)
    return p.runs or [(text, {})]


def _srgb(c: float) -> float:
    c = min(max(c, 0.0), 1.0)
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) >= 6 else (255, 255, 255)


class Style:
    """What a text layer needs to be drawn: kit text record + the template's resolution and font aliases."""

    def __init__(self, t: dict, dpi: float, aliases: dict):
        self.t, self.dpi, self.aliases = t, dpi, aliases
        size, unit = t.get("size") or 12, (t.get("unit") or "pixels").lower()
        self.px = size if unit.startswith("pix") else size * dpi / 72 if unit.startswith("po") else size
        rgba = t.get("color") or [1, 1, 1, 1]       # GEGL gives colours in linear light
        self.color = tuple(round(_srgb(c) * 255) for c in rgba[:3])
        self.font = t.get("font")

    def pt(self, pango_units) -> float:     # Pango units (1/1024 pt) -> pixels
        return float(pango_units) / 1024 * self.dpi / 72

    def run_font(self, a):
        name = self.aliases.get(a.get("font"), a.get("font")) if a.get("font") else self.font
        path = font_file(name) or font_file(self.font) or font_file("DejaVu Sans")
        px = self.pt(a["size"]) if a.get("size") else self.px
        return _font(path, px), px


def layout(style: Style, runs: list):
    """Lines of positioned glyph runs: ([(x, baseline_y, text, font, colour, letter_spacing_px)], width, height)."""
    lines, cur = [], []
    for text, a in runs:
        parts = text.split("\n")
        for i, part in enumerate(parts):
            if i:
                lines.append(cur)
                cur = []
            if part:
                cur.append((part, a))
    lines.append(cur)
    out, y = [], 0.0
    widths = []
    ls_line = float(style.t.get("line_spacing") or 0)
    default_font, _ = style.run_font({})
    for line in lines:
        x, asc, desc, items = 0.0, 0, 0, []
        for part, a in line:
            f, px = style.run_font(a)
            ls = style.pt(a["letter_spacing"]) if a.get("letter_spacing") else float(style.t.get("letter_spacing") or 0)
            rise = style.pt(a["rise"]) if a.get("rise") else 0.0
            col = _hex(a["foreground"]) if a.get("foreground") else style.color
            items.append((x, rise, part, f, col, ls))
            x += sum(f.getlength(ch) for ch in part) + ls * len(part) if ls else f.getlength(part)
            fa, fd = f.getmetrics()
            asc, desc = max(asc, fa), max(desc, fd)
        if not line:
            asc, desc = default_font.getmetrics()
        out.append({"items": items, "width": x, "ascent": asc, "descent": desc, "top": y})
        widths.append(x)
        y += asc + desc + ls_line
    return out, max(widths or [0]), y - ls_line


def draw(style: Style, runs: list, box_width: float | None = None, justify: str | None = None):
    """RGBA array (0..1, perceptual) of the text, its layout origin at (pad, pad); returns (array, pad, layout w, h)."""
    lines, w, h = layout(style, runs)
    just = justify or style.t.get("justify") or "left"
    bw = box_width if box_width else w
    # a raised (Pango "rise") or lowered run goes out of the line: the margin holds it, else its letters are cut
    pad = 40 + int(np.ceil(max((abs(it[1]) for ln in lines for it in ln["items"]), default=0)))
    W, H = int(np.ceil(max(bw, w))) + 2 * pad, int(np.ceil(h)) + 2 * pad
    alpha = np.zeros((H, W), np.float32)
    color = np.zeros((H, W, 3), np.float32)
    for ln in lines:
        off = (bw - ln["width"]) / 2 if just == "center" else (bw - ln["width"]) if just == "right" else 0
        base = pad + ln["top"] + ln["ascent"]
        for x, rise, part, f, col, ls in ln["items"]:
            m = Image.new("L", (W, H), 0)
            d = ImageDraw.Draw(m)
            if ls:
                cx = pad + off + x
                for ch in part:
                    d.text((cx, base - rise), ch, font=f, fill=255, anchor="ls")
                    cx += f.getlength(ch) + ls
            else:
                d.text((pad + off + x, base - rise), part, font=f, fill=255, anchor="ls")
            a = np.asarray(m, np.float32) / 255
            sel = a > 0
            color[sel] = np.array(col, np.float32) / 255
            alpha = np.maximum(alpha, a)
    return np.dstack([color, alpha]), pad, w, h


def ink_box(alpha, thr=0.5 / 255):
    ys, xs = np.where(alpha > thr)
    if not len(xs):
        return None
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


# ------------------------------------------------------------------------------------- GEGL drop shadow
def drop_shadow(rgba, props, opacity=1.0):
    """gegl:dropshadow on an RGBA array (0..1): the shape grown (grow-radius, circle/square/diamond), blurred
    (radius = Gaussian std-dev), offset by x/y, in colour at opacity, under the layer. Returns (array, dx, dy):
    the array grows so nothing is cut; dx/dy = where its (0, 0) is relative to the input's."""
    from scipy import ndimage
    x, y = float(props.get("x", 0)), float(props.get("y", 0))
    r = float(props.get("radius", 0))
    g = int(round(float(props.get("grow-radius", 0))))
    col = props.get("color") or [0, 0, 0, 1]
    if isinstance(col, str):         # a name or #hex (mode.json): to GEGL's linear values
        from PIL import ImageColor
        c = ImageColor.getrgb(col)
        lin = [(v / 255 / 12.92) if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in c[:3]]
        col = lin + [c[3] / 255 if len(c) > 3 else 1.0]
    op = float(props.get("opacity", 0.5)) * opacity
    pad = int(abs(x) + abs(y) + 3 * r + abs(g) + 4)
    H, W = rgba.shape[:2]
    big = np.zeros((H + 2 * pad, W + 2 * pad, 4), np.float32)
    big[pad:pad + H, pad:pad + W] = rgba
    a = big[..., 3]
    if g > 0:
        shape = props.get("grow-shape", "circle")
        yy, xx = np.mgrid[-g:g + 1, -g:g + 1]
        fp = (xx * xx + yy * yy <= g * g + g) if shape == "circle" else \
             (np.abs(xx) + np.abs(yy) <= g) if shape == "diamond" else np.ones_like(xx, bool)
        a = ndimage.grey_dilation(a, footprint=fp)
    elif g < 0:
        yy, xx = np.mgrid[g:-g + 1, g:-g + 1]
        a = ndimage.grey_erosion(a, footprint=(xx * xx + yy * yy <= g * g - g))
    if r > 0:
        a = ndimage.gaussian_filter(a, r)
    a = ndimage.shift(a, (y, x), order=1) if (x or y) else a
    sa = np.clip(a * op * (col[3] if len(col) > 3 else 1), 0, 1)
    # the layer over its shadow (straight alpha)
    la = big[..., 3]
    oa = la + sa * (1 - la)
    sc = np.array([_srgb(c) for c in col[:3]], np.float32)
    rgb = (big[..., :3] * la[..., None] + sc * (sa * (1 - la))[..., None]) / np.maximum(oa, 1e-6)[..., None]
    return np.dstack([rgb, oa]), -pad, -pad
