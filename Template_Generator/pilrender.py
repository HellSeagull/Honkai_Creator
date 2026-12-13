"""Render a card with Pillow/numpy from a template kit (kit.py), without GIMP.

The actions of template_engine.build_plan (show, move, hue, text, fit_text, overlay, place, recolor, boost_pattern,
insert_picture) are applied to a copy of the kit's layer tree, then the layers are composited the way GIMP 3 does:
"normal" in linear light as "union", the other modes "clip to backdrop" (most blending perceptually), opacity and
mask (masks are linear, applied after the layer's filters), groups composited on their own then into their parent.

    scene = Scene(stem); scene.apply(actions); scene.render().save(png)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from .kit import LUT_N, kit_dir
from . import piltext

sys.path.insert(0, str(Path(__file__).resolve().parent))
import template_engine as _eng   # noqa: E402  (its pure helpers: wrap_options, _markup_with)

# --------------------------------------------------------------------------------------- colour helpers


def to_linear(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


_LIN8 = to_linear(np.arange(256, dtype=np.float32) / 255)


def to_linear_fast(c):
    """to_linear for values that came from 8 bits (most layer pixels): a table lookup."""
    q = np.round(c * 255).astype(np.int32)
    return np.where(np.abs(q / 255 - c) < 1e-4, _LIN8[np.clip(q, 0, 255)], to_linear(c)).astype(np.float32)


def to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def hue_shift(rgb, deg):
    """GIMP's Hue-Saturation, Hue only, master range (HSL hue turned by deg), on perceptual RGB 0..1."""
    if not deg:
        return rgb
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    l = (mx + mn) / 2
    d = mx - mn
    s = d / np.maximum(np.where(l > 0.5, 2 - mx - mn, mx + mn), 1e-12)
    dd = np.where(d == 0, 1, d)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4))
    h = (np.where(d == 0, 0, h) / 6 + deg / 360.0) % 1.0
    q = np.where(l < 0.5, l * (1 + s), l + s - l * s)
    p = 2 * l - q

    def ch(t):
        t = t % 1.0
        return np.where(t < 1 / 6, p + (q - p) * 6 * t,
                        np.where(t < 1 / 2, q, np.where(t < 2 / 3, p + (q - p) * (2 / 3 - t) * 6, p)))
    out = np.stack([ch(h + 1 / 3), ch(h), ch(h - 1 / 3)], -1)
    return np.where((d == 0)[..., None], rgb, out).astype(np.float32)


def apply_lut(rgba, lut, n):
    """rgba (perceptual 0..1) through a kit colour table (kit.lut_input layout: x = g*n + r, y = b), trilinear."""
    t = np.clip(rgba[..., :3], 0, 1) * (n - 1)
    i0 = np.minimum(t.astype(np.int32), n - 2)
    f = t - i0
    out = 0
    for dr in (0, 1):
        wr = f[..., 0] if dr else 1 - f[..., 0]
        for dg in (0, 1):
            wg = f[..., 1] if dg else 1 - f[..., 1]
            for db in (0, 1):
                wb = f[..., 2] if db else 1 - f[..., 2]
                v = lut[i0[..., 2] + db, (i0[..., 1] + dg) * n + i0[..., 0] + dr]
                out = out + v * (wr * wg * wb)[..., None]
    return np.concatenate([out[..., :3], out[..., 3:4] * rgba[..., 3:4]], -1).astype(np.float32)


# Blend functions: B = backdrop, L = layer (RGB 0..1, in the mode's blend space)
def _overlay(B, L):
    return np.where(B < 0.5, 2 * B * L, 1 - 2 * (1 - B) * (1 - L))


def _luma(c):
    return c[..., 0:1] * 0.2126 + c[..., 1:2] * 0.7152 + c[..., 2:3] * 0.0722


BLEND = {
    "normal": lambda B, L: L,
    "multiply": lambda B, L: B * L,
    "screen": lambda B, L: 1 - (1 - B) * (1 - L),
    "overlay": _overlay,
    "hardlight": lambda B, L: _overlay(L, B),
    "softlight": lambda B, L: (1 - B) * B * L + B * (1 - (1 - B) * (1 - L)),
    "grain-merge": lambda B, L: B + L - 0.5,
    "grain-extract": lambda B, L: B - L + 0.5,
    "darken-only": np.minimum,
    "lighten-only": np.maximum,
    "luma-darken-only": lambda B, L: np.where(_luma(L) < _luma(B), L, B),
    "luma-lighten-only": lambda B, L: np.where(_luma(L) > _luma(B), L, B),
    "addition": lambda B, L: B + L,
    "subtract": lambda B, L: B - L,
    "difference": lambda B, L: np.abs(B - L),
    "exclusion": lambda B, L: 0.5 - 2 * (B - 0.5) * (L - 0.5),
    "linear-light": lambda B, L: B + 2 * L - 1,
    "linear-burn": lambda B, L: B + L - 1,
    "dodge": lambda B, L: np.where(L >= 1, 1.0, B / np.maximum(1 - L, 1e-6)),
    "burn": lambda B, L: np.where(L <= 0, 0.0, 1 - (1 - B) / np.maximum(L, 1e-6)),
}
# GIMP 3's "auto" blend space: these modes blend perceptually, the others in linear RGB
PERCEPTUAL_BLEND = {"overlay", "hardlight", "softlight", "grain-merge", "grain-extract", "dodge", "burn",
                    "linear-light", "linear-burn", "exclusion", "vivid-light", "pin-light", "hard-mix"}


def _png(path, mode="RGBA"):
    return np.asarray(Image.open(path).convert(mode), dtype=np.float32) / 255.0


# ------------------------------------------------------------------------------------------------ layers
class Layer:
    def __init__(self, rec, kit):
        self.rec, self.kit = rec, kit
        self.name = rec["name"]
        self.visible = rec["visible"]
        self.mode = rec["mode"]
        self.opacity = rec["opacity"] / 100.0
        self.box = list(rec["box"])
        self.group = bool(rec.get("group"))
        self.children = [Layer(c, kit) for c in rec.get("children", [])]
        self.text = rec.get("text")
        self.filters = rec.get("filters", [])
        self._px = self._mask = self._glyph = None
        self._cal = None
        self.mask_off = (self.box[0], self.box[1])
        self.has_mask = bool(rec.get("mask"))
        # edits
        self.hue = 0.0
        self.fills = []           # [(rgb 0..1, rect, None | fn(rgba) -> bool selection)] painted before the filters
        self.flip = None          # mirrored around x = flip
        self.shift = (0, 0)       # moved by
        self.made = None          # (pixels, box): set when the layer's pixels are re-made (text, picture)
        self.glyph_made = None    # (alpha, (x, y)): the letters of a re-drawn text

    def clone(self):
        c = Layer.__new__(Layer)
        c.__dict__.update(self.__dict__)
        c.fills = list(self.fills)
        c.children = [ch.clone() for ch in self.children]
        return c

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    # pixels from the kit ------------------------------------------------------------------------------
    def px(self):
        if self._px is None and self.rec.get("px"):
            self._px = _png(self.kit / "px" / f"{self.rec['id']}.png")
        return self._px

    def raw(self):
        return _png(self.kit / "raw" / f"{self.rec['id']}.png") if self.rec.get("raw") else None

    def lut(self):
        return _png(self.kit / "lut" / f"{self.rec['id']}.png")

    def mask(self):
        if self._mask is None and self.has_mask:
            # GIMP keeps channels (masks) linear; copied into the kit's grey PNG they came out perceptual
            self._mask = to_linear(_png(self.kit / "mask" / f"{self.rec['id']}.png", "L"))
        return self._mask

    def set_mask(self, arr, off):
        self._mask, self.mask_off, self.has_mask = arr, tuple(off), arr is not None

    def glyph(self):
        """(alpha, (x, y)) of the text's letters (no filters): re-drawn, else the kit's."""
        if self.glyph_made is not None:
            return self.glyph_made
        if self._glyph is None and self.rec.get("glyph"):
            g = self.rec["glyph"]
            self._glyph = (_png(self.kit / "glyph" / f"{self.rec['id']}.png")[..., 3], (g[0], g[1]))
        if self._glyph is None:
            return None
        a, (x, y) = self._glyph
        return a, (x + self.shift[0], y + self.shift[1])

    def pixels(self, lut_n=LUT_N):
        """The layer's pixels now (perceptual RGBA 0..1) and their box [x, y, w, h]: the kit's, or re-made."""
        if self.made is not None:
            arr, box = self.made
        elif self.flip is not None and self.rec.get("px_mirror") and not (self.hue or self.fills):
            # mirrored with sideways shadows: the kit's picture with them thrown the other way, flipped below
            arr, box = _png(self.kit / "mirror" / f"{self.rec['id']}.png"), list(self.rec["px_mirror"])
        else:
            base, box = self.px(), self.rec.get("px")
            if base is None:
                return None, None
            box = list(box)
            if self.hue or self.fills:
                raw = self.raw()
                use = raw if raw is not None else base
                if raw is not None:
                    box = list(self.rec["raw"])
                rgb = use[..., :3]
                if self.hue and not self.fills and raw is not None:
                    # the same colour always gives the same result: work on each distinct colour once
                    q = np.round(rgb * 255).astype(np.uint32)
                    key = (q[..., 0] << 16) | (q[..., 1] << 8) | q[..., 2]
                    uniq, inv = np.unique(key.ravel(), return_inverse=True)
                    cols = np.stack([(uniq >> 16) & 255, (uniq >> 8) & 255, uniq & 255], -1).astype(np.float32) / 255
                    cols = np.concatenate([hue_shift(cols[None], self.hue)[0], np.ones((len(cols), 1), np.float32)], -1)
                    cols = apply_lut(cols, self.lut(), lut_n)
                    out = cols[inv].reshape(rgb.shape[:2] + (4,))
                    arr = np.concatenate([out[..., :3], out[..., 3:4] * use[..., 3:4]], -1)
                    box = [box[0] + self.shift[0], box[1] + self.shift[1], box[2], box[3]]
                    if self.flip is not None:
                        arr = arr[:, ::-1]
                        box = [round(2 * self.flip - (box[0] + box[2])), box[1], box[2], box[3]]
                    return arr, box
                if self.hue:
                    rgb = hue_shift(rgb, self.hue)
                for colour, rect, sel_fn in self.fills:
                    rgb = rgb.copy()
                    x, y, w, h = rect
                    ys, ye = max(y - box[1], 0), min(y + h - box[1], rgb.shape[0])
                    xs, xe = max(x - box[0], 0), min(x + w - box[0], rgb.shape[1])
                    if ys < ye and xs < xe:
                        sel = np.ones((ye - ys, xe - xs), bool) if sel_fn is None else sel_fn(use[ys:ye, xs:xe])
                        rgb[ys:ye, xs:xe][sel] = np.asarray(colour, np.float32)
                base = np.concatenate([rgb, use[..., 3:4]], -1)
                if raw is not None:      # as GIMP: these edits first, then the layer's own (colour) filters
                    base = apply_lut(base, self.lut(), lut_n)
            arr = base
        box = [box[0] + self.shift[0], box[1] + self.shift[1], box[2], box[3]]
        if self.flip is not None:
            arr = arr[:, ::-1]
            # mirrored around x = flip; a half pixel goes up, as in GIMP (Python's round() would go to even)
            box = [int(np.floor(2 * self.flip - (box[0] + box[2]) + 0.5)), box[1], box[2], box[3]]
        return arr, box


class Scene:
    def __init__(self, stem: str):
        self.stem = stem
        self.dir = kit_dir(stem)
        meta = json.loads((self.dir / "kit.json").read_text(encoding="utf-8"))
        self.meta = meta
        self.W, self.H = meta["width"], meta["height"]
        self.dpi = (meta.get("resolution") or [72, 72])[0] or 72
        self.aliases = meta.get("fonts", {})
        self.lut_n = LUT_N
        self.layers = [Layer(r, self.dir) for r in meta["layers"]]
        self.warnings = []
        self._index()

    def _index(self):
        self.by_name, self.parent = {}, {}

        def walk(items, p):
            for l in items:
                self.by_name.setdefault(l.name, l)
                self.parent[id(l)] = p
                walk(l.children, l)
        walk(self.layers, None)

    def get(self, name):
        names = getattr(self, "names", None)
        return (names if names is not None else self.by_name).get(name)

    def siblings(self, l):
        p = self.parent.get(id(l))
        return p.children if p is not None else self.layers

    def insert_above(self, new, ref):
        sib = self.siblings(ref)
        sib.insert(sib.index(ref), new)
        self._index()

    def insert_bottom(self, new):
        self.layers.append(new)
        self._index()

    def new_layer(self, name, arr, box):
        l = Layer({"name": name, "visible": True, "mode": "normal", "opacity": 100.0, "box": list(box),
                   "id": -1}, self.dir)
        l.made = (arr, list(box))
        return l

    # ---------------------------------------------------------------------------------------- actions
    def apply(self, actions):
        # as template_engine._gimp_render: every layer is looked up by name once, before anything changes (a
        # copy or a renamed layer is never what a later action finds)
        self.names = dict(self.by_name)
        for a in actions:
            if a[0] == "insert_picture":
                continue
            fn = getattr(self, "_a_" + a[0].replace("-", "_"), None)
            if fn is None:
                self.warnings.append(f"Pillow render: '{a[0]}' is not supported yet")
                continue
            l = self.get(a[1])
            if l is None:
                continue
            fn(l, *a[2:])
        for a in actions:            # last, as in GIMP: the hole they fill is known once everything is set
            if a[0] == "insert_picture":
                (self._insert_in_box if a[3].get("box") else self._insert_picture)(a[2], a[3])

    def _a_show(self, l, on):
        l.visible = bool(on)

    def _a_move(self, l, x, y):
        dx, dy = x - l.box[0], y - l.box[1]
        l.box = [x, y, l.box[2], l.box[3]]
        l.shift = (l.shift[0] + dx, l.shift[1] + dy)
        l.mask_off = (l.mask_off[0] + dx, l.mask_off[1] + dy)

    def _a_hue(self, l, deg, opts=None):
        l.hue = float(deg)

    def _a_text(self, l, value):
        markup = (l.text or {}).get("markup") or ""
        nodes = [m for m in re.finditer(r">([^<]+)<", markup) if m.group(1).strip()]
        if markup and len(nodes) == 1:
            import html
            m = nodes[0]
            self._set_text(l, markup[:m.start(1)] + html.escape(value, quote=False) + markup[m.end(1):], value)
        else:                         # GIMP's set_text: the layer's own font, size and colour
            self._set_text(l, "", value)

    def _a_fit_text(self, l, text, opts):
        """Biggest size of opts["sizes"] whose text fits opts["area"] (1-2 lines, 3 at the smallest), its letters
        centred in the area (or against its left edge): template_engine._fit_text without GIMP."""
        ax, ay, aw, ah = opts["area"]
        sizes = [opts["size"]] if opts.get("size") else list(opts["sizes"])
        left = opts.get("align") == "left"
        markup = (l.text or {}).get("markup") or ""
        st = self._style(l)
        chosen = fallback = None
        for i, s in enumerate(sizes):
            last = i == len(sizes) - 1
            for lines in _eng.wrap_options(text, 3 if last else 2):
                mk = _eng._markup_with(markup, "\n".join(lines), round(s * opts["unit"]))
                arr, pad, _, _ = piltext.draw(st, piltext.parse(mk, ""), None, "left" if left else "center")
                ink = piltext.ink_box(arr[..., 3])
                if not ink:
                    continue
                w, h = ink[2] - ink[0], ink[3] - ink[1]
                over = max(w - aw, 0) + max(h - ah, 0)
                if fallback is None or over < fallback[0]:
                    fallback = (over, arr, ink)
                if over == 0:
                    chosen = (arr, ink)
                    break
            if chosen:
                break
        if not (chosen or fallback):
            return
        arr, ink = chosen or fallback[1:]
        x1, y1, x2, y2 = ink
        ox = round(ax - x1) if left else round(ax + aw / 2 - (x1 + x2) / 2)
        oy = round(ay + ah / 2 - (y1 + y2) / 2)
        self._finish_text(l, arr, (ox, oy))

    def _a_overlay(self, l, overlay_name, opts):
        o = self.get(overlay_name)
        if o is None:
            return
        if opts.get("copy"):
            c = o.clone()
            c.visible = True
            self.insert_above(c, o)
            o = c
        if opts.get("remask"):
            self._remask(l, o)
        if opts.get("hue"):
            o.hue = float(opts["hue"])

    def _a_remask(self, l, overlay_name):
        o = self.get(overlay_name)
        if o is not None:
            self._remask(l, o)

    def _a_place(self, l, region_name, opts):
        region = self.get(region_name)
        if region is None:
            return
        if opts.get("mirror") is not None:
            l.flip = float(opts["mirror"])
        if opts.get("rename"):
            l.name = opts["rename"]
            self._index()
        dx, dy = opts.get("move", (0, 0))
        if dx or dy:
            self._a_move(l, l.box[0] + dx, l.box[1] + dy)
        ra = self._alpha(region)
        self._box_mask(l, self._contiguous(ra, opts["seed"]) * ra)

    def _a_recolor(self, l, colour, opts):
        rgb = tuple(c / 255 for c in piltext._hex(colour))
        sel_fn = None
        if opts.get("mode") == "palette":
            pal = [np.array(piltext._hex(c), np.float32) / 255 for c in opts.get("palette", [])]

            def sel_fn(rgba, pal=pal):
                hit = np.zeros(rgba.shape[:2], bool)
                for c in pal:
                    hit |= np.abs(rgba[..., :3] - c).max(-1) <= 0.12
                return hit & (rgba[..., 3] > 0)
        l.fills.append((rgb, list(opts["rect"]), sel_fn))

    def _a_boost_pattern(self, l, opacity, opts):
        base = opts["base"] / 100
        extra = 1 - (1 - opacity / 100) / (1 - base)
        if extra <= 0:
            return
        c = l.clone()
        c.opacity = extra
        sel = np.zeros((self.H, self.W), np.float32)
        for x, y, w, h in opts["rects"]:
            sel[max(y, 0):y + h, max(x, 0):x + w] = 1
        self.insert_above(c, l)
        self._box_mask(c, sel)

    # ------------------------------------------------------------------------------------- text helpers
    def _style(self, l):
        return piltext.Style(l.text or {}, self.dpi, self.aliases)

    def _set_text(self, l, markup, plain):
        """Re-draw a text layer with new markup, placed as GIMP would (its box's top-left kept), corrected by the
        offset between this Pillow drawing and GIMP's letters of the template's own text."""
        st = self._style(l)
        runs = piltext.parse(markup, plain) if markup else [(plain, {})]
        cal = self._calibrate(l)
        arr, pad, w, h = piltext.draw(st, runs, l.box[2] if cal["fixed"] else None)
        ox, oy = cal["origin"]
        self._finish_text(l, arr, (round(ox - pad), round(oy - pad)))

    def _calibrate(self, l):
        """Where Pillow's layout origin goes so the template's own text lands on GIMP's letters."""
        if l._cal:
            return l._cal
        st = self._style(l)
        t = l.text or {}
        runs = piltext.parse(t.get("markup"), t.get("text") or "")
        arr, pad, w, h = piltext.draw(st, runs, None)
        fixed = abs(l.box[2] - w) > max(6, 0.04 * w)
        if fixed:
            arr, pad, w, h = piltext.draw(st, runs, l.box[2])
        ink = piltext.ink_box(arr[..., 3])
        g = l.glyph()
        if ink and g is not None and piltext.ink_box(g[0]):
            ga, (gx, gy) = g
            gi = piltext.ink_box(ga)
            just = t.get("justify", "left")
            px0, py0, px1, py1 = ink
            gx0, gy0, gx1, gy1 = gx + gi[0], gy + gi[1], gx + gi[2], gy + gi[3]
            if just == "center":
                ox = (gx0 + gx1) / 2 - ((px0 + px1) / 2 - pad)
            elif just == "right":
                ox = gx1 - (px1 - pad)
            else:
                ox = gx0 - (px0 - pad)
            oy = (gy0 + gy1) / 2 - ((py0 + py1) / 2 - pad)
            scale = (gx1 - gx0) / max(px1 - px0, 1)
        else:
            ox, oy, scale = l.box[0], l.box[1], 1.0
        l._cal = {"origin": (ox, oy), "fixed": fixed, "scale": scale}
        return l._cal

    def _finish_text(self, l, arr, at):
        """The re-drawn letters at `at` (canvas), then the text layer's own filters (drop shadows)."""
        x, y = at
        l.glyph_made = (arr[..., 3].copy(), (x, y))
        out, ox, oy = arr, 0, 0
        for f in l.filters:
            if not f.get("on", True):
                continue
            if f["op"] == "gegl:dropshadow":
                out, dx, dy = piltext.drop_shadow(out, f.get("props") or {}, f.get("opacity", 1.0))
                ox, oy = ox + dx, oy + dy
            else:
                self.warnings.append(f"Pillow render: filter {f['op']} of text '{l.name}' left out")
        l.made = (out, [x + ox, y + oy, out.shape[1], out.shape[0]])
        l.shift = (0, 0)

    # ------------------------------------------------------------------------------------ selections
    def _alpha(self, l, glyph=False):
        """A layer's alpha on the whole canvas (its pixels before its mask; glyph=True: a text's letters)."""
        a = np.zeros((self.H, self.W), np.float32)
        if glyph and l.text is not None and l.glyph() is not None:
            arr, (x, y) = l.glyph()
        else:
            p, box = l.pixels(self.lut_n)
            if p is None:
                return a
            arr, (x, y) = p[..., 3], (box[0], box[1])
        x, y = int(x), int(y)
        h, w = arr.shape
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, self.W), min(y + h, self.H)
        if x0 < x1 and y0 < y1:
            a[y0:y1, x0:x1] = arr[y0 - y:y1 - y, x0 - x:x1 - x]
        return a

    def _contiguous(self, alpha, seed, threshold=0.5, grow=0):
        """GIMP's select_contiguous_color by ALPHA (sample transparent, threshold 0.5): the block of pixels whose
        alpha is like the seed's, around it, as a 0..1 canvas selection."""
        from scipy import ndimage
        sx, sy = int(seed[0]), int(seed[1])
        near = np.abs(alpha - alpha[sy, sx]) <= threshold
        lab, _ = ndimage.label(near)
        sel = (lab == lab[sy, sx]).astype(np.float32)
        if grow:
            yy, xx = np.mgrid[-grow:grow + 1, -grow:grow + 1]
            sel = ndimage.grey_dilation(sel, footprint=(xx * xx + yy * yy <= grow * grow + grow)).astype(np.float32)
        return sel

    def _box_mask(self, l, sel):
        """A canvas selection as the layer's mask over its own box (GIMP's create_mask(SELECTION))."""
        x, y, w, h = [int(v) for v in l.box]
        m = np.zeros((h, w), np.float32)
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, self.W), min(y + h, self.H)
        if x0 < x1 and y0 < y1:
            m[y0 - y:y1 - y, x0 - x:x1 - x] = sel[y0:y1, x0:x1]
        l.set_mask(m, (x, y))

    def _remask(self, text, overlay):
        """The colour layer shows through the letters; the text keeps only what is outside them (its shadow)."""
        sel = self._alpha(text, glyph=True)
        self._box_mask(overlay, sel)
        self._box_mask(text, 1 - sel)

    # ------------------------------------------------------------------------------------ pictures
    def _insert_picture(self, path, opts):
        """A picture under every layer, filling the see-through area around opts["seed"]."""
        import os
        if not os.path.isfile(path):
            return
        vis = self._stack(self.layers)[..., 3]
        sx, sy = opts.get("seed") or (self.W // 2, self.H // 2)
        sel = self._contiguous(vis, (sx, sy), grow=3)
        ys, xs = np.where(sel > 0)
        if not len(xs):
            return
        b = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
        im = Image.open(path).convert("RGBA")
        if opts.get("flip"):
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        bw, bh = b[2] - b[0], b[3] - b[1]
        k = float(opts["scale"]) if opts.get("scale") else \
            max(bw / im.width, bh / im.height) * float(opts.get("zoom", 1.0))   # (scale: placed by hand, Adjust)
        nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
        im = im.resize((nw, nh), Image.LANCZOS)
        ax, ay = opts.get("align", (0.5, 0.5))
        x, y = round(b[0] + (bw - nw) * ax), round(b[1] + (bh - nh) * ay)
        if opts.get("pos"):
            x, y = int(opts["pos"][0]), int(opts["pos"][1])
        if opts.get("rotate"):                                # degrees, counter-clockwise, around its middle
            im = im.rotate(float(opts["rotate"]), Image.BICUBIC, expand=True)
            x, y = x + (nw - im.width) // 2, y + (nh - im.height) // 2
            nw, nh = im.size
        l = self.new_layer("__insert", np.asarray(im, np.float32) / 255, (x, y, nw, nh))
        self.insert_bottom(l)
        self._box_mask(l, sel)

    def _insert_in_box(self, path, opts):
        """A picture fitted in the box of the layer opts["box"], above it, with opts["shadow"]."""
        import os
        ref = self.get(opts["box"])
        if ref is None or not os.path.isfile(path):
            return
        bx, by, bw, bh = ref.box
        im = Image.open(path).convert("RGBA")
        k = min(bw / im.width, bh / im.height) * float(opts.get("zoom", 1.0))
        nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
        im = im.resize((nw, nh), Image.LANCZOS)
        ax, ay = opts.get("align", (0.5, 0.5))
        fx, fy = opts.get("anchor") or (None, None)   # this point of the picture on the box's align point
        fx, fy = ax if fx is None else fx, ay if fy is None else fy
        x, y = round(bx + bw * ax - nw * fx), round(by + bh * ay - nh * fy)
        arr = np.asarray(im, np.float32) / 255
        shadows = opts.get("shadow") or []
        for sh in (shadows if isinstance(shadows, list) else [shadows]):     # in order, each under all before it
            sh = dict(sh)
            sh["grow-radius"] = sh.pop("grow_radius", 0)
            arr, dx, dy = piltext.drop_shadow(arr, sh)
            x, y = x + dx, y + dy
        l = self.new_layer("__logo", arr, (x, y, arr.shape[1], arr.shape[0]))
        self.insert_above(l, ref)

    def _a_upload(self, group, path, opts):
        """An uploaded picture put at the top of `group`: covering the block of opts["region"] around opts["seed"]
        and cut to it, or fitted in opts["box"]; times opts["zoom"], aligned, flipped, then its shadows."""
        import os
        if not os.path.isfile(path):
            return
        im = Image.open(path).convert("RGBA")
        if opts.get("flip"):
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        sel = None
        if opts.get("region"):
            region = self.names.get(opts["region"]) or self.get(opts["region"])
            if region is None:
                return
            ra = self._alpha(region)
            sel = self._contiguous(ra, opts["seed"]) * ra
            ys, xs = np.where(sel > 0)
            if not len(xs):
                return
            b = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
            k = max((b[2] - b[0]) / im.width, (b[3] - b[1]) / im.height)
        else:
            x, y, w, h = opts["box"]
            b = (x, y, x + w, y + h)
            k = (max if opts.get("cover") else min)(w / im.width, h / im.height)
            if opts.get("clip"):                              # cut to the box
                sel = np.zeros((self.H, self.W), np.float32)
                sel[max(y, 0):max(y + h, 0), max(x, 0):max(x + w, 0)] = 1
        if opts.get("scale"):                                 # placed already (autoplace: by its face)
            k = float(opts["scale"])
        else:
            k *= float(opts.get("zoom", 1.0))
        bw, bh = b[2] - b[0], b[3] - b[1]
        nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
        im = im.resize((nw, nh), Image.LANCZOS)
        ax, ay = opts.get("align", (0.5, 0.5))
        x, y = round(b[0] + (bw - nw) * ax), round(b[1] + (bh - nh) * ay) + int(opts.get("dy", 0))
        if opts.get("pos"):
            x, y = int(opts["pos"][0]), int(opts["pos"][1])
        if opts.get("rotate"):                                # degrees, counter-clockwise, around its middle
            im = im.rotate(float(opts["rotate"]), Image.BICUBIC, expand=True)
            x, y = x + (nw - im.width) // 2, y + (nh - im.height) // 2
        arr = np.asarray(im, np.float32) / 255
        shadows = opts.get("shadow") or []
        for sh in (shadows if isinstance(shadows, list) else [shadows]):
            sh = dict(sh)
            sh["grow-radius"] = sh.pop("grow_radius", 0)
            arr, dx, dy = piltext.drop_shadow(arr, sh)
            x, y = x + dx, y + dy
        l = self.new_layer("__upload", arr, (x, y, arr.shape[1], arr.shape[0]))
        if group.children:
            self.insert_above(l, group.children[0])
        else:
            self.insert_above(l, group)
        if sel is not None:
            self._box_mask(l, sel)

    # ------------------------------------------------------------------------------------ compositing
    def render(self) -> Image.Image:
        out = self._stack(self.layers)
        a = np.clip(out[..., 3:4], 0, 1)
        rgb = to_srgb(out[..., :3] / np.maximum(a, 1e-6))
        return Image.fromarray((np.concatenate([rgb, a], -1) * 255 + 0.5).astype(np.uint8), "RGBA")

    def _stack(self, layers):
        """Composite layers (top first, as GIMP lists them) onto transparency: premultiplied linear RGB + alpha."""
        canvas = np.zeros((self.H, self.W, 4), np.float32)
        for l in reversed(layers):
            if not l.visible or l.opacity <= 0:
                continue
            if l.group:
                g = self._stack(l.children)
                ga = g[..., 3:4]
                g[..., :3] = g[..., :3] / np.maximum(ga, 1e-6)
                self._composite(canvas, g, (0, 0), l, True)
            else:
                p, box = l.pixels(self.lut_n)
                if p is not None:
                    self._composite(canvas, p, box, l, False)
        return canvas

    def _composite(self, canvas, src, box, l, src_linear):
        """One layer onto the canvas (premultiplied linear RGB + alpha), as GIMP composites it."""
        x, y = int(box[0]), int(box[1])
        h, w = src.shape[:2]
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, self.W), min(y + h, self.H)
        if x0 >= x1 or y0 >= y1:
            return
        s = src[y0 - y:y1 - y, x0 - x:x1 - x]
        a = s[..., 3:4] * l.opacity
        m = l.mask()
        if m is not None:
            mx, my = int(l.mask_off[0]), int(l.mask_off[1])
            mm = np.zeros((y1 - y0, x1 - x0), np.float32)
            ax0, ay0 = max(x0, mx), max(y0, my)
            ax1, ay1 = min(x1, mx + m.shape[1]), min(y1, my + m.shape[0])
            if ax0 < ax1 and ay0 < ay1:
                mm[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = m[ay0 - my:ay1 - my, ax0 - mx:ax1 - mx]
            a = a * mm[..., None]
        rgb = s[..., :3] if src_linear else to_linear_fast(s[..., :3])
        dst = canvas[y0:y1, x0:x1]
        P, Ba = dst[..., :3], dst[..., 3:4]
        mode = l.mode if l.mode in BLEND else "normal"
        cm = l.rec.get("composite_mode", "auto")
        if cm == "auto":                 # GIMP 3: normal composites as "union", the other modes "clip to backdrop"
            cm = "union" if mode == "normal" else "clip-to-backdrop"
        if mode == "normal" and cm == "union":         # plain "over" (premultiplied): the common case, fast
            dst[..., :3] = rgb * a + P * (1 - a)
            dst[..., 3:4] = a + Ba * (1 - a)
            return
        Bc = P / np.maximum(Ba, 1e-6)
        if mode == "normal":
            blended = rgb
        elif mode in PERCEPTUAL_BLEND:
            blended = to_linear(np.clip(BLEND[mode](to_srgb(Bc), to_srgb(rgb)), 0, 1))
        else:
            blended = BLEND[mode](Bc, rgb)
        if cm == "clip-to-backdrop":     # the layer only changes what is already there; the alpha stays
            dst[..., :3] = (Bc * (1 - a) + blended * a) * Ba
            return
        if cm == "clip-to-layer":
            dst[..., :3] = np.where(Ba > 0, blended, rgb) * a
            dst[..., 3:4] = a
            return
        # union: what only the layer covers, what only the backdrop covers, and the blend where both are
        dst[..., :3] = rgb * a * (1 - Ba) + Bc * Ba * (1 - a) + blended * a * Ba
        dst[..., 3:4] = a + Ba * (1 - a)


def save_jpg(im: Image.Image, dst: str, quality=95):
    """A .jpg of the picture (transparent parts on black, as JPEG has no alpha)."""
    flat = Image.new("RGB", im.size, (0, 0, 0))
    flat.paste(im.convert("RGBA"), mask=im.convert("RGBA").getchannel("A"))
    flat.save(dst, quality=quality)
    return dst


def ai_upscale(src: str, dst: str, size, progress=lambda m: None):
    """Real-ESRGAN x4 (anime model), then resized to exactly size (as template_engine.ai_upscale, without GTK)."""
    import os
    import subprocess
    big = os.path.join(_eng.HERE, ".render_x4.png")
    for tile in ("0", "64"):     # small tiles need much less video memory (a blank result = GPU memory full)
        proc = subprocess.run([_eng.REALESRGAN_EXE, "-i", src, "-o", big, "-n", "realesrgan-x4plus-anime",
                               "-s", "4", "-f", "png", "-t", tile], capture_output=True, text=True,
                              cwd=_eng.REALESRGAN_DIR, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                              errors="replace", timeout=900)
        if proc.returncode != 0 or not os.path.exists(big):
            raise RuntimeError((proc.stderr or proc.stdout)[-2000:] or "no output produced")
        im = Image.open(big)
        im.load()
        if im.convert("L").getextrema()[1] > 8:
            break
        os.remove(big)
    else:
        raise RuntimeError("Real-ESRGAN produced a blank image: the graphics card is probably out of memory. "
                           "Close other programs that use it and try again, or choose the GIMP upscaler.")
    try:
        if im.size != tuple(size):
            im = im.resize(tuple(size), Image.LANCZOS)
        if os.path.splitext(dst)[1].lower() in (".jpg", ".jpeg"):
            save_jpg(im, dst)
        else:
            im.save(dst)
    finally:
        os.remove(big)


def _fine_detail(stem, actions, im):
    """Faint fine patterns (Memorial's 10 % stripes, profile recolor.pattern.layer) that the AI upscaler smooths
    away: the render minus a render without them, per channel (float32, H × W × 3), to add back after it. None if
    the template has none."""
    from Template_Generator.profiles import profile_for
    name = ((profile_for(stem).get("recolor") or {}).get("pattern") or {}).get("layer")
    if not name:
        return None
    sc = Scene(stem)
    sc.apply(actions)
    hit = False

    def off(items):
        nonlocal hit
        for l in items:
            if l.name == name:
                l.visible, hit = False, True
            off(l.children)
    off(sc.layers)
    if not hit:
        return None
    plain = sc.render()
    a = np.asarray(im.convert("RGB"), np.float32) - np.asarray(plain.convert("RGB"), np.float32)
    return a if np.abs(a).max() >= 1 else None


def render(stem: str, actions: list, output: str, size=None, upscaler="gimp", progress=lambda m: None) -> dict:
    """template_engine.render with Pillow (no GIMP): {"ok", "output", "warnings"} (or "error"). size=(w, h)
    enlarges it: "gimp" = a high-quality resize (Lanczos), "ai" = Real-ESRGAN."""
    import os
    import time
    try:
        t = time.time()
        progress("Generating…")
        sc = Scene(stem)
        sc.apply(actions)
        im = sc.render()
        os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
        if size and (size[0], size[1]) != im.size:
            if upscaler == "ai" and _eng.ai_available():
                detail = _fine_detail(stem, actions, im)
                base = os.path.join(_eng.HERE, ".render_base.png")
                im.save(base)
                progress("AI upscaling… this can take a minute")
                try:
                    ai_upscale(base, output, size)
                finally:
                    if os.path.exists(base):
                        os.remove(base)
                if detail is not None:                 # put back what the upscaler smoothed away
                    with Image.open(output) as up:
                        up.load()
                    arr = np.asarray(up.convert("RGB"), np.float32)
                    for c in range(3):
                        ch = Image.fromarray(detail[..., c]).resize(up.size, Image.BICUBIC)
                        arr[..., c] += np.asarray(ch, np.float32)
                    out = Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")
                    if up.mode == "RGBA":
                        out.putalpha(up.getchannel("A"))
                    if os.path.splitext(output)[1].lower() in (".jpg", ".jpeg"):
                        save_jpg(out, output)
                    else:
                        out.save(output)
                return {"ok": True, "output": output, "warnings": sc.warnings, "seconds": time.time() - t}
            im = im.resize((size[0], size[1]), Image.LANCZOS)
        if os.path.splitext(output)[1].lower() in (".jpg", ".jpeg"):
            save_jpg(im, output)
        else:
            im.save(output)
        return {"ok": True, "output": output, "warnings": sc.warnings, "seconds": time.time() - t}
    except Exception:
        import traceback
        return {"ok": False, "error": traceback.format_exc()}
