"""Lyrics with their times.

  1. a .lrc file next to the song (read first; edited in the app and saved back there)
  2. LRCLIB (lrclib.net, free, no key): searched by the song's title, the result closest in length wins,
     then saved as that .lrc
  3. pasted lyrics: Tap along (the song plays, a key press starts each line) or a rough first guess
A line's words light up one after the other: from the file's word times (<mm:ss.xx>) when it has them,
else spread over the line by their length.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

API = "https://lrclib.net/api"
AGENT = "HonkaiCreator-MusicVideo/1.0 (+https://lrclib.net)"
TAG = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
WORD = re.compile(r"<(\d+):(\d+(?:[.:]\d+)?)>")
INSTRUMENTAL = "[instrumental]"
LINE_MAX = 7.0                      # a line stays at most this long when the next one is far


@dataclass
class Line:
    t: float
    text: str
    words: list[tuple[float, str]] = field(default_factory=list)   # given word times, if any
    end: float = 0.0

    def word_times(self) -> list[tuple[float, float, str]]:
        """(start, end, word) of each word."""
        if self.words:
            out = []
            for i, (t, w) in enumerate(self.words):
                nxt = self.words[i + 1][0] if i + 1 < len(self.words) else self.end
                out.append((t, max(t + 0.05, nxt), w))
            return out
        words = self.text.split()
        if not words:
            return []
        span = max(0.3, (self.end - self.t) * 0.85)
        weights = np.array([len(w) + 2 for w in words], float)
        edges = self.t + np.concatenate([[0], np.cumsum(weights)]) / weights.sum() * span
        return [(float(edges[i]), float(edges[i + 1]), w) for i, w in enumerate(words)]


def _sec(m, s) -> float:
    return int(m) * 60 + float(s.replace(":", "."))


def parse_lrc(text: str) -> list[Line]:
    offset = 0.0
    m = re.search(r"\[offset:\s*([+-]?\d+)\]", text, re.I)
    if m:
        offset = int(m[1]) / 1000
    lines: list[Line] = []
    for raw in text.splitlines():
        tags = list(TAG.finditer(raw))
        if not tags:
            continue
        body = raw[tags[-1].end():]
        words = []
        if WORD.search(body):
            parts = WORD.split(body)          # text, m, s, text, m, s, text…
            for i in range(1, len(parts) - 2, 3):
                w = parts[i + 2].strip()
                if w:
                    words.append((_sec(parts[i], parts[i + 1]) - offset, w))
            body = WORD.sub("", body)
        body = " ".join(body.split())
        for tg in tags:
            lines.append(Line(max(0.0, _sec(tg[1], tg[2]) - offset), body, list(words)))
    lines.sort(key=lambda l: l.t)
    return finish(lines)


def finish(lines: list[Line], duration: float | None = None) -> list[Line]:
    """Set each line's end (the next line, or LINE_MAX later) and drop empty lines (they only end the last)."""
    out = []
    for i, l in enumerate(lines):
        nxt = lines[i + 1].t if i + 1 < len(lines) else (duration or l.t + LINE_MAX)
        l.end = min(nxt, l.t + LINE_MAX) if l.text else l.t
        if l.text:
            out.append(l)
    return out


def _stamp(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def to_lrc(lines: list[Line], title: str = "") -> str:
    head = [f"[ti:{title}]"] if title else []
    body = []
    for i, l in enumerate(lines):
        if l.words:
            txt = " ".join(f"<{_stamp(t)}>{w}" for t, w in l.words)
        else:
            txt = l.text
        body.append(f"[{_stamp(l.t)}]{txt}")
        nxt = lines[i + 1].t if i + 1 < len(lines) else None
        if l.end and (nxt is None or nxt - l.end > 0.5):
            body.append(f"[{_stamp(l.end)}]")                 # a gap: the line goes away here
    return "\n".join(head + body) + "\n"


def lrc_path(song: str | Path) -> Path:
    return Path(song).with_suffix(".lrc")


def load(song: str | Path) -> tuple[list[Line], str]:
    """(lines, state) from the .lrc next to the song. state: 'file', 'instrumental' or '' (none)."""
    f = lrc_path(song)
    if not f.exists():
        return [], ""
    try:
        text = f.read_text(encoding="utf-8-sig")
    except OSError:
        return [], ""
    if INSTRUMENTAL in text.lower():
        return [], "instrumental"
    lines = parse_lrc(text)
    return lines, "file" if lines else "none"


def save(song: str | Path, lines: list[Line], instrumental: bool = False):
    f = lrc_path(song)
    if instrumental:
        f.write_text(f"[ti:{Path(song).stem}]\n{INSTRUMENTAL}\n", encoding="utf-8")
    else:
        f.write_text(to_lrc(lines, Path(song).stem), encoding="utf-8")


# ------------------------------------------------------------ LRCLIB
NOISE = re.compile(r"(\(|\[|【|「|（)[^)\]】」）]*(\)|\]|】|」|）)")
WORDS_OUT = re.compile(r"\b(official|music|video|mv|lyrics?|lyric video|audio|full version|extended( ver\.?)?|"
                       r"hd|hq|4k|ost|soundtrack|ver\.?|version|cover|animated short|trailer|theme)\b", re.I)


def search_terms(song: str | Path) -> list[str]:
    """Search texts made from a file name like 'Artist - Title (Official Video) ｜ Game OST'."""
    name = Path(song).stem
    name = name.replace("｜", "|").replace("：", ":").replace("＂", '"').replace("_", " ")
    out = []
    parts = [p.strip() for p in name.split("|")]
    main = NOISE.sub(" ", parts[0])
    q = " ".join(WORDS_OUT.sub(" ", main).replace('"', " ").split())
    if q:
        out.append(q)
    if " - " in main:
        a, b = (x.strip() for x in main.split(" - ", 1))
        for x in (b, a):
            x = " ".join(WORDS_OUT.sub(" ", x).replace('"', " ").split())
            if x and x not in out:
                out.append(x)
    quoted = re.findall(r'"([^"]+)"', name)
    for x in quoted:
        if x not in out:
            out.insert(0, x)
    return out[:4]


def _get(url: str, timeout=12) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def lookup(song: str | Path, duration: float, terms: list[str] | None = None) -> tuple[list[Line], str]:
    """Search LRCLIB. (lines, state): state 'found', 'instrumental' or 'none' (lines empty).
    Raises OSError when the site can't be reached."""
    best, best_cost = None, 1e9
    for q in terms or search_terms(song):
        try:
            res = _get(f"{API}/search?" + urllib.parse.urlencode({"q": q}))
        except (ValueError, json.JSONDecodeError):
            continue
        for r in res if isinstance(res, list) else []:
            d = float(r.get("duration") or 0)
            off = abs(d - duration) if d else 30
            if off > 12:
                continue
            cost = off + (0 if r.get("syncedLyrics") else 20) + (0 if not r.get("instrumental") else 5)
            if cost < best_cost:
                best, best_cost = r, cost
        if best is not None and best_cost < 3:
            break
    if best is None:
        return [], "none"
    if best.get("instrumental") and not best.get("syncedLyrics"):
        return [], "instrumental"
    if best.get("syncedLyrics"):
        return parse_lrc(best["syncedLyrics"]), "found"
    plain = best.get("plainLyrics") or ""
    return ([], "none") if not plain.strip() else (plain_lines(plain), "plain")


def plain_lines(text: str) -> list[Line]:
    return [Line(0.0, " ".join(l.split())) for l in text.splitlines() if l.strip()]


# ------------------------------------------------------------ pasted lyrics: a first guess
def align(text: str, energy: list[float], step: float, beats: list[float], duration: float) -> list[Line]:
    """A first guess of the times of plain lines: spread over the song from where it gets going to where it
    fades, by their length, each on the nearest beat. (Rough: Tap along gives the real times.) Text that already
    has [mm:ss] tags is read as it is."""
    if TAG.search(text):
        return parse_lrc(text)
    lines = plain_lines(text)
    if not lines:
        return []
    e = np.array(energy or [0.5], float)
    on = np.where(e > 0.35)[0]
    t0 = on[0] * step if len(on) else 0.0
    t1 = (on[-1] + 1) * step if len(on) else duration
    if t1 - t0 < duration * 0.3:
        t0, t1 = 0.0, duration
    weights = np.array([len(l.text) + 6 for l in lines], float)
    starts = t0 + np.concatenate([[0], np.cumsum(weights)[:-1]]) / weights.sum() * (t1 - t0)
    beats_a = np.array(beats) if beats else None
    out = []
    for l, t in zip(lines, starts):
        t = float(t)
        if beats_a is not None and len(beats_a):
            t = float(beats_a[np.argmin(abs(beats_a - t))])
        if out and t <= out[-1].t:
            t = out[-1].t + 0.5
        out.append(Line(round(t, 2), l.text))
    return finish(out, duration)


def shift(lines: list[Line], dt: float, from_index: int = 0) -> list[Line]:
    for l in lines[from_index:]:
        l.t = max(0.0, l.t + dt)
        l.words = [(max(0.0, t + dt), w) for t, w in l.words]
    lines.sort(key=lambda l: l.t)
    return finish(lines)


def at(lines: list[Line], t: float) -> Line | None:
    """The line sung at t."""
    for l in lines:
        if l.t <= t < l.end:
            return l
    return None
