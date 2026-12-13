"""Automatic placement of a character / boss picture in a block of a template (HSR Starward, HSR Anomaly).

The template's black "region" layers are the blocks a picture is cut to. A picture can go in any block:
- its face (found by facecrop, or drawn by the user when none is found: a boss, a mech, a dark splash) is scaled to
  the size the template's own pictures show a face at, and put at the block's face point;
- which way it faces decides the mirror: in a side block the face sits on the outer side and the picture opens
  towards the middle of the card, as the template's own pictures do; the middle block takes it as it is;
- the face is kept inside the block (the picture is made smaller or moved until it is), and art cut off at the
  bottom of the picture reaches the bottom of the block.

What is known of each picture is kept in games/<GAME>/framing.json: {picture: {"face": [x0, y0, x1, y1] | null,
"opens": "L" | "M" | "R", "by": "face" | "user" | "none", "placed": {"<template>/<field>/<side>": {"scale", "pos",
"flip"}}}: "placed" = set by hand in the Card page (Adjust), used as it is instead of the automatic placement. "opens": the side the picture opens to (where its body,
arms and hair go from the face): "R" suits the left block. The user's choices there are never overwritten.

The face point and size per block come from mode.json ("auto" of the column, see RULES); a "zoom" scales the result.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None                                  # the user's own renders (15360 px…), not a web upload

HERE = Path(__file__).resolve().parent
KITS = HERE / "kits"

# Where the face goes, per block side, from the template's own pictures (measured on them: face height / block
# height, face centre as a fraction of the block's height and of its width at that height, from its outer edge).
RULES = {
    "L": {"face_h": 0.28, "y": 0.40, "x": 0.42},
    "R": {"face_h": 0.28, "y": 0.40, "x": 0.42},
    "M": {"face_h": 0.45, "y": 0.46, "x": 0.50},
}
WANT = {"L": "R", "R": "L"}        # a side block wants a picture opening towards the middle
MARGIN = 0.06                      # the face keeps this much of its height away from the block's edges
# the side an old picture of a template was made for ("Acheron_L"): a left-block picture opens to the right
SUFFIX = re.compile(r"_([LMR])(?: #\d+)?$")
OPENS_MIN = 0.10                   # face this far (of the art's width) from its centre of mass: it opens sideways


# ---------------------------------------------------------------------------------------------- framing.json
def framing_path(game_dir: Path) -> Path:
    return Path(game_dir) / "framing.json"


def load(game_dir: Path) -> dict:
    try:
        return json.loads(framing_path(game_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(game_dir: Path, data: dict):
    p = framing_path(game_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def opens(im: Image.Image, face) -> str:
    """The side the picture opens to from its face: where most of its opaque pixels are."""
    a = np.asarray(im.convert("RGBA").getchannel("A"), np.float32)
    if a.min() > 250:                                           # no transparency: the picture's middle
        cx = im.width / 2
    else:
        cols = a.sum(0)
        cx = float((cols * np.arange(len(cols))).sum() / max(cols.sum(), 1))
    fx = (face[0] + face[2]) / 2
    d = (cx - fx) / im.width
    return "R" if d > OPENS_MIN else "L" if d < -OPENS_MIN else "M"


def analyse(im: Image.Image) -> dict:
    """{"face", "opens", "by"} of a picture: its biggest anime face, or "by": "none" when none is found."""
    from . import facecrop
    faces = facecrop.find_faces(im) if facecrop.available() else []
    if not faces:
        return {"face": None, "opens": None, "by": "none"}
    x, y, w, h = faces[0]
    face = [x, y, x + w, y + h]
    return {"face": face, "opens": opens(im, face), "by": "face"}


WORK = 2048                                                    # the working copy's longest side
_work: dict = {}                                               # (path, mtime) -> (copy, factor), a few kept


def working(game_dir: Path, rel: str) -> tuple[Image.Image, float] | None:
    """A copy of the picture at most WORK px (cached on disk in games/<GAME>/.thumbs and in memory) and its size
    factor (copy / picture). Huge renders (15360 px) take seconds to read: placement and the face work on this,
    only the render reads the picture itself."""
    import hashlib
    import os
    path = Path(game_dir) / "pictures" / rel
    try:
        st = path.stat()
        with Image.open(path) as im:
            W = im.width
    except OSError:
        return None
    key = (str(path), st.st_mtime_ns)
    if key in _work:
        return _work[key]
    h = hashlib.md5(f"work|{rel}|{st.st_mtime_ns}|{st.st_size}|{WORK}".encode()).hexdigest()[:16]
    cache = Path(game_dir) / ".thumbs" / f"{h}.png"
    small = None
    if cache.exists():
        try:
            small = Image.open(cache)
            small.load()
            small = small.convert("RGBA")
        except (OSError, ValueError):
            small = None
    if small is None:
        try:
            small = Image.open(path).convert("RGBA")
        except OSError:
            return None
        if max(small.size) > WORK:
            small.thumbnail((WORK, WORK), Image.LANCZOS)
            try:                                               # written whole or not at all
                cache.parent.mkdir(exist_ok=True)
                tmp = cache.with_name(f"{cache.stem}.{os.getpid()}.tmp.png")
                small.save(tmp)
                os.replace(tmp, cache)
            except OSError:
                pass
    if len(_work) > 8:
        _work.pop(next(iter(_work)))
    _work[key] = got = (small, small.width / W)
    return got


def place_pic(game_dir: Path, rel: str, info: dict, m: np.ndarray, side: str, rule: dict | None = None,
              zoom: float = 1.0) -> dict | None:
    """place() worked out on the working copy; scale for the picture itself (pos is in template pixels)."""
    got = working(game_dir, rel)
    if got is None:
        return None
    small, f = got
    if info.get("face"):
        info = {**info, "face": [v * f for v in info["face"]]}
    pl = place(small, info, m, side, rule, zoom)
    pl["scale"] = pl["scale"] * f
    return pl


def entry(game_dir: Path, rel: str, detect: bool = True) -> dict | None:
    """What is known of the picture (framing.json), found now and kept when it isn't known yet."""
    data = load(game_dir)
    e = data.get(rel)
    if e is not None or not detect:
        return e
    path = Path(game_dir) / "pictures" / rel
    got = working(game_dir, rel)
    if got is None:
        return None
    im, f = got
    e = analyse(im)
    if e.get("face"):                                          # in the picture's own pixels
        e["face"] = [round(v / f) for v in e["face"]]
    if not e.get("opens"):                                     # an old picture of a template: its name tells
        m = SUFFIX.search(path.stem)
        if m:
            e["opens"] = {"L": "R", "R": "L"}.get(m.group(1), "M")
    data = load(game_dir)                                      # (may have changed while the face was looked for)
    data.setdefault(rel, e)
    save(game_dir, data)
    return data[rel]


def source(game_dir: Path, rel: str) -> str:
    """The picture placement works from: of the same art (the same name but for its side, "SAM_L" / "SAM_M"), the
    whole one (_full/, exported uncut by extract.py --full) holding the most, else the picture itself."""
    game_dir = Path(game_dir)
    pic = game_dir / "pictures" / rel
    base = SUFFIX.sub("", pic.stem)
    best, most = rel, -1
    for d in (pic.parent / "_full", pic.parent):
        for f in d.glob("*.png") if d.is_dir() else ():
            if SUFFIX.sub("", f.stem) != base:
                continue
            try:
                with Image.open(f) as im:
                    n = im.width * im.height
            except OSError:
                continue
            if n > most:
                best, most = f.relative_to(game_dir / "pictures").as_posix(), n
    return best


def set_entry(game_dir: Path, rel: str, face, opens_to: str):
    """The user's face area and side for a picture."""
    data = load(game_dir)
    data[rel] = {"face": [round(v) for v in face] if face else None, "opens": opens_to, "by": "user"}
    save(game_dir, data)


def placed(game_dir: Path, rel: str, key: str) -> dict | None:
    """The placement the user set for this picture in that block ("<template>/<field>/<side>"), or None."""
    pl = ((load(game_dir).get(rel) or {}).get("placed") or {}).get(key)
    return dict(pl) if isinstance(pl, dict) and pl.get("scale") else None


def placed_elsewhere(game_dir: Path, rel: str, key: str) -> tuple[str, dict] | None:
    """A placement set by hand for the picture in another block of the same row ("<template>/<field>/<other
    side>"): (that key, placement), the mirror side (L for R, R for L) first."""
    got = (load(game_dir).get(rel) or {}).get("placed") or {}
    stem, field, side = key.rsplit("/", 2)
    other = {"L": "R", "R": "L"}.get(side)
    keys = [k for k in got if k.rsplit("/", 1)[0] == f"{stem}/{field}" and k != key and got[k].get("scale")]
    keys.sort(key=lambda k: k.rsplit("/", 1)[1] != other)
    return (keys[0], dict(got[keys[0]])) if keys else None


def transfer(pl: dict, m_from: np.ndarray, side_from: str, m_to: np.ndarray, side_to: str, pic_w: float) -> dict:
    """A placement made in one block, for another block: the same framing of the block (its box, scaled by the
    blocks' heights), mirrored between the left and right blocks (flipped, turned the other way)."""
    def box(m):
        ys, xs = np.nonzero(m)
        return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    f0, t0 = box(m_from), box(m_to)
    r = (t0[3] - t0[1]) / max(1, f0[3] - f0[1])
    w = pic_w * pl["scale"]
    x, y = pl["pos"]
    mirror = {side_from, side_to} == {"L", "R"}
    if mirror:                                                 # the picture's right edge from the block's right edge
        nx = t0[0] + (f0[2] - (x + w)) * r
    else:
        nx = t0[0] + (x - f0[0]) * r
    ny = t0[1] + (y - f0[1]) * r
    rot = float(pl.get("rotate") or 0)
    return {"scale": pl["scale"] * r, "pos": [round(nx), round(ny)],
            "flip": (not pl.get("flip")) if mirror else bool(pl.get("flip")), "rotate": -rot if mirror else rot}


def set_placed(game_dir: Path, rel: str, key: str, pl: dict | None):
    """Keep (or with None forget) the user's placement of the picture in that block."""
    data = load(game_dir)
    e = data.setdefault(rel, {"face": None, "opens": None, "by": "none"})
    got = e.setdefault("placed", {})
    if pl:
        got[key] = {"scale": round(float(pl["scale"]), 5), "pos": [int(pl["pos"][0]), int(pl["pos"][1])],
                    "flip": bool(pl.get("flip")), "rotate": round(float(pl.get("rotate") or 0), 2)}
    else:
        got.pop(key, None)
    if not got:
        e.pop("placed")
    save(game_dir, data)


def forget(game_dir: Path, rel: str):
    data = load(game_dir)
    if data.pop(rel, None) is not None:
        save(game_dir, data)


# ---------------------------------------------------------------------------------------------- blocks
@lru_cache(maxsize=16)
def _kit_alpha(stem: str, layer: str, mtime: float):
    kit = json.loads((KITS / stem / "kit.json").read_text(encoding="utf-8"))
    W, H = int(kit["width"]), int(kit["height"])
    rec = next((l for l in kit["layers"] if l.get("name") == layer and l.get("px")), None)
    if rec is None:
        return None
    x, y, w, h = rec["px"]
    a = np.zeros((H, W), np.float32)
    px = np.asarray(Image.open(KITS / stem / "px" / f"{rec['id']}.png").convert("RGBA").getchannel("A"),
                    np.float32) / 255
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    a[y0:y1, x0:x1] = px[y0 - y:y1 - y, x0 - x:x1 - x]
    return a


def block(stem: str, layer: str, seed) -> np.ndarray | None:
    """The block of the region layer around seed, as a bool canvas array (as the renders cut it); None when the
    template has no kit yet."""
    from scipy import ndimage
    kj = KITS / stem / "kit.json"
    if not kj.exists():
        return None
    a = _kit_alpha(stem, layer, kj.stat().st_mtime)
    if a is None:
        return None
    sx, sy = int(seed[0]), int(seed[1])
    lab, _ = ndimage.label(np.abs(a - a[sy, sx]) <= 0.5)
    return lab == lab[sy, sx]


def block_from_box(size, box) -> np.ndarray:
    W, H = size
    m = np.zeros((H, W), bool)
    m[max(box[1], 0):box[3], max(box[0], 0):box[2]] = True
    return m


# ---------------------------------------------------------------------------------------------- placement
def _row_span(m: np.ndarray, y: int):
    y = int(np.clip(y, 0, m.shape[0] - 1))
    xs = np.flatnonzero(m[y])
    if not len(xs):
        ys, xs = np.nonzero(m)
        return int(xs.min()), int(xs.max()) + 1
    return int(xs[0]), int(xs[-1]) + 1


def _inside(m: np.ndarray, box) -> float:
    """Share of the box (canvas pixels) that is in the block; 0 when it leaves the canvas."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    H, W = m.shape
    if x0 < 0 or y0 < 0 or x1 > W or y1 > H or x1 <= x0 or y1 <= y0:
        cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        if cx1 <= cx0 or cy1 <= cy0:
            return 0.0
        return float(m[cy0:cy1, cx0:cx1].sum()) / max((x1 - x0) * (y1 - y0), 1)
    return float(m[y0:y1, x0:x1].mean())


def _cut_at_bottom(im: Image.Image) -> bool:
    """True when the art goes on below the picture's bottom edge (a bust, not a whole figure)."""
    a = np.asarray(im.convert("RGBA").getchannel("A"))
    return (a[-3:] > 128).mean() > 0.08


def place(im: Image.Image, info: dict, m: np.ndarray, side: str, rule: dict | None = None,
          zoom: float = 1.0) -> dict:
    """{"scale", "pos": [x, y], "flip"} putting the picture in the block m (bool canvas array) of that side.
    rule "cover" (bosses: art with a background, not a cut-out): then made to fill the whole block too."""
    r = {**RULES.get(side, RULES["M"]), **(rule or {})}
    pl = _place(im, info, m, side, r, zoom)
    if r.get("cover") and not cut_out(im):                     # (a cut-out boss is placed like a character)
        pl = cover(im, info, m, pl)
    return pl


def cut_out(im: Image.Image) -> bool:
    """True for art cut out on transparency (a figure), False for a picture with its background (a scene, even
    when rotated or cut to a shape): its opaque pixels are well under its convex outline."""
    a = np.asarray(im.convert("RGBA").getchannel("A").resize((128, 128), Image.BILINEAR)) > 127
    if not a.any():
        return True
    inside = np.zeros_like(a)                                  # within the opaque span of its row and of its column:
    for y in np.flatnonzero(a.any(1)):                         # a shape's outline (a rotated or cut scene fills it)
        xs = np.flatnonzero(a[y])
        inside[y, xs[0]:xs[-1] + 1] = True
    cols = np.zeros_like(a)
    for x in np.flatnonzero(a.any(0)):
        ys = np.flatnonzero(a[:, x])
        cols[ys[0]:ys[-1] + 1, x] = True
    inside &= cols
    return a.sum() / max(int(inside.sum()), 1) < 0.985        # (a scene: 1.0; a figure has gaps in it)


def _face_centre(im, info, flip):
    f = info.get("face")
    if not f:
        return im.width / 2, im.height / 2
    cx = (f[0] + f[2]) / 2
    return (im.width - cx if flip else cx), (f[1] + f[3]) / 2


def cover(im: Image.Image, info: dict, m: np.ndarray, pl: dict, q: float = 0.25, most: float = 3.0,
          grow: float = 1.8) -> dict:
    """The placement made to fill the block with the picture's opaque pixels: slid as little as needed, then made
    bigger around its face (so the face stays where it was put) until no more than a sliver of the block is bare."""
    k, (x, y), flip = pl["scale"], pl["pos"], pl["flip"]
    a = im.convert("RGBA").getchannel("A")
    if flip:
        a = a.transpose(Image.FLIP_LEFT_RIGHT)
    H, W = m.shape
    mb = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((max(1, round(W * q)), max(1, round(H * q))),
                                                                       Image.BILINEAR)) > 127
    ys, xs = np.nonzero(m)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    fcx, fcy = _face_centre(im, info, flip)
    ax, ay = x + fcx * k, y + fcy * k                           # where the face is: kept there when growing
    k0 = k

    def bare(k, x, y):
        w, h = max(1, round(im.width * k * q)), max(1, round(im.height * k * q))
        sa = np.asarray(a.resize((w, h), Image.BILINEAR)) > 127
        got = np.zeros_like(mb)
        X, Y = round(x * q), round(y * q)
        x0, y0, x1, y1 = max(X, 0), max(Y, 0), min(X + w, mb.shape[1]), min(Y + h, mb.shape[0])
        if x0 < x1 and y0 < y1:
            got[y0:y1, x0:x1] = sa[y0 - Y:y1 - Y, x0 - X:x1 - X]
        return float((mb & ~got).sum()) / max(int(mb.sum()), 1)

    best = None
    for slide in (False, True):                                # first only bigger (the face stays put), then slid too
        k = k0
        while k <= k0 * (grow if not slide else most):
            w, h = im.width * k, im.height * k
            x, y = ax - fcx * k, ay - fcy * k
            if slide and w >= bx1 - bx0:                       # the box covered, if the picture is big enough
                x = min(max(x, bx1 - w), bx0)
            if slide and h >= by1 - by0:
                y = min(max(y, by1 - h), by0)
            b = bare(k, x, y)
            if best is None or b < best[0] - 1e-4:
                best = (b, k, x, y)
            if b <= 0.004:
                break
            k *= 1.05
        if best[0] <= 0.004:
            break
    _, k, x, y = best
    return {"scale": k, "pos": [round(x), round(y)], "flip": flip}


def _place(im: Image.Image, info: dict, m: np.ndarray, side: str, r: dict, zoom: float = 1.0) -> dict:
    ys, xs = np.nonzero(m)
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    bh = by1 - by0
    W = im.width
    face = info.get("face")
    want = WANT.get(side)
    flip = bool(want and info.get("opens") in ("L", "R") and info["opens"] != want)
    if not face:                                                # nothing known: the picture covers the block
        k = max((bx1 - bx0) / im.width, bh / im.height) * zoom
        return {"scale": k, "pos": [round(bx0 + (bx1 - bx0 - im.width * k) / 2),
                                    round(by0 + (bh - im.height * k) / 2)], "flip": flip}
    fx0, fy0, fx1, fy1 = face
    if flip:
        fx0, fx1 = W - fx1, W - fx0
    fw, fh = fx1 - fx0, fy1 - fy0
    k = r["face_h"] * bh / fh * zoom
    if r.get("at") == "centre":                                  # a triangle: the face in its wide part, at its
        cy, cx = (float(v.mean()) for v in np.nonzero(m))           # centre of mass, a little higher ("lift")
        cy -= r.get("lift", 0.0) * bh
    else:
        cy = by0 + r["y"] * bh
        lo, hi = _row_span(m, cy)
        if side == "L":
            cx = lo + r["x"] * (hi - lo)
        elif side == "R":
            cx = hi - r["x"] * (hi - lo)
        else:
            cx = lo + r["x"] * (hi - lo)

    def face_box(k, cx, cy):
        hw, hh = fw * k / 2 * (1 + MARGIN), fh * k / 2 * (1 + MARGIN)
        return cx - hw, cy - hh, cx + hw, cy + hh

    # the face inside the block: moved towards the block's middle at that height, else made smaller
    for _ in range(40):
        if _inside(m, face_box(k, cx, cy)) >= 0.999:
            break
        lo, hi = _row_span(m, cy)
        mid = (lo + hi) / 2
        hw = fw * k / 2 * (1 + MARGIN)
        if hi - lo > 2 * hw and (cx - hw < lo or cx + hw > hi):
            cx = min(max(cx, lo + hw), hi - hw)
            continue
        top = by0 + fh * k / 2 * (1 + MARGIN)
        if cy < top:
            cy = top
            continue
        cx += (mid - cx) * 0.25
        k *= 0.95
    x = cx - ((fx0 + fx1) / 2) * k
    y = cy - ((fy0 + fy1) / 2) * k
    # a bust: its cut edge reaches the block's bottom, never floating in it (made bigger around the face, or
    # moved down when that would make it far too big)
    fcy = (fy0 + fy1) / 2
    if _cut_at_bottom(im) and y + im.height * k < by1:
        k2 = (by1 - cy) / max(im.height - fcy, 1)
        if k2 <= k * 1.5:
            k = k2
        else:
            cy = by1 - (im.height - fcy) * k
        x = cx - ((fx0 + fx1) / 2) * k
        y = cy - fcy * k
    return {"scale": k, "pos": [round(x), round(y)], "flip": flip}
