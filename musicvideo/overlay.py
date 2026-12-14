"""What is drawn over each frame: cinema bars, the circle visualizer around the logo, the lyrics, the beat
flash and punch.

draw(frame, f) changes frame (H×W×3 uint8, RGB) in place for video frame number f. Only the areas that change
are touched, so a 1080p frame takes a few milliseconds.
"""
from __future__ import annotations

import colorsys
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .lyrics import Line

FONT_DIRS = [Path("C:/Windows/Fonts"), Path.home() / "AppData/Local/Microsoft/Windows/Fonts"]


def hex_rgb(s: str, default=(255, 255, 255)) -> tuple:
    try:
        s = s.lstrip("#")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, AttributeError, IndexError):
        return default


def find_font(name: str) -> str | None:
    p = Path(name)
    if p.is_file():
        return str(p)
    for d in FONT_DIRS:
        f = d / name
        if f.is_file():
            return str(f)
    for fallback in ("seguisb.ttf", "segoeui.ttf", "arialbd.ttf", "arial.ttf"):
        for d in FONT_DIRS:
            if (d / fallback).is_file():
                return str(d / fallback)
    return None


_solid: dict = {}


def solid(h: int, w: int, color) -> np.ndarray:
    """A plain h×w picture of color (kept: made once per size)."""
    key = (h, w, tuple(int(c) for c in color))
    im = _solid.get(key)
    if im is None:
        if len(_solid) > 40:
            _solid.clear()
        im = _solid[key] = np.full((h, w, 3), key[2], np.uint8)
    return im


def blend(dst: np.ndarray, rgb, alpha: np.ndarray, x: int, y: int):
    """Lay rgb (h×w×3 uint8, or a colour tuple) with alpha (h×w float32, 0..1) on dst at (x, y), clipped."""
    H, W = dst.shape[:2]
    h, w = alpha.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    a = np.ascontiguousarray(alpha[y0 - y:y1 - y, x0 - x:x1 - x], np.float32)
    if isinstance(rgb, tuple):
        src = solid(y1 - y0, x1 - x0, rgb)
    else:
        src = np.ascontiguousarray(rgb[y0 - y:y1 - y, x0 - x:x1 - x], np.uint8)
    reg = dst[y0:y1, x0:x1]
    dst[y0:y1, x0:x1] = cv2.blendLinear(np.ascontiguousarray(reg), src, 1.0 - a, a)


class Overlay:
    def __init__(self, style: dict, beats: list[float], downbeats: list[float], energy_at, spec: np.ndarray,
                 lines: list[Line], W: int, H: int, fps: float):
        self.s, self.W, self.H, self.fps = style, W, H, fps
        self.beats = np.array(beats or [0.0])
        self.down = np.array(downbeats or [0.0])
        self.energy_at, self.spec, self.lines = energy_at, spec, lines
        v = style.get("visualizer", {})
        self.vis_on = v.get("on", True)
        self.R = v.get("radius", 0.15) * H
        self.bar_len = v.get("bar_len", 0.11) * H
        # cinema bars: the picture letterboxed to `aspect` inside the frame (black bands top and bottom)
        cin = style.get("cinema", {})
        self.bar_h = 0
        if cin.get("on", False):
            aspect = max(W / H, float(cin.get("aspect", 2.39)))
            self.bar_h = int(round((H - W / aspect) / 2))
        # where the circle sits: "center" (x, y), or a bottom corner (its outer edge `margin` from the frame)
        outer = (self.R * (1 + v.get("pulse", 0.07)) + 0.015 * H + self.bar_len * (1 + 2 * v.get("pulse", 0.07)))
        self.outer = outer
        margin = v.get("margin", 0.03) * H
        place = v.get("place", "center")
        if place in ("bottom-left", "bottom-right"):
            self.cx = margin + outer if place == "bottom-left" else W - margin - outer
            self.cy = H - margin - outer
        else:
            self.cx, self.cy = v.get("x", 0.5) * W, v.get("y", 0.42) * H
        self.place = place
        self.n_bars = max(12, int(v.get("bars", 96)))
        self.bar_w = v.get("bar_width", 0.55)
        self.color = np.array(hex_rgb(v.get("color", "#ffe14a")), np.float32)
        self.rgb = tuple(int(c) for c in self.color)
        self.color2 = np.array(hex_rgb(v.get("color2", "#ff5a5a")), np.float32)
        self.colors = v.get("colors", "one")            # one / gradient / level / rainbow
        self.shape = v.get("shape", "bars")             # bars / blocks / dots / wave
        # shown from start to end (seconds; end 0 = the song's end), faded in and out
        self.v_start = float(v.get("start", 0) or 0)
        self.v_end = float(v.get("end", 0) or 0)
        self.v_fade = max(0.0, float(v.get("fade", 0.6)))
        self.glow = float(v.get("glow", 0.55))
        self.ring = v.get("ring", True)
        self.pulse_amt = float(v.get("pulse", 0.07))
        self.backing = float(v.get("backing", 0.45))
        side = int(2 * (self.R * (1 + self.pulse_amt) + self.bar_len) + 0.12 * H) | 1
        self.side = side
        self.ox, self.oy = int(self.cx - side / 2), int(self.cy - side / 2)
        yy, xx = np.mgrid[0:side, 0:side].astype(np.float32)
        self.dist = np.hypot(xx - side / 2, yy - side / 2)
        # a soft dark disc behind it, so the bars read on bright scenes
        rr = self.R + self.bar_len * 0.9
        self.back = (np.clip(1 - (self.dist - self.R * 0.3) / (rr - self.R * 0.3), 0, 1) ** 1.5 * self.backing)
        self.back = self.back.astype(np.float32)
        # band per bar: mirrored, the lows at the bottom, highs at the top
        half = self.n_bars // 2
        bands = spec.shape[1] if spec is not None and spec.ndim == 2 else 1
        idx = np.linspace(0, bands - 1, half + 1)[:-1].round().astype(int) if bands > 1 else np.zeros(half, int)
        self.bar_band = np.concatenate([idx, idx[::-1]])
        self.angles = np.pi / 2 + np.arange(len(self.bar_band)) * 2 * np.pi / len(self.bar_band)
        # which bar each pixel of the visualizer's square belongs to (by its angle): colours are laid by it
        n = len(self.bar_band)
        ang = np.arctan2(yy - side / 2, xx - side / 2)
        self.bar_idx = (np.round((ang - np.pi / 2) / (2 * np.pi / n)).astype(np.int32) % n)
        # logo, round
        lg = style.get("logo", {})
        self.logo = None
        self.logo_spin = float(lg.get("spin", 0.0))
        self.logo_pulse = float(lg.get("pulse", 0.12))          # grows this much on each beat (loud parts more)
        self.logo_kick = float(lg.get("kick", 0.08))            # and this much more on the first beat of a bar
        p = lg.get("path") or ""
        if p and Path(p).is_file():
            try:
                im = Image.open(p).convert("RGBA")
                d = max(8, int(self.R * 2 * lg.get("size", 0.94)))
                w, h = im.size
                s = min(w, h)
                im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize(
                    (d * 2, d * 2), Image.LANCZOS)
                mask = Image.new("L", (d * 4, d * 4), 0)
                ImageDraw.Draw(mask).ellipse((0, 0, d * 4 - 1, d * 4 - 1), fill=255)
                a = np.array(im)[..., 3].astype(np.float32) / 255
                a *= np.array(mask.resize((d * 2, d * 2), Image.LANCZOS)).astype(np.float32) / 255
                self.logo = (np.array(im)[..., :3].copy(), a)
            except OSError:
                self.logo = None
        # lyrics
        ly = style.get("lyrics", {})
        self.ly_on = ly.get("on", True)
        self.ly_size = max(10, int(ly.get("size", 0.052) * H))
        self.ly_color = hex_rgb(ly.get("color", "#ffffff"))
        self.ly_lead = max(0.0, float(ly.get("lead", 0.15)))        # shown this long before it is sung
        self.ly_fade = max(0.02, float(ly.get("fade", 0.15)))
        self.ly_stay = max(0.0, float(ly.get("stay", 0.2)))         # kept this long after it ends
        self.ly_active = hex_rgb(ly.get("active", "#ffe14a"))
        self.ly_outline = int(self.ly_size * float(ly.get("outline", 0.0) or 0))      # 0: no outline
        # the lyrics' box: in the bottom cinema bar when there is one (beside the circle if it sits there),
        # else centred at height y
        self.ly_x0, self.ly_x1 = W * (1 - ly.get("max_width", 0.86)) / 2, W * (1 + ly.get("max_width", 0.86)) / 2
        self.ly_maxh = H
        if self.bar_h:
            self.ly_y = H - self.bar_h / 2
            self.ly_maxh = self.bar_h * 0.86
            gap = 0.02 * W
            if self.vis_on and self.cy + outer > H - self.bar_h:          # the circle reaches into the bar
                if self.cx < W / 2:
                    self.ly_x0 = max(self.ly_x0, self.cx + outer + gap)
                    self.ly_x1 = W - gap
                else:
                    self.ly_x1 = min(self.ly_x1, self.cx - outer - gap)
                    self.ly_x0 = gap
        else:
            self.ly_y = ly.get("y", 0.86) * H
        self.ly_free = ly.get("place", "auto") == "free"
        if self.ly_free:                                    # placed by hand: centred on (x, y), anywhere
            cx, hw = ly.get("x", 0.5) * W, W * ly.get("max_width", 0.86) / 2
            self.ly_x0, self.ly_x1 = cx - hw, cx + hw
            self.ly_y = ly.get("y", 0.86) * H
            self.ly_maxh = H * 0.3
        self.ly_maxw = max(50.0, self.ly_x1 - self.ly_x0)
        self.ly_box = None                                  # where the last line was drawn (x, y, w, h)
        self.ly_ass = False                                 # True: ffmpeg draws them (an animated lyric style)
        self.ly_space = 1.0                                 # wider gaps when words grow (asslyrics: pop, bump)
        fp = find_font(ly.get("font", "seguisb.ttf"))
        self.font_path = fp
        self._line_cache: dict = {}
        b = style.get("beat", {})
        self.flash, self.punch = float(b.get("flash", 0.18)), float(b.get("punch", 0.022))

    # ------------------------------------------------------------ beat
    def since(self, arr: np.ndarray, t: float) -> float:
        i = np.searchsorted(arr, t, side="right") - 1
        return t - arr[i] if i >= 0 else 99.0

    def pulse(self, t: float) -> float:
        return math.exp(-self.since(self.beats, t) / 0.11) * (0.35 + 0.65 * self.energy_at(t))

    def logo_scale(self, t: float) -> float:
        """The logo's size at t: a bump on every beat, a harder kick on each bar's first beat."""
        kick = math.exp(-self.since(self.down, t) / 0.16) * (0.4 + 0.6 * self.energy_at(t))
        return 1 + self.logo_pulse * self.pulse(t) + self.logo_kick * kick

    # ------------------------------------------------------------ the whole frame
    def draw(self, frame: np.ndarray, f: int):
        t = f / self.fps
        e = self.energy_at(t)
        loud = e >= 0.68
        if self.punch and loud:
            z = self.punch * math.exp(-self.since(self.beats, t) / 0.09)
            if z > 0.002:
                H, W = frame.shape[:2]
                cw, ch = int(W / (1 + z)), int(H / (1 + z))
                x0, y0 = (W - cw) // 2, (H - ch) // 2
                frame[:] = cv2.resize(frame[y0:y0 + ch, x0:x0 + cw], (W, H), interpolation=cv2.INTER_LINEAR)
        if self.flash and loud:
            a = self.flash * math.exp(-self.since(self.down, t) / 0.07)
            if a > 0.01:
                cv2.convertScaleAbs(frame, frame, 1 - a, 255 * a)
        if self.bar_h:
            frame[:self.bar_h] = 0
            frame[self.H - self.bar_h:] = 0
        if self.vis_on:
            self.draw_visualizer(frame, f, t)
        if self.ly_on and self.lines:
            self.draw_lyrics(frame, t)

    # ------------------------------------------------------------ visualizer
    def levels(self, f: int) -> np.ndarray:
        if self.spec is None or len(self.spec) == 0:
            return np.zeros(len(self.bar_band), np.float32)
        row = self.spec[min(len(self.spec) - 1, f)]
        return row[self.bar_band]

    def shown(self, t: float) -> float:
        """How much the visualizer and logo show at t (0..1): between start and end, faded."""
        end = self.v_end if self.v_end > self.v_start else 1e9
        if t < self.v_start or t > end:
            return 0.0
        if not self.v_fade:
            return 1.0
        return float(min(1.0, (t - self.v_start) / self.v_fade if self.v_start > 0 else 1.0,
                         (end - t) / self.v_fade))

    def bar_colors(self, lv: np.ndarray, t: float) -> np.ndarray:
        """n×3 colour of each bar (RGB, 0..255)."""
        n = len(lv)
        if self.colors == "gradient":                      # lows (the bottom) in colour 1, highs (top) colour 2
            top = max(1, int(self.bar_band.max()))
            u = (self.bar_band / top)[:, None]
        elif self.colors == "level":                       # quiet bars colour 1, loud ones colour 2
            u = np.clip(lv.astype(np.float32) ** 0.8, 0, 1)[:, None]
        elif self.colors == "rainbow":
            out = np.empty((n, 3), np.float32)
            for i in range(n):
                out[i] = colorsys.hsv_to_rgb((i / n + t * 0.04) % 1.0, 0.72, 1.0)
            return out * 255
        else:
            return np.repeat(self.color[None], n, 0)
        return self.color[None] * (1 - u) + self.color2[None] * u

    def draw_visualizer(self, frame: np.ndarray, f: int, t: float):
        show = self.shown(t)
        if show <= 0.003:
            return
        side = self.side
        c2 = side                                                    # the centre, at 2×
        pul = self.pulse(t) * self.pulse_amt
        R = self.R * (1 + pul)
        lv = self.levels(f)
        n = len(lv)
        multi = self.colors != "one"
        mask = np.zeros((side * 2, side * 2), np.uint8)              # drawn 2× and shrunk: smooth edges

        thick = max(2, int(2 * math.pi * R * 2 / n * self.bar_w))
        r0 = (R + 0.015 * self.H) * 2
        lens = (0.04 + 0.96 * np.asarray(lv, np.float32) ** 1.4) * self.bar_len * (1 + pul * 2) * 2
        ca, sa = np.cos(self.angles), np.sin(self.angles)

        def pt(i, r):
            return int(c2 + ca[i] * r), int(c2 + sa[i] * r)

        if self.shape == "wave":
            sm = (np.roll(lens, 1) + 2 * lens + np.roll(lens, -1)) / 4      # a smooth closed line through the tips
            for i in range(n):
                j = (i + 1) % n
                quad = np.array([pt(i, r0), pt(i, r0 + sm[i]), pt(j, r0 + sm[j]), pt(j, r0)], np.int32)
                m = int(255 * 0.32)
                cv2.fillPoly(mask, [quad], m, cv2.LINE_AA)
            w = max(2, int(thick * 0.6))
            for i in range(n):
                j = (i + 1) % n
                m = 255
                cv2.line(mask, pt(i, r0 + sm[i]), pt(j, r0 + sm[j]), m, w, cv2.LINE_AA)
        elif self.shape in ("blocks", "dots"):
            seg = max(4.0, self.bar_len * 2 * 0.1)                     # 10 steps over the longest bar
            for i in range(n):
                m = 255
                k = 0
                while k * seg <= lens[i] or k == 0:
                    a, b = r0 + k * seg, r0 + k * seg + seg * 0.62
                    if self.shape == "blocks":                     # square ends: the gaps stay open
                        hx, hy = -sa[i] * thick / 2, ca[i] * thick / 2
                        (ax, ay), (bx, by) = pt(i, a), pt(i, b)
                        quad = np.array([(ax + hx, ay + hy), (bx + hx, by + hy), (bx - hx, by - hy),
                                         (ax - hx, ay - hy)], np.int32)
                        cv2.fillPoly(mask, [quad], m, cv2.LINE_AA)
                    else:
                        rr = max(2, int(min(thick, seg) * 0.5))
                        cv2.circle(mask, pt(i, (a + b) / 2), rr, m, -1, cv2.LINE_AA)
                    k += 1
        else:
            for i in range(n):
                m = 255
                cv2.line(mask, pt(i, r0), pt(i, r0 + lens[i]), m, thick, cv2.LINE_AA)
        if self.ring:
            rr = int(R * 2 + 0.006 * self.H * 2)
            rw = max(2, int(0.006 * self.H * 2))
            cv2.circle(mask, (c2, c2), rr, 255, rw, cv2.LINE_AA)
        A = cv2.resize(mask, (side, side), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        if self.backing:
            blend(frame, (0, 0, 0), self.back * show, self.ox, self.oy)
        gs = self.glow * (0.7 + 0.6 * pul / max(1e-6, self.pulse_amt)) if self.glow else 0.0
        k = int(0.03 * self.H) | 1
        bars = A
        if gs:
            g = cv2.GaussianBlur(A, (k, k), 0) * gs
            bars = 1 - (1 - np.clip(g, 0, 1)) * (1 - A)              # glow and bars: one blend
        ink = self.bar_colors(lv, t).astype(np.uint8)[self.bar_idx] if multi else self.rgb
        blend(frame, ink, bars * show, self.ox, self.oy)
        if self.logo is not None:
            rgb, a = self.logo
            d = int(a.shape[0] / 2 * self.logo_scale(t))
            if self.logo_spin:
                M = cv2.getRotationMatrix2D((a.shape[1] / 2, a.shape[0] / 2), -t * self.logo_spin * 360 / 60, 1)
                rgb = cv2.warpAffine(rgb, M, (a.shape[1], a.shape[0]))
                a = cv2.warpAffine(a, M, (a.shape[1], a.shape[0]))
            rgb_s = cv2.resize(rgb, (d, d), interpolation=cv2.INTER_AREA)
            a_s = cv2.resize(a, (d, d), interpolation=cv2.INTER_AREA)
            blend(frame, rgb_s, a_s * show, int(self.cx - d / 2), int(self.cy - d / 2))
        else:
            d = int(self.R * 1.6 * self.logo_scale(t))
            disc = np.zeros((d, d), np.float32)
            cv2.circle(disc, (d // 2, d // 2), d // 2 - 1, 1.0, -1, cv2.LINE_AA)
            blend(frame, tuple(int(c * 0.25) for c in self.color), disc * (0.55 * show),
                  int(self.cx - d / 2), int(self.cy - d / 2))

    # ------------------------------------------------------------ lyrics
    def _font(self, size):
        key = ("font", size)
        if key not in self._line_cache:
            try:
                self._line_cache[key] = ImageFont.truetype(self.font_path, size) if self.font_path else \
                    ImageFont.load_default()
            except OSError:
                self._line_cache[key] = ImageFont.load_default()
        return self._line_cache[key]

    def layout_line(self, line: Line):
        """The line drawn once: (rgb normal, rgb active, alpha, word boxes [(x0, y0, x1, y1)], words timing).
        Too wide: on two rows, then smaller, so it never leaves the picture."""
        key = (id(line), line.text, line.t, self.ly_space)
        got = self._line_cache.get(key)
        if got is not None:
            return got
        times = line.word_times()
        words = [w for _, _, w in times] or line.text.split()
        size = self.ly_size
        while True:
            font = self._font(size)
            space = font.getlength(" ") * self.ly_space
            widths = [font.getlength(w) for w in words]
            rows = [[]]
            cur = 0.0
            for i, wd in enumerate(widths):
                if rows[-1] and cur + space + wd > self.ly_maxw:
                    rows.append([])
                    cur = 0.0
                cur += (space if rows[-1] else 0) + wd
                rows[-1].append(i)
            asc, desc = font.getmetrics()
            lh = asc + desc
            gap = int(lh * 0.1)
            if (len(rows) <= 2 and len(rows) * lh + (len(rows) - 1) * gap <= self.ly_maxh) or size <= 12:
                break
            size = int(size * 0.92)
        o = int(round(self.ly_outline * size / self.ly_size)) if self.ly_outline else 0
        width = int(max(sum(widths[i] for i in r) + space * (len(r) - 1) for r in rows)) + 4 * o + 8
        height = len(rows) * lh + (len(rows) - 1) * gap + 4 * o + 8
        boxes = [None] * len(words)
        txt = Image.new("L", (width, height), 0)
        edge = Image.new("L", (width, height), 0)
        dt, de = ImageDraw.Draw(txt), ImageDraw.Draw(edge)
        y = 2 * o + 4
        for r in rows:
            rw = sum(widths[i] for i in r) + space * (len(r) - 1)
            x = (width - rw) / 2
            for i in r:
                if o:
                    de.text((x, y), words[i], font=font, fill=255, stroke_width=o, stroke_fill=255)
                dt.text((x, y), words[i], font=font, fill=255)
                boxes[i] = (int(x), int(y - o), int(x + widths[i] + 1), int(y + lh + o))
                x += widths[i] + space
            y += lh + gap
        a_txt = np.array(txt).astype(np.float32) / 255
        a_edge = (np.array(cv2.GaussianBlur(np.array(edge), (3, 3), 0)).astype(np.float32) / 255) if o else None
        got = (a_txt, a_edge, boxes, times, (width, height), size)
        if len(self._line_cache) > 60:
            fonts = {k: v for k, v in self._line_cache.items() if k[0] == "font"}
            self._line_cache = fonts
        self._line_cache[key] = got
        return got

    def line_xy(self, w: int, h: int) -> tuple[int, int]:
        """Top left of a laid out line of w×h: centred in the lyrics' box, kept in the picture."""
        x, y = int((self.ly_x0 + self.ly_x1) / 2 - w / 2), int(self.ly_y - h / 2)
        return max(0, min(self.W - w, x)), max(0, min(self.H - h, y))

    def draw_lyrics(self, frame: np.ndarray, t: float):
        lead, stay, fd = self.ly_lead, self.ly_stay, self.ly_fade
        line = next((l for l in self.lines if l.t - lead <= t < l.end + stay), None)
        if line is None:
            return
        fade = min(1.0, (t - (line.t - lead)) / fd, (line.end + stay - t) / fd)
        fade = max(0.0, fade)
        a_txt, a_edge, boxes, times, (w, h), _ = self.layout_line(line)
        x, y = self.line_xy(w, h)
        self.ly_box = (x, y, w, h)
        if self.ly_ass:                                     # drawn by ffmpeg (asslyrics.py): only its place here
            return
        # outline (dark) if any, then the text: the sung part in the active colour
        if a_edge is not None:
            blend(frame, (0, 0, 0), a_edge * (0.85 * fade), x, y)
        sung = np.zeros((h, w), np.float32)
        for (t0, t1, _), b in zip(times, boxes):
            if b is None or t < t0:
                continue
            x0, y0, x1, y1 = b
            frac = 1.0 if t >= t1 else (t - t0) / max(1e-3, t1 - t0)
            sung[max(0, y0):y1, x0:x0 + max(0, int((x1 - x0) * frac))] = 1.0
        if sung.any():
            col = cv2.blendLinear(solid(h, w, self.ly_color), solid(h, w, self.ly_active), 1 - sung, sung)
        else:
            col = solid(h, w, self.ly_color)
        blend(frame, col, a_txt * fade, x, y)
