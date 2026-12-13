"""HSR character cards (character sheet images): read the Eidolon and the light cone's
Superimposition from the picture, for the YouTube chapters ("22 Acheron" = E2 S2).

Two layouts, told apart by the picture's shape (width / height):
  Enka cards              2.25 - 2.40  (Enka.network, 1594 to 1950 px wide)
  offline Card Maker      2.435        (Card_Maker_HSR "Showcase" style, 1500 x 616 CSS px,
                                        exported 2x / 2560 / 3840 wide): see OFFLINE below.

ENKA: every card has the same layout once scaled by its width, so the
positions below are fractions of the width:
  Eidolons      6 icons in a column under the name; a lit one is a white icon on a dark
                diamond (many white pixels), a locked one a faded grey icon (none).
                E = lit icons from the top.
  light cone    Superimposition = gold Roman numeral (I-V) in a circle left of "Lv. 80/80";
                it moves down when the light cone's name takes 2-3 lines, so it is searched
                in a strip. Rarity = yellow stars down the left of the light cone picture.
                Only a 5-star light cone counts: a 4-star one gives S 0.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

# Eidolon icons: centre x, first centre y, step, half box (fractions of the width)
EX, EY0, ESTEP, ER = .2265, .030, .0325, .011
LIT = .05            # share of white (> 210) pixels in a lit icon's box (lit ~.1-.2, locked 0)
ROMAN = {(1, 1): 1, (2, 2): 2, (3, 3): 3, (3, 2): 4, (2, 1): 5}   # (strokes mid-height, near the bottom)


def _runs(v) -> int:
    v = np.concatenate([[0], np.asarray(v, int), [0]])
    return int((np.diff(v) == 1).sum())


def eidolon(a: np.ndarray, W: int) -> int:
    g = a.mean(2)
    e = 0
    for i in range(6):
        cx, cy, r = EX * W, (EY0 + i * ESTEP) * W, ER * W
        box = g[int(cy - r):int(cy + r), int(cx - r):int(cx + r)]
        if (box > 210).mean() < LIT:
            break
        e += 1
    return e


def _gold(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (R > 130) & (G > 90) & (R - B > 45)


def superimposition(a: np.ndarray, W: int) -> int | None:
    """1-5 from the Roman numeral, None if not found."""
    x0, x1, y0, y1 = int(.344 * W), int(.361 * W), int(.25 * W), int(.46 * W)
    m = _gold(a[y0:y1, x0:x1])
    rows = m.any(1)
    best, i = None, 0
    while i < len(rows):                      # the numeral = the biggest block of gold rows of its height
        if rows[i]:
            j = i
            while j < len(rows) and rows[j]:
                j += 1
            if .007 < (j - i) / W < .02 and (best is None or m[i:j].sum() > best[2]):
                best = (i, j, m[i:j].sum())
            i = j
        else:
            i += 1
    if not best:
        return None
    i, j, _ = best
    g = m[i:j]
    g = g[:, g.any(0)]
    h = j - i
    band = lambda f0, f1: _runs(g[int(f0 * h):max(int(f1 * h), int(f0 * h) + 1)].any(0))
    return ROMAN.get((band(.35, .5), band(.78, .88)))


def stars(a: np.ndarray, W: int) -> int:
    """Yellow stars of the light cone: the widest rows of the star column, one per star
    (the stars touch point to point, so they are counted by their wide middles)."""
    s = a[int(.23 * W):int(.44 * W), int(.243 * W):int(.285 * W)]
    R, G, B = s[..., 0], s[..., 1], s[..., 2]
    m = (R > 200) & (G > .72 * R) & (B < 110) & (R - B > 110)   # yellow, not the orange frame
    size = .0095 * W
    cx, half = int(np.argmax(m.sum(0))), int(.55 * size)
    w = m[:, max(0, cx - half):cx + half + 1].sum(1).astype(float)
    k = max(1, int(.15 * size))
    w = np.convolve(w, np.ones(2 * k + 1) / (2 * k + 1), "same")
    if not w.max():
        return 0
    peaks, last = [], -10 ** 9
    for y in range(1, len(w) - 1):
        if w[y] >= .55 * w.max() and w[y] >= w[y - 1] and w[y] >= w[y + 1] and y - last > .6 * size:
            peaks.append(y)
            last = y
    best, cur = [], []
    for p in peaks:                            # one stack of evenly spaced stars
        if cur and p - cur[-1] > 1.6 * size:
            cur = []
        cur.append(p)
        if len(cur) > len(best):
            best = list(cur)
    return len(best)


# ------------------------------------------------------------------ OFFLINE (Card Maker)
# Positions in the card's own CSS pixels (1500 wide, web/style.css of Card_Maker_HSR), times
# U = picture width / 1500:
#   Eidolons    6 circles (46 px, 12 px apart) centred in the 58 px column after the 300 px art:
#               centre x 329, first centre y 163. Lit = full opacity (white icon, > 200), locked
#               = 40 % opacity (nothing that bright).
#   light cone  Superimposition = Roman numeral in dark Times New Roman on a gold badge (#c9a86a)
#               left of "Lv. 80" (x ~486; y moves with the name's line count). Rarity = row of
#               yellow ★ (#f5c96a, 10 px apart) at the top left of the light cone picture.
OFF_W, OFF_RATIO = 1500, 1500 / 616
OEX, OEY0, OESTEP, OER = 329, 163, 58, 23


def _offline_eidolon(g: np.ndarray, U: float) -> int:
    e = 0
    for i in range(6):
        cx, cy, r = OEX * U, (OEY0 + i * OESTEP) * U, OER * U
        y0, x0 = int(cy - r), int(cx - r)
        box = g[y0:int(cy + r), x0:int(cx + r)]
        yy, xx = np.mgrid[y0:y0 + box.shape[0], x0:x0 + box.shape[1]]
        inner = box[np.hypot(yy - cy, xx - cx) < .8 * r]
        if not inner.size or (inner > 200).mean() < LIT:
            break
        e += 1
    return e


def _offline_superimposition(a: np.ndarray, U: float) -> int | None:
    x0, y0 = int(480 * U), int(420 * U)
    s = a[y0:int(610 * U), x0:int(516 * U)]
    R, G, B = s[..., 0], s[..., 1], s[..., 2]
    gold = (abs(R - 201) < 40) & (abs(G - 168) < 40) & (abs(B - 106) < 45) & (R > G) & (G > B)
    rows = gold.sum(1) >= 6 * U
    best, i = None, 0
    while i < len(rows):                      # the badge = the biggest block of gold rows of its height
        if rows[i]:
            j = i
            while j < len(rows) and rows[j]:
                j += 1
            if 10 * U < j - i < 26 * U and (best is None or gold[i:j].sum() > best[2]):
                best = (i, j, gold[i:j].sum())
            i = j
        else:
            i += 1
    if not best:
        return None
    i, j, _ = best
    cols = np.nonzero(gold[i:j].sum(0) >= .4 * (j - i))[0]
    if not len(cols):
        return None
    g = s[i:j, cols.min():cols.max() + 1].mean(2)
    m = g < .82 * np.median(g)                # the numeral: darker than its badge
    c = max(1, int(round(2.5 * U)))           # inside the rounded corners
    m[:c], m[-c:], m[:, :c], m[:, -c:] = False, False, False, False
    ys, xs = np.nonzero(m)
    if not len(ys):
        return None
    m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h = m.shape[0]
    band = lambda f0, f1: _runs(m[int(f0 * h):max(int(f1 * h), int(f0 * h) + 1)].any(0))
    return ROMAN.get((band(.35, .5), band(.78, .88)))


def _blobs(m: np.ndarray) -> list[tuple[int, int, int, int]]:
    """(x, y, width, height) of each 4-connected block of True pixels."""
    from collections import deque
    seen = np.zeros_like(m, bool)
    H, W = m.shape
    out = []
    for y, x in zip(*np.nonzero(m)):
        if seen[y, x]:
            continue
        q, ys, xs = deque([(y, x)]), [], []
        seen[y, x] = True
        while q:
            cy, cx = q.popleft()
            ys.append(cy)
            xs.append(cx)
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < H and 0 <= nx < W and m[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        out.append((min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
    return out


def _offline_stars(a: np.ndarray, U: float) -> int:
    """The ★ of the light cone: star-sized yellow blobs, the first at the picture's left edge
    (x ~382), the next ones 10 px apart on the same row (the art's own yellows are bigger or off
    that grid)."""
    x0, y0 = 372 * U, 400 * U
    s = a[int(y0):int(560 * U), int(x0):int(460 * U)]
    R, G, B = s[..., 0], s[..., 1], s[..., 2]
    m = (R > 170) & (G > .6 * R) & (G < .95 * R) & (R - B > 60)
    stars = [(x / U + 372, y / U + 400) for x, y, w, h in _blobs(m)
             if 3 * U <= w <= 9.5 * U and 3 * U <= h <= 9.5 * U]
    best = 0
    for fx, fy in stars:
        if not 377 <= fx <= 389:
            continue
        n = 1
        while any(abs(x - (fx + 10 * n)) <= 2.5 and abs(y - fy) <= 2.5 for x, y in stars):
            n += 1
        best = max(best, n)
    return best


def _read_offline(a: np.ndarray, W: int) -> tuple[int, int] | None:
    U = W / OFF_W
    s = _offline_superimposition(a, U)
    if s is None:
        return None
    return _offline_eidolon(a.mean(2), U), s if _offline_stars(a, U) >= 5 else 0


def _read_enka(a: np.ndarray, W: int) -> tuple[int, int] | None:
    s = superimposition(a, W)
    return None if s is None else (eidolon(a, W), s if stars(a, W) >= 5 else 0)


def layout(width: int, height: int) -> str:
    """'offline' (Card Maker, 1500 x 616) or 'enka', from the picture's shape."""
    return "offline" if abs(width / height - OFF_RATIO) < .02 else "enka"


_cache: dict[tuple[str, float], tuple[int, int] | None] = {}


def read(path: str | Path) -> tuple[int, int] | None:
    """(Eidolon, Superimposition) of a character card; S is 0 with a light cone under 5 stars.
    None if the picture can't be read (not a character sheet)."""
    p = Path(path)
    try:
        key = (str(p), p.stat().st_mtime)
    except OSError:
        return None
    if key not in _cache:
        try:
            im = Image.open(p).convert("RGB")
            a, W = np.asarray(im).astype(int), im.width
            reader = _read_offline if layout(im.width, im.height) == "offline" else _read_enka
            _cache[key] = reader(a, W)
        except Exception:
            _cache[key] = None
    return _cache[key]


def prefix(path: str | Path) -> str:
    """'22 ' for E2 S2 (nothing if the card can't be read)."""
    r = read(path)
    return f"{r[0]}{r[1]} " if r else ""
