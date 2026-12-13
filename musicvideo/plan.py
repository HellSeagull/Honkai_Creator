"""Which piece of which video plays on each stretch of the song.

Cuts: on beats. Loud parts cut more often (every beat or two), quiet parts every bar (styles.json "cuts").
Pieces: each stretch gets a scene whose motion matches the song's loudness there (lively scenes on loud
parts, calm ones on quiet parts), sharp and colourful ones first, never the same piece twice, the videos
taken in turn. Locked stretches keep their piece when the plan is made again.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass

import numpy as np

from .audio import Song
from .scenes import RATE, Study

EDGE = 1.0 / RATE + 0.05          # kept away from scene edges (cuts are found to 1/RATE s)


@dataclass
class Piece:
    t0: float                     # in the song
    t1: float
    video: str = ""
    src: float = 0.0              # where it starts in the video
    scene: int = -1
    locked: bool = False

    @property
    def length(self) -> float:
        return self.t1 - self.t0


DEFAULT_CUTS = {"loud_at": 0.68, "quiet_at": 0.38, "loud": 1, "mid": 2, "quiet": 4, "min_len": 0.42,
                "max_len": 4.5}


def cut_points(song: Song, cuts: dict | None = None) -> list[tuple[float, float]]:
    """The song split on beats: [(t0, t1)]."""
    c = {**DEFAULT_CUTS, **(cuts or {})}
    beats = [b for b in song.beats if 0.05 < b < song.duration - 0.2]
    if len(beats) < 2:
        n = max(1, int(song.duration / 2))
        edges = list(np.linspace(0, song.duration, n + 1))
        return list(zip(edges, edges[1:]))
    down = set(round(b, 3) for b in song.downbeats)
    out, t, i = [], 0.0, 0
    # the start up to the first bar line
    first = next((j for j, b in enumerate(beats) if round(b, 3) in down), 0)
    if beats[first] > c["min_len"]:
        out.append((0.0, beats[first]))
        t, i = beats[first], first
    while i < len(beats) - 1:
        e = song.mean_energy(beats[i], beats[min(len(beats) - 1, i + 4)])
        n = c["loud"] if e >= c["loud_at"] else c["mid"] if e >= c["quiet_at"] else c["quiet"]
        j = min(len(beats) - 1, i + n)
        while j < len(beats) - 1 and beats[j] - t < c["min_len"]:
            j += 1
        while j > i + 1 and beats[j] - t > c["max_len"]:
            j -= 1
        out.append((t, beats[j]))
        t, i = beats[j], j
    if song.duration - t > 0.05:
        if out and song.duration - t < c["min_len"]:
            out[-1] = (out[-1][0], song.duration)
        else:
            out.append((t, song.duration))
    return [(round(a, 4), round(b, 4)) for a, b in out]


class Pool:
    """Every usable scene of every studied video, with its scores 0..1."""

    def __init__(self, studies: list[Study]):
        self.studies = {s.path: s for s in studies}
        rows = []
        for s in studies:
            for i, sc in enumerate(s.scenes):
                if not sc.dull and sc.length > 2 * EDGE + 0.2:
                    rows.append((s.path, i, sc))
        self.rows = rows
        if not rows:
            return
        mo = np.array([r[2].motion for r in rows])
        self.motion = np.argsort(np.argsort(mo)) / max(1, len(mo) - 1)          # rank: 0 calmest .. 1 liveliest
        de = np.array([r[2].detail for r in rows])
        co = np.array([r[2].color for r in rows])
        br = np.array([r[2].bright for r in rows])
        self.quality = (0.45 * np.argsort(np.argsort(de)) / max(1, len(de) - 1) + 0.35 * np.clip(co * 2, 0, 1)
                        + 0.2 * (1 - np.abs(br - 0.45) * 2))
        self.room = np.array([r[2].length - 2 * EDGE for r in rows])
        self.video_ix = np.array([list(self.studies).index(r[0]) for r in rows])


def _window(study: Study, sc, length: float, target: float, used: list[tuple[float, float]], rng) -> float | None:
    """Where in the scene to take `length` seconds: not over a piece already used, the motion closest to
    target (0 calm .. 1 lively, scaled to the scene). None if no room."""
    a, b = sc.start + EDGE, sc.end - EDGE - length
    if b < a:
        return None
    starts = np.arange(a, b + 1e-6, 1.0 / RATE)
    if len(starts) == 0:
        starts = np.array([a])
    if len(starts) > 160:                       # a long scene: a spread-out choice of starts is enough
        starts = np.sort(rng.choice(starts, 160, replace=False))
    free = [s for s in starts if not any(s < u1 and s + length > u0 for u0, u1 in used)]
    if not free:
        return None
    if len(free) == 1:
        return float(free[0])
    mo = np.array([study.motion_between(s, s + length) for s in free])
    lo, hi = mo.min(), mo.max()
    rel = (mo - lo) / (hi - lo) if hi > lo else np.full(len(mo), 0.5)
    cost = np.abs(rel - target) + rng.random(len(free)) * 0.15
    return float(free[int(np.argmin(cost))])


def make(song: Song, studies: list[Study], cuts: dict | None = None, seed: int = 1,
         keep: list[Piece] | None = None) -> list[Piece]:
    """The whole plan. keep: locked pieces of the last plan, kept where their stretch still exists."""
    rng = np.random.default_rng(seed)
    pool = Pool(studies)
    spans = cut_points(song, cuts)
    pieces = [Piece(a, b) for a, b in spans]
    used: dict[tuple[str, int], list] = {}
    locked = {round(p.t0, 2): p for p in keep or [] if p.locked and p.video in pool.studies}
    for p in pieces:
        k = locked.get(round(p.t0, 2))
        if k is not None and abs(k.length - p.length) < 0.05:
            p.video, p.src, p.scene, p.locked = k.video, k.src, k.scene, True
            used.setdefault((p.video, p.scene), []).append((p.src, p.src + p.length))
    if not pool.rows:
        return pieces
    prev_video = -1
    for p in pieces:
        if p.locked:
            prev_video = list(pool.studies).index(p.video)
            continue
        choose(pool, song, p, used, rng, prev_video)
        if p.video:
            prev_video = list(pool.studies).index(p.video)
    return pieces


def choose(pool: Pool, song: Song, p: Piece, used: dict, rng, prev_video: int = -1, exclude: set = frozenset()):
    """Give p the best free piece (exclude: (video, scene) not to take)."""
    e = song.mean_energy(p.t0, p.t1)
    fits = pool.room >= p.length
    if not fits.any():
        fits = pool.room >= 0
    taken = [used.get((r[0], r[1]), ()) for r in pool.rows]
    left = pool.room - np.array([sum(b - a for a, b in u) for u in taken])
    fits &= left >= min(p.length, 0.3)
    cost = (np.abs(pool.motion - e) * 2.0 - pool.quality * 0.8 + rng.random(len(pool.rows)) * 0.45
            + (pool.video_ix == prev_video) * (0.5 if len(pool.studies) > 1 else 0)
            + np.array([0.9 if u else 0.0 for u in taken]))       # an unused scene first
    cost[~fits] = np.inf
    for v, s in exclude:
        for i, r in enumerate(pool.rows):
            if r[0] == v and r[1] == s:
                cost[i] = np.inf
    for i in np.argsort(cost):
        if not np.isfinite(cost[i]):
            break
        path, si, sc = pool.rows[i]
        st = pool.studies[path]
        length = min(p.length, sc.length - 2 * EDGE)
        at = _window(st, sc, length, e, used.get((path, si), []), rng)
        if at is None:
            continue
        p.video, p.src, p.scene = path, round(at, 3), si
        used.setdefault((path, si), []).append((at, at + p.length))
        return True
    return False


def swap(song: Song, studies: list[Study], pieces: list[Piece], i: int, seed: int) -> bool:
    """Another piece for stretch i (the others stay)."""
    pool = Pool(studies)
    if not pool.rows:
        return False
    used: dict = {}
    for j, q in enumerate(pieces):
        if j != i and q.video:
            used.setdefault((q.video, q.scene), []).append((q.src, q.src + q.length))
    p = pieces[i]
    old = {(p.video, p.scene)} if p.video else set()
    prev = list(pool.studies).index(pieces[i - 1].video) if i and pieces[i - 1].video in pool.studies else -1
    p.locked = False
    return choose(pool, song, p, used, np.random.default_rng(seed), prev, old)


def to_json(pieces: list[Piece]) -> list[dict]:
    return [asdict(p) for p in pieces]


def from_json(rows: list[dict]) -> list[Piece]:
    out = []
    for r in rows or []:
        try:
            out.append(Piece(**r))
        except TypeError:
            pass
    return out
