"""The staging library (work/library, built by update_from_game), read for browsing: Library mode › From game.

    st = Staging.load("HI3")         # None if the game has no "staging" in games.json
    st.ready                         # False until a first Update from game (of this game: both share work/library)
    st.categories                    # [(key, label, count)] in folder order (games.json can rename / map them)
    st.pictures(category, search)    # [Pic]; category "new" = not in the previous update
    st.matches(name, short)          # pictures whose character / name / set fits a library entry

Read-only: files here are never moved or deleted by the app; pictures are copied into library.json entries with
Template_Generator/library/lib.py. Standard library only.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from .gamelib import LIBRARY, PREV_INDEX, games, last_update

UNSORTED = "_unsorted"


def norm(s: str) -> str:
    """Lower case, letters and digits only ("Ai-chan" → "aichan")."""
    return re.sub(r"[\W_]+", "", (s or "").casefold())


@dataclass
class Pic:
    rel: str                         # path in work/library (posix)
    category: str
    name: str                        # what the tile shows
    sub: str                         # second line (character / set / folder)
    meta: dict = field(default_factory=dict)
    new: bool = False
    key: str = ""                    # normalized words for search

    @property
    def path(self) -> Path:
        return LIBRARY / self.rel

    @property
    def stem(self) -> str:
        return Path(self.rel).stem


def _label(key: str) -> str:
    return "Unsorted" if key == UNSORTED else key.replace("_", " ").strip().capitalize()


class Staging:
    def __init__(self, game: str, info: dict):
        self.game = game
        self.info = info
        self.conf: dict = info.get("staging") or {}
        self.folder = self.conf.get("folder") or info.get("cli_game", game).lower()
        self.cats: dict = self.conf.get("categories") or {}
        self.pics: list[Pic] = []
        self.has_prev = False
        self.updated = 0.0                     # this game's last update (0: never)
        self.categories: list[tuple] = []

    # ------------------------------------------------------------ loading
    @classmethod
    def load(cls, game: str) -> "Staging | None":
        try:
            info = games().get(game)
        except (OSError, ValueError):
            info = None
        if not info or not info.get("staging"):
            return None
        st = cls(game, info)
        st.read()
        return st

    @property
    def index(self) -> Path:
        return LIBRARY / "index.json"

    @property
    def ready(self) -> bool:
        return bool(self.pics)

    def read(self):
        self.pics, self.categories = [], []
        try:
            entries = json.loads(self.index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.updated = 0.0
            return
        prefix = self.folder + "/"
        # this game's pictures before its last update (index.prev.json keeps them per game): none = first update
        prev = None
        try:
            prev = {e.get("library") for e in json.loads(PREV_INDEX.read_text(encoding="utf-8"))
                    if (e.get("library") or "").startswith(prefix)} or None
        except (OSError, ValueError, AttributeError):
            pass
        self.has_prev = prev is not None
        counts: dict[str, int] = {}
        for e in entries:
            rel = e.get("library") or ""
            if not rel.startswith(prefix) or not rel.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
            parts = rel.split("/")
            cat = UNSORTED if UNSORTED in parts else (parts[1] if len(parts) > 2 else "")
            meta = e.get("meta") or {}
            stem = Path(rel).stem
            name = meta.get("name") or re.sub(r"\s*\([^)]*\)$", "", stem) or stem
            if cat == UNSORTED:
                sub = _label(parts[1]) if len(parts) > 2 else ""
            else:
                sub = meta.get("character") or meta.get("set") or ("PRI" if meta.get("pri") else "")
            words = " ".join(str(v) for v in meta.values() if isinstance(v, str)) + " " + stem + " " + sub
            self.pics.append(Pic(rel, cat, name, sub if norm(sub) != norm(name) else "", meta,
                                 prev is not None and rel not in prev, words.casefold()))
            counts[cat] = counts.get(cat, 0) + 1
        self.updated = (last_update(self.game) or self.index.stat().st_mtime) if self.pics else 0.0
        order = list(self.cats) + sorted(c for c in counts if c not in self.cats and c != UNSORTED) + [UNSORTED]
        self.categories = [(c, self.label(c), counts[c]) for c in dict.fromkeys(order) if counts.get(c)]

    # ------------------------------------------------------------ data per category
    def label(self, cat: str) -> str:
        return (self.cats.get(cat) or {}).get("label") or _label(cat)

    def kind_of(self, cat: str) -> str:
        """The library.json kind a picture of this category goes to ("" if games.json doesn't say)."""
        return (self.cats.get(cat) or {}).get("kind", "")

    def entry_name(self, pic: Pic) -> str:
        """The name a new library entry made from this picture gets."""
        f = (self.cats.get(pic.category) or {}).get("name", "name")
        return pic.meta.get(f) or pic.name

    def alias_fields(self, pic: Pic) -> list[str]:
        """The picture info fields that are other names of the entry made from it (games.json "aliases")."""
        return list((self.cats.get(pic.category) or {}).get("aliases") or [])

    def new_count(self) -> int:
        return sum(1 for p in self.pics if p.new)

    def when(self) -> str:
        return time.strftime("%d %b %Y %H:%M", time.localtime(self.updated)) if self.updated else ""

    def pictures(self, category: str, search: str = "") -> list[Pic]:
        out = [p for p in self.pics if p.new] if category == "new" else \
            [p for p in self.pics if p.category == category]
        words = search.casefold().split()
        if words:
            out = [p for p in out if all(w in p.key for w in words)]
        return out

    # ------------------------------------------------------------ suggestions for a library entry
    def matches(self, *names: str) -> list[Pic]:
        """Pictures whose character / name / set fits one of names (case, spaces and signs ignored; short
        names under 4 letters only when equal; close spellings count)."""
        want = [n for n in dict.fromkeys(norm(x) for x in names if x) if n]
        if not want:
            return []
        scored = []
        for p in self.pics:
            best = 0.0
            for field_ in ("character", "set", "name", "battlesuit"):
                v = norm(p.meta.get(field_) or "")
                if not v:
                    continue
                for w in want:
                    if v == w:
                        s = 1.0
                    elif len(w) >= 4 and (v.startswith(w) or w in v):
                        s = 0.9
                    elif len(v) >= 4 and len(w) >= 4 and v in w:
                        s = 0.85
                    elif len(w) >= 5 and SequenceMatcher(None, v, w).ratio() >= 0.84:
                        s = 0.8
                    else:
                        continue
                    best = max(best, s - (0.05 if field_ == "name" and p.meta.get("character") else 0))
            if best:
                scored.append((-best, p.rel, p))
        scored.sort(key=lambda t: t[:2])
        return [t[2] for t in scored]
