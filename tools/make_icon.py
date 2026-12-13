"""Build the app icon from one picture (no extra packages needed).

    .venv\\Scripts\\python tools\\make_icon.py [picture.png]      (default: icons\\source.png)

Writes icons\\video_maker.png (256 px) and icons\\video_maker.ico (16-256 px). The picture must be a PNG.
Its empty border is trimmed and it is centred on a square; if it has no transparency, the background
colour of its corners is made transparent.
"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "icons"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


# ------------------------------------------------------------------ PNG in
def read_png(path: Path) -> tuple[int, int, list[list[tuple[int, int, int, int]]]]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        sys.exit(f"{path} is not a PNG file.")
    pos, idat, palette, trns = 8, b"", None, None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"PLTE":
            palette = [tuple(chunk[i:i + 3]) for i in range(0, n, 3)]
        elif kind == b"tRNS":
            trns = chunk
        elif kind == b"IDAT":
            idat += chunk
    if depth != 8 or interlace:
        sys.exit("Only 8-bit, non-interlaced PNGs are supported: re-save it from any image editor.")
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    raw, stride = zlib.decompress(idat), w * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        px = []
        for x in range(w):
            v = line[x * bpp:(x + 1) * bpp]
            if ctype == 6:
                px.append(tuple(v))
            elif ctype == 2:
                px.append((*v, 255))
            elif ctype == 0:
                px.append((v[0], v[0], v[0], 255))
            elif ctype == 4:
                px.append((v[0], v[0], v[0], v[1]))
            else:
                alpha = trns[v[0]] if trns and v[0] < len(trns) else 255
                px.append((*palette[v[0]], alpha))
        rows.append(px)
        prev = line
    return w, h, rows


# ------------------------------------------------------------ clean + fit
def key_out_background(rows):
    """No transparency in the file: turn the corner colour (e.g. white) into transparency, softly."""
    h, w = len(rows), len(rows[0])
    if any(p[3] < 250 for p in (rows[0][0], rows[0][-1], rows[-1][0], rows[-1][-1])):
        return rows   # already transparent
    bg = [sum(p[k] for p in (rows[0][0], rows[0][-1], rows[-1][0], rows[-1][-1])) / 4 for k in range(3)]
    out = []
    for row in rows:
        new = []
        for r, g, b, a in row:
            d = max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2]))
            t = min(1.0, max(0.0, (d - 8) / 40))   # 0 = background, 1 = picture
            if t < 1:   # un-mix the background from the edge pixels
                k = max(t, 1e-6)
                r, g, b = (min(255, max(0, round((v - bgv * (1 - k)) / k))) for v, bgv in zip((r, g, b), bg))
            new.append((r, g, b, round(a * t)))
        out.append(new)
    return out


def fit_square(rows):
    """Trim the empty border and centre the picture on a square with a small margin."""
    h, w = len(rows), len(rows[0])
    ys = [y for y in range(h) if any(p[3] > 8 for p in rows[y])]
    xs = [x for x in range(w) if any(rows[y][x][3] > 8 for y in ys)]
    if not ys:
        sys.exit("The picture is empty (fully transparent).")
    x0, x1, y0, y1 = xs[0], xs[-1] + 1, ys[0], ys[-1] + 1
    side = round(max(x1 - x0, y1 - y0) * 1.04)
    ox, oy = (side - (x1 - x0)) // 2, (side - (y1 - y0)) // 2
    sq = [[(0, 0, 0, 0)] * side for _ in range(side)]
    for y in range(y0, y1):
        sq[y - y0 + oy][ox:ox + x1 - x0] = rows[y][x0:x1]
    return sq


def resize(rows, n):
    """Area average with premultiplied alpha (good for shrinking)."""
    s = len(rows)
    out = []
    for ty in range(n):
        ya, yb = ty * s / n, (ty + 1) * s / n
        line = []
        for tx in range(n):
            xa, xb = tx * s / n, (tx + 1) * s / n
            acc = [0.0, 0.0, 0.0, 0.0]
            area = 0.0
            for y in range(int(ya), min(s, int(yb) + 1)):
                wy = min(yb, y + 1) - max(ya, y)
                if wy <= 0:
                    continue
                row = rows[y]
                for x in range(int(xa), min(s, int(xb) + 1)):
                    wx = min(xb, x + 1) - max(xa, x)
                    if wx <= 0:
                        continue
                    r, g, b, a = row[x]
                    wgt = wx * wy
                    al = a * wgt
                    acc[0] += r * al
                    acc[1] += g * al
                    acc[2] += b * al
                    acc[3] += al
                    area += wgt
            a = acc[3] / area if area else 0
            if acc[3]:
                line.append((round(acc[0] / acc[3]), round(acc[1] / acc[3]), round(acc[2] / acc[3]), round(a)))
            else:
                line.append((0, 0, 0, 0))
        out.append(line)
    return out


# -------------------------------------------------------------- files out
def png_bytes(rows) -> bytes:
    h, w = len(rows), len(rows[0])
    raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in rows)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def dib_bytes(rows) -> bytes:
    """Classic 32-bit icon image (bottom-up BGRA + empty AND mask) for the small sizes."""
    n = len(rows)
    head = struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    pix = b"".join(bytes((b, g, r, a)) for row in reversed(rows) for r, g, b, a in row)
    mask = b"\x00" * (((n + 31) // 32) * 4 * n)
    return head + pix + mask


def write_ico(path: Path, images: dict[int, list]):
    blobs = [(n, png_bytes(img) if n >= 256 else dib_bytes(img)) for n, img in sorted(images.items())]
    out = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    for n, blob in blobs:
        out += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    path.write_bytes(out + b"".join(b for _, b in blobs))


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ICONS / "source.png"
    if not src.exists():
        sys.exit(f"Picture not found: {src}")
    w, h, rows = read_png(src)
    sq = fit_square(key_out_background(rows))
    ICONS.mkdir(exist_ok=True)
    images = {n: resize(sq, n) for n in SIZES}
    (ICONS / "video_maker.png").write_bytes(png_bytes(images[256]))
    write_ico(ICONS / "video_maker.ico", images)
    print(f"{src.name} ({w}x{h}) -> {ICONS / 'video_maker.png'} and {ICONS / 'video_maker.ico'}")


if __name__ == "__main__":
    main()
