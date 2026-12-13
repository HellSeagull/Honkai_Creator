"""Named looks for pictures put into a card (an upload: the Anomaly King, a logo): GIMP filter presets redone with Pillow.

The presets live in filters.json, next to this file:
  "curves": GIMP Curves, as GIMP's own 256-sample tables per channel (value, red, green, blue, alpha), on non-linear
            values. `python -m Template_Generator.filters import-curve "<preset name>"` copies a preset saved in GIMP
            (Curves dialog → Presets → +) into filters.json.
  "shadow": GIMP Drop Shadow values (x, y, radius, grow_radius, color, opacity), used by the renderers themselves.

A picture with looks is written once to kits/_looks/ (a cache) and that copy goes to the renderer, Pillow or GIMP.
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
        p = presets().get(value)
        return dict(p["values"], _preset=value) if p and p.get("kind") == "shadow" else None
    return value or None


def look(name: str) -> dict:
    """A named look of filters.json "looks": {"curves": [...], "shadows": [...]}."""
    try:
        return json.loads(FILE.read_text(encoding="utf-8")).get("looks", {}).get(name) or {}
    except (OSError, ValueError):
        return {}


def apply(im, looks: list[str]):
    """The picture (PIL) with the colour looks applied, in order."""
    import numpy as np
    from PIL import Image
    a = np.asarray(im.convert("RGBA"), np.float32) / 255
    xs = np.linspace(0, 1, 256)
    for name in looks:
        p = presets().get(name) or {}
        if p.get("kind") != "curves":
            continue
        ch = p.get("channels", {})
        rgb = a[..., :3]
        if "value" in ch:      # GIMP: the value curve on each of R, G, B, then the channel's own curve
            rgb = np.interp(rgb, xs, ch["value"])
        for i, c in enumerate(("red", "green", "blue")):
            if c in ch:
                rgb[..., i] = np.interp(rgb[..., i], xs, ch[c])
        a = np.concatenate([rgb, np.interp(a[..., 3:], xs, ch["alpha"]) if "alpha" in ch else a[..., 3:]], -1)
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype("uint8"), "RGBA")


def with_looks(path: str, looks: list[str]) -> str:
    """The path of a copy of the picture with the colour looks applied (cached), or the picture itself."""
    looks = [n for n in looks or [] if (presets().get(n) or {}).get("kind") == "curves"]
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
