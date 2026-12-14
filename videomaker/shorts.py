"""YouTube Short from a finished run: the end of the best fight (up to the results screen), vertical.

    1080x1920: the fight's 16:9 picture in the middle, a blurred, darker copy of it filling above and below,
    the video's title at the top and the fight's score at the bottom (drawn with Pillow, the app's font).

The clip is the last `seconds` of the take (rules.json preset "short": {"seconds": 45}; 45 by default, at most 59
so YouTube files it as a Short). Written next to the video as <video>_short.mp4 with <video>_short.txt: the video's
description with "#Shorts" added to the title, so Publish on YouTube works on it like on the video.

With "per_fight": true (Memorial Arena, Starward, Anomaly) every fight gets its own Short, <video>_short_<n>.mp4,
titled from the block's "title" ({boss} {score} {n} {pair}, the card name's {1} {2}…, {version} {week}…) and
described without timecodes.
"""
from __future__ import annotations

import subprocess
import tempfile
import threading
from pathlib import Path

from PIL import Image, ImageDraw

from .engine import FFMPEG, NO_WINDOW, probe

W, H = 1080, 1920
DEFAULT_SECONDS = 45
MAX_SECONDS = 59
FONT = "seguisb.ttf"          # Segoe UI Semibold (Windows); Pillow's default font if missing


class Cancelled(Exception):
    pass


def short_path(video: str | Path, n: int = 0) -> Path:
    """<video>_short.mp4, or with one Short per fight (n = 1, 2, 3…) <video>_short_<n>.mp4."""
    v = Path(video)
    return v.with_name(f"{v.stem}_short{f'_{n}' if n else ''}.mp4")


def per_fight(cfg: dict) -> bool:
    """The preset's "short" block says one Short per fight (Memorial Arena, Starward, Anomaly)."""
    return bool((cfg or {}).get("per_fight"))


TITLE_MAX = 100                     # YouTube's limit


def fight_title(cfg: dict, parts: list[str], values: dict) -> str:
    """A per-fight Short's title from the preset's "short" "title" (a text, or one per card mode like the
    video's title). A " | " part whose placeholder has no value is left out; " #Shorts" ends it."""
    from .description import TOKEN, fill, title_template
    t = title_template({"title": cfg.get("title") or "{boss} {score}"}, parts)
    keep = [s.strip() for s in (fill(seg, parts, values) for seg in t.split("|"))]
    keep = [s for s in keep if s and not TOKEN.search(s)]
    title = " | ".join(keep) or str(values.get("boss") or "Short")
    return (title[:TITLE_MAX - 8].rstrip() + " #Shorts").strip()


def best_fight(fights: list[dict]) -> dict | None:
    """The fight to show: the highest score; with cycles only (Anomaly, MoC), the last fight (the King)."""
    scored = [f for f in fights if isinstance(f.get("score"), int) and f.get("take")]
    if scored:
        return max(scored, key=lambda f: f["score"])
    taken = [f for f in fights if f.get("take")]
    return taken[-1] if taken else None


def _font(size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size)


def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int, lines: int) -> list[str]:
    out, cur = [], ""
    for word in text.split():
        t = f"{cur} {word}".strip()
        if d.textlength(t, font=font) <= width:
            cur = t
            continue
        if cur:
            out.append(cur)
        cur = word
        if len(out) == lines:
            break
    if cur and len(out) < lines:
        out.append(cur)
    if len(out) == lines and " ".join(out) != " ".join(text.split()):
        last = out[-1]
        while last and d.textlength(last + "…", font=font) > width:
            last = last[:-1]
        out[-1] = last.rstrip() + "…"
    return out


def _fit(d: ImageDraw.ImageDraw, text: str, size: int, width: int):
    """The biggest font up to size that fits text in width."""
    while size > 24 and d.textlength(text, font=_font(size)) > width:
        size -= 4
    return _font(size)


def overlay(title: str, boss: str = "", score: str = "") -> Image.Image:
    """The texts over the video: the title (up to 3 lines) at the top; under the video the boss and, in a
    yellow pill, its score. Every text is fitted to the frame."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    vid_top = (H - W * 9 // 16) // 2
    vid_bottom = vid_top + W * 9 // 16
    f = _font(58)
    rows = _wrap(d, title, f, W - 120, 3)
    lh = 72
    y = vid_top - 60 - lh * len(rows)
    for r in rows:
        d.text((W // 2 + 3, y + 3), r, font=f, fill=(0, 0, 0, 150), anchor="mt")
        d.text((W // 2, y), r, font=f, fill=(255, 255, 255, 255), anchor="mt")
        y += lh
    y = vid_bottom + 70
    if boss:
        fb = _fit(d, boss, 60, W - 120)
        d.text((W // 2 + 3, y + 3), boss, font=fb, fill=(0, 0, 0, 150), anchor="mt")
        d.text((W // 2, y), boss, font=fb, fill=(255, 255, 255, 255), anchor="mt")
        y += 100
    if score:
        fs = _fit(d, score, 96, W - 220)
        tw = d.textlength(score, font=fs)
        d.rounded_rectangle((W // 2 - tw / 2 - 50, y, W // 2 + tw / 2 + 50, y + 136), 68, fill=(255, 225, 74, 240))
        d.text((W // 2, y + 68), score, font=fs, fill=(28, 24, 56, 255), anchor="mm")
    return img


def make_short(take: str, out: str | Path, title: str, boss: str = "", score: str = "",
               seconds: float = DEFAULT_SECONDS,
               progress=lambda frac: None, cancel: threading.Event | None = None) -> Path:
    """Write the Short (the last `seconds` of take). Returns its path."""
    out = Path(out)
    seconds = max(5.0, min(float(seconds or DEFAULT_SECONDS), MAX_SECONDS))
    info = probe(take)
    dur = info.duration or seconds
    start = max(0.0, dur - seconds)
    length = dur - start
    with tempfile.TemporaryDirectory() as tmp:
        ov = Path(tmp) / "overlay.png"
        overlay(title, boss, score).save(ov)
        fade = max(0.0, length - 0.6)
        vf = (f"[0:v]split[a][b];"
              f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:2,"
              f"eq=brightness=-0.18:saturation=1.1[bg];"
              f"[b]scale={W}:-2[fg];[bg][fg]overlay=0:(H-h)/2[v1];[v1][1:v]overlay=0:0,fps=60,"
              f"fade=t=in:d=0.3,fade=t=out:st={fade:.2f}:d=0.6,format=yuv420p[v]")
        cmd = [FFMPEG, "-hide_banner", "-y", "-nostats", "-progress", "pipe:1",
               "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(take), "-loop", "1", "-i", str(ov),
               "-filter_complex", vf, "-map", "[v]"]
        if info.has_audio:
            cmd += ["-map", "0:a:0", "-af", f"afade=t=out:st={fade:.2f}:d=0.6", "-c:a", "aac", "-b:a", "192k"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-t", f"{length:.3f}",
                "-movflags", "+faststart", str(out)]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        err: list[str] = []
        t = threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True)
        t.start()
        for row in proc.stdout:
            if cancel is not None and cancel.is_set():
                proc.kill()
                break
            if row.startswith("out_time_us="):
                try:
                    progress(min(1.0, int(row.split("=")[1]) / 1e6 / length))
                except ValueError:
                    pass
        proc.wait()
        t.join(2)
        if cancel is not None and cancel.is_set():
            out.unlink(missing_ok=True)
            raise Cancelled()
        if proc.returncode != 0:
            out.unlink(missing_ok=True)
            raise RuntimeError("ffmpeg: " + "".join(err[-8:]).strip())
    return out


def write_txt(video: str | Path, short: str | Path, title: str = "") -> Path:
    """<short>.txt: the video's description, "#Shorts" added to its title (line 1).
    With a title (one Short per fight): that title instead, and no timecodes (the chapters block and any
    "1:23 - ..." line are left out: a Short is one fight)."""
    from .description import CHAPTER
    src = Path(video).with_suffix(".txt")
    dst = Path(short).with_suffix(".txt")
    try:
        lines = src.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = [Path(video).stem]
    if title:
        lines = [title] + [l for l in lines[1:] if not CHAPTER.match(l.strip())]
        out = []                                    # no double blank lines where the chapters were
        for l in lines:
            if l.strip() or (out and out[-1].strip()):
                out.append(l)
        lines = out
    elif lines and "#shorts" not in lines[0].lower():
        lines[0] = (lines[0].rstrip()[:90] + " #Shorts").strip()
    dst.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dst
