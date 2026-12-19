"""Named looks for pictures put into a card (an upload: the Anomaly King, a logo): GIMP filter presets redone with Pillow.

The presets live in filters.json, next to this file:
  "curves": GIMP Curves, as GIMP's own 256-sample tables per channel (value, red, green, blue, alpha), on non-linear
            values. `python -m Template_Generator.filters import-curve "<preset name>"` copies a preset saved in GIMP
            (Curves dialog → Presets → +) into filters.json.
  "adjust": hue (degrees), saturation, lightness, brightness, contrast (each -100..100), like GIMP's
            Hue-Saturation and Brightness-Contrast.
  "colorize": the picture in one colour ("color"), keeping its lights and darks, mixed in at "strength" (0..1).
  "gradient_map": the picture's brightness mapped on a gradient ("stops": [[0..1, "#rrggbb"], ...]) at "strength".
  "inner_glow": a colour ("color") along the inside of the picture's edge, "size" px wide, at "opacity".
  "shadow": GIMP Drop Shadow values (x, y, radius, grow_radius, color, opacity), used by the renderers themselves.
            Its "style" only tells the Looks editor which values to show: "shadow" (offset, blur), "glow"
            (blur, spread, no offset) or "outline" (width = grow_radius, sharp edge, no offset).

Colour presets (every kind but "shadow") change the picture's own pixels: a picture with them is written once to
kits/_looks/ (a cache) and that copy goes to the renderer, Pillow or GIMP. Shadows are drawn by the renderers.
A "look" (filters.json "looks") = colour presets ("curves", applied in order) + shadows ("shadows", in order).
The Looks mode of Honkai Studio (studio/lookspage.py) edits all of it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = HERE / "filters.json"
CACHE = HERE / "kits" / "_looks"
CHANNELS = ("value", "red", "green", "blue", "alpha")
COLOUR_KINDS = ("curves", "adjust", "colorize", "gradient_map", "inner_glow")   # change the picture's pixels
KINDS = COLOUR_KINDS + ("shadow",)
KIND_NAMES = {"curves": "Curves (from GIMP)", "adjust": "Colour adjust", "colorize": "Colourize",
              "gradient_map": "Gradient map", "inner_glow": "Inner glow", "shadow": "Shadow / glow / outline"}
# a new preset of each kind starts with these values
DEFAULTS = {
    "adjust": {"hue": 0, "saturation": 0, "lightness": 0, "brightness": 0, "contrast": 0},
    "colorize": {"color": "#f6d77a", "strength": 0.6},
    "gradient_map": {"stops": [[0.0, "#1c1838"], [0.5, "#7b4fe0"], [1.0, "#ffe9b0"]], "strength": 1.0},
    "inner_glow": {"color": "#ffffff", "size": 12, "opacity": 0.6},
    "shadow": {"x": 8, "y": 12, "radius": 6, "grow_radius": 0, "color": "black", "opacity": 0.8},
}
# old names of presets (the first ones were named in French) -> their names now: a template, mode.json, saved card
# settings or kit that still says the old name gets the same preset
ALIASES = {"Courbe Honkai": "Honkai curve", "Ombre Score": "Score shadow", "Ombre Hi3": "Hi3 shadow",
           "Ombre Logo": "Logo shadow"}
STYLE_DEFAULTS = {
    "shadow": {"x": 8, "y": 12, "radius": 6, "grow_radius": 0, "color": "black", "opacity": 0.8},
    "glow": {"x": 0, "y": 0, "radius": 10, "grow_radius": 2, "color": "white", "opacity": 0.6},
    "outline": {"x": 0, "y": 0, "radius": 0, "grow_radius": 4, "color": "white", "opacity": 1.0},
}


def shadow_style(v: dict) -> str:
    """What a shadow preset without a "style" looks like: no offset = a glow, or an outline when also not blurred."""
    if float(v.get("x", 0) or 0) or float(v.get("y", 0) or 0):
        return "shadow"
    return "outline" if not float(v.get("radius", 0) or 0) and float(v.get("grow_radius", 0) or 0) else "glow"


def canon(name):
    """A preset's name now (an old name -> its new one); anything else as it is."""
    return ALIASES.get(name, name) if isinstance(name, str) else name


def presets() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8")).get("presets", {})
    except (OSError, ValueError):
        return {}


def names(kind: str | None = None) -> list[str]:
    return [n for n, p in presets().items() if kind is None or p.get("kind") == kind]


def shadow(value) -> dict | list | None:
    """A shadow given as a preset name or as its values; a list of them = several shadows, applied in order."""
    if isinstance(value, list):
        out = [s for s in (shadow(v) for v in value) if s]
        return out or None
    if isinstance(value, str):
        p = presets().get(canon(value))
        return dict(p["values"], _preset=canon(value)) if p and p.get("kind") == "shadow" else None
    return value or None


def look(name: str) -> dict:
    """A named look of filters.json "looks": {"curves": [...], "shadows": [...]}."""
    try:
        return json.loads(FILE.read_text(encoding="utf-8")).get("looks", {}).get(name) or {}
    except (OSError, ValueError):
        return {}


def _rgb(c) -> "np.ndarray":
    import numpy as np
    from PIL import ImageColor
    return np.array(ImageColor.getrgb(c)[:3], np.float32) / 255 if isinstance(c, str) else np.array(c[:3], np.float32)


def _luma(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def _hsv_adjust(rgb, hue, sat):
    """Hue turned by `hue` degrees, saturation scaled by 1 + sat (sat -1..1), as GIMP's Hue-Saturation."""
    import numpy as np
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-6
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    i = m & (mx == r)
    h[i] = ((g - b)[i] / d[i]) % 6
    i = m & (mx == g) & (mx != r)
    h[i] = (b - r)[i] / d[i] + 2
    i = m & (mx == b) & (mx != r) & (mx != g)
    h[i] = (r - g)[i] / d[i] + 4
    h = (h / 6 + hue / 360) % 1
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    s = np.clip(s * (1 + sat), 0, 1)
    v = mx
    k = (h[..., None] * 6 + np.array([5, 3, 1], np.float32)) % 6
    return v[..., None] - v[..., None] * s[..., None] * np.clip(np.minimum(k, 4 - k), 0, 1)


def apply_one(a, p: dict):
    """One colour preset on an RGBA array (0..1, straight alpha); returns the new array."""
    import numpy as np
    kind = p.get("kind")
    v = p.get("values") or {}
    rgb, al = a[..., :3], a[..., 3:]
    if kind == "curves":
        xs = np.linspace(0, 1, 256)
        ch = p.get("channels", {})
        if "value" in ch:      # GIMP: the value curve on each of R, G, B, then the channel's own curve
            rgb = np.interp(rgb, xs, ch["value"])
        for i, c in enumerate(("red", "green", "blue")):
            if c in ch:
                rgb[..., i] = np.interp(rgb[..., i], xs, ch[c])
        al = np.interp(al, xs, ch["alpha"]) if "alpha" in ch else al
    elif kind == "adjust":
        if v.get("hue") or v.get("saturation"):
            rgb = _hsv_adjust(rgb, float(v.get("hue", 0)), float(v.get("saturation", 0)) / 100)
        li = float(v.get("lightness", 0)) / 100
        if li:
            rgb = rgb * (1 + li) if li < 0 else rgb + (1 - rgb) * li
        br = float(v.get("brightness", 0)) / 100
        if br:
            rgb = rgb * (1 + br) if br < 0 else rgb + (1 - rgb) * br
        co = float(v.get("contrast", 0)) / 100
        if co:                 # GIMP's slope: tan((c + 1) * pi / 4) around the middle grey
            rgb = (rgb - 0.5) * np.tan((min(co, 0.99) + 1) * np.pi / 4) + 0.5
    elif kind == "colorize":
        c = _rgb(v.get("color", "#ffffff"))
        t = _luma(rgb)[..., None]
        tint = np.where(t < 0.5, 2 * t * c, 1 - 2 * (1 - t) * (1 - c))   # the colour over the greys: lights and darks kept
        st = float(v.get("strength", 1))
        rgb = rgb * (1 - st) + tint * st
    elif kind == "gradient_map":
        stops = sorted(v.get("stops") or [[0, "#000000"], [1, "#ffffff"]], key=lambda s: float(s[0]))
        xs = [float(s[0]) for s in stops]
        cols = np.array([_rgb(s[1]) for s in stops])
        t = _luma(rgb)
        mapped = np.stack([np.interp(t, xs, cols[:, i]) for i in range(3)], -1)
        st = float(v.get("strength", 1))
        rgb = rgb * (1 - st) + mapped * st
    elif kind == "inner_glow":
        from scipy import ndimage
        size = max(1.0, float(v.get("size", 10)))
        inside = al[..., 0] > 0.5
        d = ndimage.distance_transform_edt(inside)        # px from the nearest see-through pixel
        g = np.clip(1 - d / size, 0, 1) ** 1.5 * float(v.get("opacity", 0.6)) * inside
        g = ndimage.gaussian_filter(g, size / 6)[..., None]
        rgb = rgb * (1 - g) + _rgb(v.get("color", "#ffffff")) * g
    return np.concatenate([np.clip(rgb, 0, 1), np.clip(al, 0, 1)], -1).astype(np.float32)


def apply(im, looks: list, table: dict | None = None):
    """The picture (PIL) with the colour presets applied, in order. looks: preset names, or preset dicts
    (the Looks editor's unsaved ones)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(im.convert("RGBA"), np.float32) / 255
    table = presets() if table is None else table
    for name in looks:
        p = name if isinstance(name, dict) else table.get(canon(name)) or {}
        if p.get("kind") in COLOUR_KINDS:
            a = apply_one(a, p)
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype("uint8"), "RGBA")


def with_looks(path: str, looks: list[str]) -> str:
    """The path of a copy of the picture with the colour looks applied (cached), or the picture itself."""
    looks = [canon(n) for n in looks or [] if (presets().get(canon(n)) or {}).get("kind") in COLOUR_KINDS]
    if not looks or not os.path.isfile(path):
        return path
    st = os.stat(path)
    key = json.dumps([os.path.abspath(path), st.st_mtime, st.st_size, looks, [presets()[n] for n in looks]])
    out = CACHE / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".png")
    if not out.exists():
        from PIL import Image
        CACHE.mkdir(parents=True, exist_ok=True)
        with Image.open(path) as im:
            apply(im, looks).save(out)
    return str(out)


def rotated(path: str, deg: float, anchor=None) -> tuple[str, list | None]:
    """A copy of the picture turned by deg (anticlockwise, grown so nothing is cut; cached), and where the point
    anchor (0..1 of the picture, default its centre) is in the copy."""
    import math
    from PIL import Image
    st = os.stat(path)
    key = json.dumps([os.path.abspath(path), st.st_mtime, st.st_size, "rotate", deg])
    out = CACHE / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".png")
    with Image.open(path) as im:
        W, H = im.size
        if not out.exists():
            CACHE.mkdir(parents=True, exist_ok=True)
            im.convert("RGBA").rotate(deg, Image.BICUBIC, expand=True).save(out)
    a = math.radians(deg)
    w2 = abs(W * math.cos(a)) + abs(H * math.sin(a))
    h2 = abs(W * math.sin(a)) + abs(H * math.cos(a))
    fx, fy = anchor or (0.5, 0.5)
    dx, dy = fx * W - W / 2, fy * H - H / 2            # from the centre, y down; anticlockwise on screen
    nx, ny = dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)
    with Image.open(out) as r:
        w2, h2 = r.size
    return str(out), [(w2 / 2 + nx) / w2, (h2 / 2 + ny) / h2]


# ------------------------------------------------------------------------------------------- editing (Looks mode)
def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"presets": {}, "looks": {}}


def save(data: dict):
    """filters.json written whole (a temporary file first, so a crash never leaves half a file)."""
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FILE)


def used_by(name: str) -> list[str]:
    """Where a preset or a look is named: looks of filters.json and modes/<MODE>/mode.json."""
    out = []
    for ln, lk in load().get("looks", {}).items():
        if isinstance(lk, dict) and name in (lk.get("curves") or []) + (lk.get("shadows") or []):
            out.append(f"look {ln}")
    for f in sorted((HERE / "modes").glob("*/mode.json")):
        if f'"{name}"' in f.read_text(encoding="utf-8"):
            out.append(f"{f.parent.name} (mode.json)")
    return out


def rename(old: str, new: str, what: str):
    """A preset ("presets") or a look ("looks") renamed, in filters.json and in every mode.json that names it."""
    data = load()
    table = data.setdefault(what, {})
    if old not in table or not new or new in table:
        raise ValueError("That name is taken." if new in table else "Nothing to rename.")
    data[what] = {(new if k == old else k): v for k, v in table.items()}
    if what == "presets":
        for lk in data.get("looks", {}).values():
            if isinstance(lk, dict):
                for key in ("curves", "shadows"):
                    lk[key] = [new if n == old else n for n in lk.get(key) or []]
    save(data)

    def swap(o):
        if isinstance(o, dict):
            return {k: swap(v) for k, v in o.items()}
        if isinstance(o, list):
            return [swap(v) for v in o]
        return new if o == old else o
    for f in (HERE / "modes").glob("*/mode.json"):
        text = f.read_text(encoding="utf-8")
        if f'"{old}"' in text:
            f.write_text(json.dumps(swap(json.loads(text)), indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------------------------------- GIMP presets
def gimp_settings() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "GIMP" / "3.0" / "filters" / "GimpCurvesConfig.settings"


def import_curve(name: str, settings: Path | None = None) -> dict:
    """Copy the GIMP Curves preset `name` into filters.json."""
    text = (settings or gimp_settings()).read_text(encoding="utf-8")
    start = text.find(f'(GimpCurvesConfig "{name}"')
    if start < 0:
        raise KeyError(f"No Curves preset named {name!r} in GIMP.")
    end = text.find("(GimpCurvesConfig", start + 1)
    block = text[start:end if end > 0 else None]
    if "(trc linear)" in block:
        raise ValueError("This preset works on linear values: only non-linear (perceptual) curves are supported.")
    chans = {}
    for ch, samples in re.findall(r"\(channel (\w+)\)\s*\(curve.*?\(samples \d+ ([^)]*)\)", block, re.S):
        vals = [round(float(v), 6) for v in samples.split()]
        if any(abs(v - i / (len(vals) - 1)) > 1e-4 for i, v in enumerate(vals)):     # identity curves are left out
            chans[ch] = vals
    data = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    data.setdefault("presets", {})[name] = {"kind": "curves", "from": "GIMP Curves preset", "channels": chans}
    FILE.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return data["presets"][name]


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "import-curve":
        p = import_curve(sys.argv[2])
        print(f"{sys.argv[2]}: curves on {', '.join(p['channels']) or 'nothing'} → {FILE}")
    else:
        print(__doc__)
