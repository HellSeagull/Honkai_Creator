"""Score history: one line per finished video, kept in history.json at the root (yours, not shared).

    {"runs": [{"date": "2026-12-13", "finished": "2026-12-13T21:40:00+01:00", "preset": "MEMORIAL", "game": "HI3", "title": "...",
               "fights": [{"boss": "Alien Guard Supplement", "score": 47904}, ...],
               "total": 119836, "cycles": null, "video": "C:/.../title.mp4", "youtube": "https://youtu.be/..."}]}

record() is called by the Done page when a video is archived (and again by Publish to add the link);
a run is keyed by its video, so recording twice updates the line instead of adding one.
best() answers "is this a new best for this boss?" for descriptions and the History page.
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "history.json"


def load() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8-sig"))
        return d if isinstance(d.get("runs"), list) else {"runs": []}
    except (OSError, ValueError):
        return {"runs": []}


def _save(d: dict):
    tmp = FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FILE)


def _key(video) -> str:
    return os.path.normcase(os.path.abspath(str(video))) if video else ""


def record(preset: str, title: str, fights: list[dict], video: str = "", game: str = "",
           date: str = "", **extra) -> dict:
    """Add (or update, same video) one run. fights: [{"boss": str, "score": int | None, "cycles": int | None}]."""
    d = load()
    fights = [{k: v for k, v in f.items() if v not in (None, "")} for f in fights if f.get("boss")]
    scores = [f["score"] for f in fights if isinstance(f.get("score"), int)]
    cycles = [f["cycles"] for f in fights if isinstance(f.get("cycles"), int)]
    run = {"date": date or datetime.date.today().isoformat(), "preset": preset, "game": game, "title": title,
           "finished": "" if date else datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "fights": fights, "total": sum(scores) if scores else None,
           "cycles": sum(cycles) if cycles else None, "video": str(video or "")}
    run.update({k: v for k, v in extra.items() if v not in (None, "")})
    k = _key(video)
    for i, r in enumerate(d["runs"]):
        if k and _key(r.get("video")) == k:
            d["runs"][i] = {**r, **run}
            break
    else:
        d["runs"].append(run)
    _save(d)
    return run


def add_link(video, url: str):
    """Publish: the YouTube link of an archived video's run."""
    d = load()
    k = _key(video)
    for r in d["runs"]:
        if k and _key(r.get("video")) == k:
            r["youtube"] = url
            _save(d)
            return


def by_boss(preset: str | None = None) -> dict[str, list[tuple[str, int]]]:
    """{boss: [(date, score), ...]} oldest first, scores only."""
    out: dict[str, list[tuple[str, int]]] = {}
    for r in sorted(load()["runs"], key=lambda r: r.get("date", "")):
        if preset and r.get("preset") != preset:
            continue
        for f in r.get("fights", []):
            if isinstance(f.get("score"), int):
                out.setdefault(f["boss"], []).append((r.get("date", ""), f["score"]))
    return out


def best(preset: str, boss: str, before: str | None = None) -> int | None:
    """Best score on this boss in this preset (runs dated before `before` only, when given)."""
    vals = [s for d, s in by_boss(preset).get(boss, []) if before is None or d < before]
    return max(vals) if vals else None


def is_new_best(preset: str, boss: str, score: int, date: str | None = None) -> bool:
    b = best(preset, boss, before=date or datetime.date.today().isoformat())
    return b is not None and score > b
