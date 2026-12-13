"""Anime face finding for uploaded character pictures: the face cropped to fill a tile, the way the templates' own
portraits are cut (Memorial).

The detector is nagadomi's lbpcascade_animeface (MIT, tools/animeface/lbpcascade_animeface.xml). OpenCV 5 no longer
reads cascades, so this evaluates it with numpy, as OpenCV's LBP cascade does: the picture scaled down step by step,
a 24 × 24 window, per weak classifier a 3 × 3 grid of blocks whose sums against the centre make an 8-bit code looked
up in the classifier's subset; a window is a face when it passes every stage. Nearby hits are grouped (minNeighbors).
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
CASCADE = HERE / "tools" / "animeface" / "lbpcascade_animeface.xml"
_model = None


def available() -> bool:
    return CASCADE.exists()


def _load():
    global _model
    if _model is None:
        root = ET.parse(CASCADE).getroot().find("cascade")
        ww, wh = int(root.findtext("width")), int(root.findtext("height"))
        feats = [tuple(int(v) for v in f.findtext("rect").split()) for f in root.find("features")]
        stages = []
        for st in root.find("stages"):
            weak = []
            for w in st.find("weakClassifiers"):
                n = [int(v) for v in w.findtext("internalNodes").split()]
                leaves = [float(v) for v in w.findtext("leafValues").split()]
                subset = np.array([v & 0xFFFFFFFF for v in n[3:11]], np.uint64)
                weak.append((n[2], subset, leaves[0], leaves[1]))
            stages.append((float(st.findtext("stageThreshold")), weak))
        _model = (ww, wh, feats, stages)
    return _model


def _codes(ii, xs, ys, rect):
    """LBP code of feature rect at window origins (xs, ys), from the integral image ii (OpenCV's bit order)."""
    fx, fy, fw, fh = rect

    def block(bx, by):
        x0, y0 = xs + fx + bx * fw, ys + fy + by * fh
        return ii[y0 + fh, x0 + fw] - ii[y0, x0 + fw] - ii[y0 + fh, x0] + ii[y0, x0]
    c = block(1, 1)
    code = np.zeros(xs.shape, np.int64)
    for (bx, by), bit in (((0, 0), 128), ((1, 0), 64), ((2, 0), 32), ((2, 1), 16), ((2, 2), 8), ((1, 2), 4),
                          ((0, 2), 2), ((0, 1), 1)):
        code |= np.where(block(bx, by) >= c, bit, 0)
    return code


def find_faces(im: Image.Image, scale_factor: float = 1.1, min_neighbors: int = 5, min_size: int = 24) -> list:
    """[(x, y, w, h)] of the anime faces in the picture, biggest first. A see-through picture is looked at on
    white, then (nothing found: white hair on white loses the face's outline) on black."""
    if not available():
        return []
    rgba = im.convert("RGBA")
    see_through = rgba.getchannel("A").getextrema()[0] < 250
    for colour in ((255, 255, 255), (0, 0, 0)) if see_through else ((255, 255, 255),):
        faces = _find(rgba, colour, scale_factor, min_neighbors, min_size)
        if faces:
            return faces
    return []


def _find(rgba, colour, scale_factor, min_neighbors, min_size, size=640) -> list:
    ww, wh, feats, stages = _load()
    bg = Image.new("RGBA", rgba.size, colour + (255,))
    bg.alpha_composite(rgba)
    gray = ImageOps.equalize(bg.convert("L"))
    k = min(1.0, size / max(gray.size))                    # faces in character art are big: a smaller copy is enough
    if k < 1:
        gray = gray.resize((round(gray.width * k), round(gray.height * k)), Image.BILINEAR)
    W, H = gray.size
    hits = []
    s = max(1.0, min_size / ww)
    while W / s >= ww and H / s >= wh:
        sw, sh = int(W / s), int(H / s)
        g = np.asarray(gray.resize((sw, sh), Image.BILINEAR), np.int64)
        ii = np.zeros((sh + 1, sw + 1), np.int64)
        ii[1:, 1:] = g.cumsum(0).cumsum(1)
        step = 1 if s > 2 else 2
        ys, xs = np.mgrid[0:sh - wh + 1:step, 0:sw - ww + 1:step]
        xs, ys = xs.ravel(), ys.ravel()
        for thr, weak in stages:
            if not len(xs):
                break
            total = np.zeros(xs.shape, np.float64)
            for fi, subset, l0, l1 in weak:
                c = _codes(ii, xs, ys, feats[fi])
                bitset = (subset[c >> 5] >> (c & 31).astype(np.uint64)) & np.uint64(1)
                total += np.where(bitset.astype(bool), l0, l1)
            keep = total >= thr
            xs, ys = xs[keep], ys[keep]
        hits += [(x * s / k, y * s / k, ww * s / k, wh * s / k) for x, y in zip(xs, ys)]
        s *= scale_factor
    return _group(hits, min_neighbors)


def _group(rects, min_neighbors, eps=0.2):
    """OpenCV's groupRectangles: rectangles of similar size and place clustered; clusters of enough hits averaged."""
    clusters = []
    for r in rects:
        for cl in clusters:
            a = cl[0]
            d = eps * (min(a[2], r[2]) + min(a[3], r[3])) * 0.5
            if (abs(a[0] - r[0]) <= d and abs(a[1] - r[1]) <= d and abs(a[0] + a[2] - r[0] - r[2]) <= d
                    and abs(a[1] + a[3] - r[1] - r[3]) <= d):
                cl.append(r)
                break
        else:
            clusters.append([r])
    out = [tuple(np.mean(cl, axis=0)) for cl in clusters if len(cl) >= min_neighbors]
    out.sort(key=lambda r: -r[2] * r[3])
    merged = []                                            # boxes nested around one face: one, averaged
    for r in out:
        cx, cy = r[0] + r[2] / 2, r[1] + r[3] / 2
        for m in merged:
            a = m[0]
            if a[0] <= cx <= a[0] + a[2] and a[1] <= cy <= a[1] + a[3]:
                m.append(r)
                break
        else:
            merged.append([r])
    return [tuple(int(round(v)) for v in np.mean(m, axis=0)) for m in merged]


def frame(face, im_size, aspect: float, size: float = 1.45, up: float = 0.58) -> list:
    """[x0, y0, x1, y1] of the tile around a face box (x, y, w, h): `size` × the face's height, the face centred
    across and its centre `up` of the way down; never bigger than the picture, and kept inside it."""
    W, H = im_size
    fx, fy, fw, fh = face
    h = fh * size
    w = h * aspect
    k = min(1.0, W / w, H / h)
    w, h = w * k, h * k
    cx, cy = fx + fw / 2, fy + fh / 2
    x0 = min(max(cx - w / 2, 0), W - w)
    y0 = min(max(cy - h * up, 0), H - h)
    return [x0, y0, x0 + w, y0 + h]


def cut(im: Image.Image, box) -> Image.Image:
    """The picture cut to box (picture pixels; a part outside it stays see-through)."""
    x0, y0, x1, y1 = box
    im = im.convert("RGBA")
    canvas = Image.new("RGBA", (max(1, int(round(x1 - x0))), max(1, int(round(y1 - y0)))), (0, 0, 0, 0))
    part = im.crop((int(max(0, x0)), int(max(0, y0)), int(min(im.width, x1)), int(min(im.height, y1))))
    canvas.paste(part, (int(round(max(0, -x0))), int(round(max(0, -y0)))))
    return canvas


def face_frame(im: Image.Image, aspect: float, size: float = 1.45, up: float = 0.58) -> list | None:
    """The tile's box around the picture's biggest face (see frame), None if no face is found."""
    if not available():
        return None
    faces = find_faces(im)
    return frame(faces[0], im.size, aspect, size, up) if faces else None


def crop_image(im: Image.Image, aspect: float, size: float = 1.45, up: float = 0.58) -> Image.Image | None:
    """The picture cut around its biggest face for a tile of that aspect (w / h); None if no face."""
    box = face_frame(im, aspect, size, up)
    return cut(im, box) if box else None
