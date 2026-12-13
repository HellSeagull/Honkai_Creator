"""Every video studied once: where its scenes start and end, and how each moment looks.

The video is read small (160×90) at RATE pictures a second. For each sample: motion (change from the one
before), brightness, detail and colour. A scene ends where the picture changes at once (colour histogram).
Dark or flat stretches (loading, fades, black) are marked dull and never used. Cached per file.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import CACHE
from .audio import NO_WINDOW, ffmpeg, file_key

RATE = 5                       # samples a second
W, H = 160, 90
MIN_SCENE = 0.6                # shorter scenes are joined to the one before
VERSION = "v4"


@dataclass
class Scene:
    start: float
    end: float
    motion: float              # 0..1 (mean change between samples, raw)
    bright: float              # 0..1
    detail: float              # 0..1
    color: float               # 0..1 saturation
    dull: bool = False

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass
class Study:
    path: str
    duration: float
    width: int
    height: int
    fps: float
    scenes: list[Scene]
    motion: list[float] = field(default_factory=list)     # per sample (1 / RATE s)
    key: str = ""
    crop: list[float] = field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])   # the picture without black bars

    def thumb(self, i: int) -> Path:
        return CACHE / f"thumbs_{self.key}" / f"{i}.jpg"

    def motion_between(self, t0: float, t1: float) -> float:
        a, b = int(t0 * RATE), max(int(t0 * RATE) + 1, int(t1 * RATE))
        seg = self.motion[max(0, a):min(len(self.motion), b)]
        return float(np.mean(seg)) if seg else 0.0

    @property
    def usable(self) -> float:
        return sum(s.length for s in self.scenes if not s.dull)


def probe_video(path: str) -> tuple[float, int, int, float]:
    """(duration, width, height, fps)."""
    import re
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    err = r.stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    v = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    f = re.search(r"(\d+(?:\.\d+)?) fps", err)
    return dur, int(v[1]) if v else 0, int(v[2]) if v else 0, float(f[1]) if f else 30.0


def bars_crop(edges: list[tuple[int, int, int, int]]) -> list[float]:
    """[x0, y0, x1, y1] (fractions) of the picture inside black bars baked into the video. edges: the first and
    last lit row and column of each bright sample; the median is taken, so a title over a bar now and then,
    or a scene without bars, doesn't count."""
    if len(edges) < 5:
        return [0.0, 0.0, 1.0, 1.0]
    c0, r0, c1, r1 = (float(np.median(v)) for v in zip(*edges))
    x0, y0, x1, y1 = c0 / W, r0 / H, (c1 + 1) / W, (r1 + 1) / H
    x0, y0 = (x0 if x0 >= 0.03 else 0.0), (y0 if y0 >= 0.03 else 0.0)        # thinner than 3 %: not a bar
    x1, y1 = (x1 if x1 <= 0.97 else 1.0), (y1 if y1 <= 0.97 else 1.0)
    if x1 - x0 < 0.4:
        x0, x1 = 0.0, 1.0
    if y1 - y0 < 0.4:
        y0, y1 = 0.0, 1.0
    pad = 1.0 / H                                  # a little in: the bars' soft edge
    return [round(float(v), 4) for v in (x0 + (pad if x0 else 0), y0 + (pad if y0 else 0),
                                          x1 - (pad if x1 < 1 else 0), y1 - (pad if y1 < 1 else 0))]


def cached(path: str) -> Study | None:
    f = CACHE / f"scenes_{file_key(path, VERSION)}.json"
    if not f.exists():
        return None
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        d["scenes"] = [Scene(**s) for s in d["scenes"]]
        return Study(**d)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def study(path: str, progress=None, cancelled=lambda: False) -> Study | None:
    """Study the video (or return the cached study). progress(fraction); None when cancelled."""
    got = cached(path)
    if got is not None:
        return got
    import cv2
    key = file_key(path, VERSION)
    dur, vw, vh, fps = probe_video(path)
    proc = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(path), "-an", "-vf", f"fps={RATE},scale={W}:{H}",
                             "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    size = W * H * 3
    motion, bright, detail, color, cut = [], [], [], [], []
    thumbs: list[np.ndarray] = []                 # one small picture a second (scene thumbnails come from them)
    prev_gray = prev_hist = None
    edges: list = []                              # lit area of each bright sample (black bars)
    n = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            if cancelled():
                proc.kill()
                return None
            rgb = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256])
            cv2.normalize(hist, hist)
            g = gray.astype(np.float32) / 255
            if prev_gray is None:
                motion.append(0.0)
                cut.append(True)
            else:
                motion.append(float(np.abs(g - prev_gray).mean()))
                d = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA)
                cut.append(d > 0.42)
            bright.append(float(g.mean()))
            if bright[-1] > 0.12:
                lr, lc = np.where(g.mean(axis=1) > 0.06)[0], np.where(g.mean(axis=0) > 0.06)[0]
                if len(lr) and len(lc):
                    edges.append((lc[0], lr[0], lc[-1], lr[-1]))
            detail.append(float(min(1.0, cv2.Laplacian(gray, cv2.CV_32F).var() / 2500)))
            color.append(float(hsv[..., 1].mean() / 255))
            if n % RATE == 0:
                thumbs.append(rgb.copy())
            prev_gray, prev_hist = g, hist
            n += 1
            if progress and n % (RATE * 10) == 0 and dur:
                progress(min(0.99, n / RATE / dur))
    finally:
        try:
            proc.stdout.close()
        except OSError:
            pass
        proc.wait()
    if n == 0:
        raise RuntimeError(f"Can't read the video {Path(path).name}")
    total = n / RATE
    dur = dur or total
    # scenes: between cuts; very short ones joined to the one before
    starts = [i for i, c in enumerate(cut) if c]
    bounds = []
    for i in starts:
        if bounds and (i - bounds[-1]) / RATE < MIN_SCENE:
            continue
        bounds.append(i)
    bounds.append(n)
    m_arr, b_arr, d_arr, c_arr = map(np.array, (motion, bright, detail, color))
    g_std = None
    scenes = []
    for a, b in zip(bounds, bounds[1:]):
        sl = slice(a + 1 if b - a > 2 else a, b)            # the cut's own jump is not motion
        mo = float(np.median(m_arr[sl])) if b - a > 1 else 0.0
        br, de, co = float(b_arr[a:b].mean()), float(d_arr[a:b].mean()), float(c_arr[a:b].mean())
        dull = br < 0.07 or de < 0.004 or (br > 0.93 and de < 0.02)
        scenes.append(Scene(round(a / RATE, 3), round(min(dur, b / RATE), 3), round(mo, 5), round(br, 4),
                            round(de, 4), round(co, 4), dull))
    st = Study(str(path), round(dur, 3), vw, vh, fps, scenes, [round(v, 5) for v in motion], key,
               bars_crop(edges))
    # thumbnails: the middle second of each scene
    tdir = CACHE / f"thumbs_{key}"
    tdir.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(scenes):
        j = min(len(thumbs) - 1, int((s.start + s.end) / 2))
        cv2.imwrite(str(tdir / f"{i}.jpg"), cv2.cvtColor(thumbs[j], cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 80])
    d = asdict(st)
    (CACHE / f"scenes_{key}.json").write_text(json.dumps(d), encoding="utf-8")
    if progress:
        progress(1.0)
    return st
