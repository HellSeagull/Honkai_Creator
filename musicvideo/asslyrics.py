"""Animated lyrics: an ASS subtitle file that ffmpeg's libass draws over the finished frames.

Each word is its own event, placed where the overlay lays the line out (overlay.layout_line / line_xy, so the
place, size and wrapping are the same as the plain lyrics). The music moves them:

  enter   how a line's words come in: fade, rise (one after the other, from below), zoom (from big), sung (each
          word shows when it is sung)
  pop     a word grows this much (0.15 = 15 %) as it is sung, then settles
  bump    every word grows this much on each beat (more in loud parts)
  glow    a soft glow in the "sung" colour behind the sung words, stronger in loud parts
  shake   a jolt of this many degrees on the first beat of each bar, in loud parts only

The ready-made looks (Clean, Kinetic, Neon, Impact) are only these values: styles.json "lyric_styles".
"""
from __future__ import annotations

import math
import shutil
from pathlib import Path

import numpy as np
from PIL import ImageFont

from .lyrics import Line

LOUD = 0.68                     # the same "loud part" as the beat flash


def ass_color(rgb) -> str:
    """An override tag colour (&HBBGGRR, the closing & added where used)."""
    r, g, b = (int(c) for c in rgb[:3])
    return f"&H{b:02X}{g:02X}{r:02X}"


def stamp(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def clean(word: str) -> str:
    return word.replace("\\", "/").replace("{", "(").replace("}", ")")


def font_info(path: str | None) -> tuple[str, bool]:
    """(family name, bold) of a font file, as libass will look it up."""
    if not path:
        return "Arial", False
    try:
        fam, sty = ImageFont.truetype(path, 20).getname()
        return fam, "bold" in (sty or "").lower()
    except OSError:
        return "Arial", False


def ass_size(font_path: str | None, size: int) -> float:
    """libass sizes a font by its full height (ascent + descent); Pillow by its em: the same letters' ASS size."""
    if not font_path:
        return float(size)
    try:
        asc, desc = ImageFont.truetype(font_path, size).getmetrics()
        return float(asc + desc)
    except OSError:
        return float(size)


class Curve:
    """A value made of bumps at given times, written as a chain of ASS \\t() steps between its key moments."""

    def __init__(self):
        self.parts: list[tuple[float, list[tuple[float, float]]]] = []     # (at, [(dt, value)…] linear)

    def add(self, at: float, shape: list[tuple[float, float]]):
        self.parts.append((at, shape))

    def value(self, t: float) -> float:
        v = 0.0
        for at, shape in self.parts:
            d = t - at
            if d <= shape[0][0] or d >= shape[-1][0]:
                v += shape[0][1] if d <= shape[0][0] else shape[-1][1]
                continue
            for (d0, v0), (d1, v1) in zip(shape, shape[1:]):
                if d0 <= d <= d1:
                    v += v0 + (v1 - v0) * (d - d0) / max(1e-6, d1 - d0)
                    break
        return v

    def tags(self, t0: float, t1: float, fmt) -> str:
        """fmt(value) -> override tags. The value at t0, then a \\t to each key moment where it changes."""
        keys = sorted({round(at + d, 3) for at, shape in self.parts for d, _ in shape if t0 < at + d < t1})
        cur = self.value(t0)
        out = [fmt(cur)]
        prev = t0
        for k in keys:
            v = self.value(k)
            if abs(v - cur) > 1e-3:
                out.append(f"\\t({int((prev - t0) * 1000)},{int((k - t0) * 1000)},{fmt(v)})")
            cur, prev = v, k
        return "".join(out)


BUMP = [(0.0, 0.0), (0.04, 1.0), (0.10, 0.5), (0.18, 0.2), (0.30, 0.0)]
POP = [(0.0, 0.0), (0.07, 1.0), (0.14, 0.45), (0.24, 0.15), (0.40, 0.0)]
JOLT = [(-0.02, 0.0), (0.0, 1.0), (0.05, -0.6), (0.11, 0.3), (0.18, 0.0)]


def events(ov, song, lines: list[Line], ly: dict, t_lo: float = 0.0, t_hi: float = 1e9) -> list[str]:
    """The Dialogue lines of every word of every line shown between t_lo and t_hi."""
    lead, stay, fd = ov.ly_lead, ov.ly_stay, ov.ly_fade
    enter = ly.get("enter", "rise")
    pop = float(ly.get("pop", 0.15))
    bump = float(ly.get("bump", 0.05))
    glow = float(ly.get("glow", 0.0))
    shake = float(ly.get("shake", 0.0))
    color, active = ass_color(ov.ly_color), ass_color(ov.ly_active)
    beats = np.asarray(song.beats or [], float)
    downs = np.asarray(song.downbeats or [], float)
    out = []
    for li, line in enumerate(lines):
        T0, T1 = max(0.0, line.t - lead), line.end + stay
        if T1 < t_lo or T0 > t_hi:
            continue
        _, _, boxes, times, (w, h), size = ov.layout_line(line)
        x, y = ov.line_xy(w, h)
        F = ass_size(ov.font_path, size)
        o = int(round(ov.ly_outline * size / ov.ly_size)) if ov.ly_outline else 0
        fade = int(fd * 1000)
        # the line's beats and loud downbeats: the same for all its words
        line_bump = Curve()
        if bump:
            for b in beats[(beats > T0 - 0.3) & (beats < T1)]:
                line_bump.add(float(b), [(d, v * bump * (0.35 + 0.65 * song.energy_at(b))) for d, v in BUMP])
        jolt = Curve()
        if shake:
            for k, d in enumerate(downs[(downs > T0) & (downs < T1)]):
                if song.energy_at(d) >= LOUD:
                    sgn = 1 if k % 2 == 0 else -1
                    jolt.add(float(d), [(dd, v * shake * sgn) for dd, v in JOLT])
        e_line = song.mean_energy(line.t, max(line.t + 0.1, line.end))
        for i, ((s, s1, word), b) in enumerate(zip(times, boxes)):
            if b is None:
                continue
            cx, cy = x + (b[0] + b[2]) / 2, y + (b[1] + b[3]) / 2
            scale = Curve()
            scale.parts = list(line_bump.parts)
            if pop:
                scale.add(s, [(d, v * pop) for d, v in POP])
            appear = ""
            pos = f"\\pos({cx:.1f},{cy:.1f})"
            if enter == "rise":
                a = int(i * 45)
                pos = f"\\move({cx:.1f},{cy + F * 0.45:.1f},{cx:.1f},{cy:.1f},{a},{a + 260})"
                appear = f"\\alpha&HFF&\\t({a},{a + 200},\\alpha&H00&)"
            elif enter == "zoom":
                a = T0 + i * 0.03
                scale.add(a, [(0.0, 0.6), (0.07, 0.3), (0.14, 0.1), (0.22, 0.0)])     # big until a, then in
                ms = int(i * 30)
                appear = f"\\alpha&HFF&\\t({ms},{ms + 120},\\alpha&H00&)"
            elif enter == "sung":
                ms = max(0, int((s - T0) * 1000) - 60)
                appear = f"\\alpha&HFF&\\t({ms},{ms + 60},\\alpha&H00&)"
            sc = scale.tags(T0, T1, lambda v: f"\\fscx{100 * (1 + v):.1f}\\fscy{100 * (1 + v):.1f}")
            rot = jolt.tags(T0, T1, lambda v: f"\\frz{v:.2f}") if jolt.parts else ""
            ms = int((s - T0) * 1000)
            sung = f"\\t({max(0, ms - 10)},{ms + 50},\\1c{active}&)"
            head = f"\\an5{pos}\\fad({fade},{fade})"
            if glow:
                a = int(255 * max(0.0, 1 - glow * (0.45 + 0.55 * e_line)))
                gb = max(1.0, F * 0.07 * (0.5 + glow))
                out.append(f"Dialogue: 0,{stamp(T0)},{stamp(T1)},L,,0,0,0,,{{{head}{sc}{rot}"
                           f"\\1c{active}&\\3c{active}&\\bord{gb:.1f}\\blur{F * 0.22:.1f}\\shad0"
                           f"\\alpha&HFF&\\t({ms},{ms + 90},\\alpha&H{a:02X}&)}}{clean(word)}")
            out.append(f"Dialogue: 1,{stamp(T0)},{stamp(T1)},L,,0,0,0,,{{{head}{sc}{rot}"
                       f"\\1c{color}&\\bord{o}\\blur{0.6 if o else 0}{appear}{sung}}}{clean(word)}")
    return out


def write(folder: Path, ov, song, lines: list[Line], ly: dict, t_lo: float = 0.0, t_hi: float = 1e9) -> str:
    """lyrics.ass and its font in folder (fonts\\); returns the ffmpeg filter (run ffmpeg in folder)."""
    folder = Path(folder)
    fonts = folder / "fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    if ov.font_path:
        shutil.copy2(ov.font_path, fonts / Path(ov.font_path).name)
    fam, bold = font_info(ov.font_path)
    F = ass_size(ov.font_path, ov.ly_size)
    head = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {ov.W}", f"PlayResY: {ov.H}",
        "ScaledBorderAndShadow: yes", "WrapStyle: 2", "YCbCr Matrix: None", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: L,{fam},{F:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,{-1 if bold else 0},0,0,0,100,100,0,0,"
        "1,0,0,5,0,0,0,1", "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    body = events(ov, song, lines, ly, t_lo, t_hi)
    (folder / "lyrics.ass").write_text("\n".join(head + body) + "\n", encoding="utf-8-sig")
    return "ass=lyrics.ass:fontsdir=fonts"
