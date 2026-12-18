"""YouTube Short from a finished run: the end of the best fight (up to the results screen), vertical.

    1080x1920: the fight's 16:9 picture in the middle, a blurred, darker copy of it filling above and below,
    the video's title at the top and the fight's score at the bottom (drawn with Pillow, the app's font).

The clip is the last `seconds` of the take (rules.json preset "short": {"seconds": 45}; 45 by default, at most 59
so YouTube files it as a Short). Written next to the video as <video>_short.mp4 with <video>_short.txt: the video's
description with "#Shorts" added to the title, so Publish on YouTube works on it like on the video.

With "per_fight": true (Memorial Arena, Starward, Anomaly) every fight gets its own Short, <video>_short_<n>.mp4,
titled from the block's "title" ({boss} {score} {n} {pair}, the card name's {1} {2}…, {version} {week}…) and
described without timecodes.

One Short can be made again (remake) with an edited name / title: from its take, or when the take is gone cut
from the finished video at its chapter times (render_fights). Edits are kept in <video>.shorts.json.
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
    keep = [" ".join(s.split()) for s in (fill(seg, parts, values) for seg in t.split("|"))]
    keep = [s for s in keep if s and not TOKEN.search(s)]
    title = " | ".join(keep) or str(values.get("boss") or "Short")
    return (title[:TITLE_MAX - 8].rstrip() + " #Shorts").strip()


def clamp_title(title: str) -> str:
    """A Short's title cut to YouTube's limit, " #Shorts" kept at its end."""
    base = title.replace(" #Shorts", "").strip()
    return (base[:TITLE_MAX - 8].rstrip() + " #Shorts").strip()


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
               progress=lambda frac: None, cancel: threading.Event | None = None,
               start: float = 0.0, end: float | None = None) -> Path:
    """Write the Short (the last `seconds` of take). Returns its path.
    With end (a fight inside the finished video, see render_fights): the last `seconds` before end, not before
    start."""
    out = Path(out)
    seconds = max(5.0, min(float(seconds or DEFAULT_SECONDS), MAX_SECONDS))
    info = probe(take)
    dur = info.duration or seconds
    if end is not None:
        dur = min(dur, end)
    start = max(0.0, start or 0.0, dur - seconds)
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


# ------------------------------------------------------------------ editing / remaking one Short
# The Done page edits a per-fight Short's name, score text and title, then remakes just that Short. The edits are
# kept in <video>.shorts.json ({"2": {"boss": …, "what": …, "title": …}}), moved along with the video (cleanup.py).

def edits_path(video: str | Path) -> Path:
    return Path(video).with_suffix(".shorts.json")


def _size(video) -> int:
    try:
        return Path(video).stat().st_size
    except OSError:
        return -1


def saved_edits(video: str | Path) -> dict:
    """{n: {"boss", "what", "title"}} saved for the video's Shorts ({} when none, or when they were saved for an
    earlier render of the same file name: "video_size" differs)."""
    import json
    try:
        data = json.loads(edits_path(video).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("video_size") != _size(video):
        return {}
    return {int(k): v for k, v in data.items() if str(k).isdigit() and isinstance(v, dict)}


def save_edit(video: str | Path, n: int, **values):
    import json
    data = {str(k): v for k, v in saved_edits(video).items()}
    data.setdefault(str(n), {}).update({k: v for k, v in values.items() if v is not None})
    data["video_size"] = _size(video)
    edits_path(video).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def fight_name(line: str) -> str:
    """The boss of a card / chapter fight line ("Nikador ► Acheron - 0 Cycle" -> Nikador;
    "WoP ► Alien Guard: Supplement ► 47904" -> Alien Guard: Supplement)."""
    import re
    from .description import CHAP_TIME
    line = CHAP_TIME.sub("", line.strip())
    if "►" not in line:
        return ""
    parts = [p.strip() for p in line.split("►")]
    name = parts[1] if len(parts) >= 3 else parts[0]
    return re.sub(r"(?i)^(king|knight\s*\d*)\s*:\s*", "", re.sub(r"\s+-\s+.*$", "", name)).strip()


def line_score(line: str) -> tuple[int | None, int | None]:
    """(score, cycles) a chapter line ends with ("- 0 Cycle", "- 40000 pts", "► 47904"), else None."""
    import re
    from .description import CYCLES, POINTS
    line = line.strip()
    if (m := CYCLES.search(line)):
        return None, int(m[1])
    if (m := POINTS.search(line)):
        return int(re.sub(r"\D", "", m[1])), None
    last = line.split("►")[-1].strip().replace(" ", "")
    return (int(last), None) if "►" in line and last.isdigit() else (None, None)


def what_of(score, cycles) -> str:
    """The score as the Short shows it (its yellow pill)."""
    if cycles is not None:
        return f"{cycles} cycle{'s' if cycles != 1 else ''}"
    return f"{score:,}".replace(",", " ") if isinstance(score, int) else ""


def _secs(t: str) -> float:
    v = 0.0
    for part in t.split(":"):
        v = v * 60 + int(part)
    return v


def render_fights(video: str | Path, project: str | Path) -> list[dict]:
    """Where each content clip is in the finished video, from its description's chapters and the project's
    parts: [{k (index in the project's content), path, start, end, label}]. [] when the chapters don't line up
    with the parts (e.g. phase chapters) or there is no description."""
    from .description import CHAPTER
    from .engine import Project
    from .rules import SECTIONS
    try:
        lines = Path(video).with_suffix(".txt").read_text(encoding="utf-8").splitlines()
        proj = Project.load(project)
    except (OSError, ValueError):
        return []
    chapters = [(_secs(m[1]), m[2]) for m in (CHAPTER.match(l.strip()) for l in lines) if m and "?" not in m[1]]
    segs = []
    for sec in SECTIONS:
        files = getattr(proj, sec)
        if files:
            segs += [("content", i) for i in range(len(files))] if sec == "content" else [(sec, -1)]
    if len(chapters) == len(segs) - 1 and [s for s, _ in segs[:2]] == ["intro", "card"]:
        del segs[1]                                     # the intro and the card share one line
    if len(chapters) != len(segs):
        return []
    try:
        total = probe(video).duration or chapters[-1][0]
    except Exception:
        total = chapters[-1][0]
    out = []
    for i, ((sec, k), (at, label)) in enumerate(zip(segs, chapters)):
        if sec == "content":
            end = chapters[i + 1][0] if i + 1 < len(chapters) else total
            out.append({"k": k, "path": proj.content[k], "start": at, "end": end, "label": label})
    return out


def cut_end(video: str | Path, t: float, span: float = 1.6) -> float:
    """The exact cut between two clips near t (a chapter time, rounded to the second). The clips were joined
    one after the other, so where one ends the frame times step off their grid (a clip's length is rarely a
    whole number of frames): the step closest to t. Else the darkest frame there (each clip fades in from
    black); t itself when neither is found."""
    t0 = max(0.0, t - span)
    cmd = [FFMPEG, "-hide_banner", "-nostats", "-ss", f"{t0:.3f}", "-t", f"{2 * span:.3f}", "-i", str(video),
           "-an", "-vf", "setpts=PTS-STARTPTS,scale=96:-2,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
           "-f", "null", "-"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             creationflags=NO_WINDOW, timeout=120)
    except Exception:
        return t
    frames, at = [], None
    for row in res.stdout.splitlines():
        if "pts_time:" in row:
            try:
                at = float(row.split("pts_time:")[1].split()[0])
            except ValueError:
                at = None
        elif row.startswith("lavfi.signalstats.YAVG=") and at is not None:
            frames.append((t0 + at, float(row.split("=")[1])))
    if len(frames) < 3:
        return t
    steps = sorted(b[0] - a[0] for a, b in zip(frames, frames[1:]))
    grid = steps[len(steps) // 2]
    joins = [b[0] for a, b in zip(frames[1:], frames[2:])       # (the first frame after a seek can be off)
             if grid + 0.0015 < b[0] - a[0] < grid * 2.5]
    if joins:
        return min(joins, key=lambda j: abs(j - t))
    at, low = min(frames, key=lambda f: f[1])
    return t if low > 18 else at                        # black is 16: > 18, no fade to black here


def remake(video: str | Path, n: int, fight: dict, title: str, seconds: float = DEFAULT_SECONDS,
           from_take: bool = True, keep_text: bool = True, progress=lambda frac: None,
           cancel: threading.Event | None = None) -> Path:
    """Make Short n of video again with this fight {boss, what, take, start/end (in the video)} and title.
    From the fight's take when it is still there (and from_take), else cut from the finished video itself.
    The new file is written first; then the old Short and its .txt go to the Recycle Bin (never deleted) and
    the new one takes their name. keep_text: the Short's own .txt with only its title (line 1) changed;
    else written again from the video's description. A YouTube upload record (<short>.youtube.json) is left
    as it is: that Short is never uploaded twice. The edits are saved (save_edit)."""
    from .cleanup import recycle
    out = short_path(video, n)
    tmp = out.with_name(f"{out.stem}.remake.mp4")
    overlay_title = title.replace(" #Shorts", "")
    take = fight.get("take") or ""
    if from_take and take and Path(take).exists():
        make_short(take, tmp, overlay_title, fight.get("boss", ""), fight.get("what", ""), seconds, progress, cancel)
    elif fight.get("end"):
        end = cut_end(video, float(fight["end"]))
        make_short(str(video), tmp, overlay_title, fight.get("boss", ""), fight.get("what", ""), seconds,
                   progress, cancel, start=float(fight.get("start") or 0.0), end=end)
    else:
        raise RuntimeError(f"fight {n}'s take is gone and its place in {Path(video).name} isn't known "
                           "(its description has no matching chapters)")
    old_txt = out.with_suffix(".txt")
    text = None
    if keep_text and old_txt.exists():
        lines = old_txt.read_text(encoding="utf-8").splitlines() or [""]
        text = "\n".join([title] + lines[1:]).rstrip() + "\n"
    for f in (out, old_txt):                            # the video first: open in a player, nothing changes
        if f.exists():
            recycle([f])
        if f.exists():                                  # not in the Recycle Bin: never overwritten
            raise RuntimeError(f"the old {f.name} couldn't go to the Recycle Bin (open in a player?)"
                               + (f"; the new Short is {tmp.name}" if tmp.exists() else ""))
        if f == out:
            tmp.replace(out)
    if text is not None:
        old_txt.write_text(text, encoding="utf-8")
    else:
        write_txt(video, out, title)
    save_edit(video, n, boss=fight.get("boss", ""), what=fight.get("what", ""), title=title)
    return out
